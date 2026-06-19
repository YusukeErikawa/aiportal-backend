"""エージェントの基底クラス（agent-framework SDK 対応）"""

from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from typing import Any, Optional

from agent_framework import Agent, AgentResponse
from agent_framework.azure import AzureOpenAIResponsesClient

from .. import artifact_context
from ..core.settings import get_settings
from ..core.logging import slog
from ..models.api_models import ChatMessage, ChatResult
from ..skills import create_skills_middleware, create_skills_tool, get_instructions_for
from .agent_def import AgentDef


class BaseAgent(ABC):
    """全エージェントの基底クラス

    agent-framework SDK の AzureOpenAIChatClient.as_agent() を使用し、
    SDK が Tool Use ループを自動管理する。スキルは MCP スキルサーバ
    （MCP_SKILLS_URL）のツールとして接続し、許可検証・成果物回収は
    function middleware で行う（D-10）。

    スキル割当（AgentDef.skills）は definition の定義データ駆動。
    """

    def __init__(self, definition: AgentDef) -> None:
        settings = get_settings()
        self._definition = definition
        self._client = AzureOpenAIResponsesClient(
            endpoint=settings.azure_openai_endpoint,
            api_key=settings.azure_openai_api_key,
            deployment_name=settings.azure_openai_deployment_name,
            api_version=settings.azure_openai_api_version,
        )
    def _create_agent(self) -> Agent:
        """SDK Agent インスタンスをリクエスト単位で生成する

        Agent はキャッシュせず、必ず async with（コンテキスト）で実行する。
        run() 中に開かれた MCP 接続は Agent.__aexit__ でクローズされるため、
        リクエストごとに接続が確実に畳まれる。接続を持ち回ると MCP サーバ
        単独再起動後のツール呼び出しがハングすることを実機確認済み。
        エージェント自体はステートレス（会話履歴は毎回 messages で渡す）で、
        生成コストは無視できる。

        スキル割当の無いエージェント・MCP_SKILLS_URL 未設定時はツールなしで
        生成する（指示文も空になるため、LLM はスキルに言及しない）。
        """
        skill_names = self._definition.skills
        extra = get_instructions_for(skill_names)
        instructions = self.system_prompt + ("\n\n" + extra if extra else "")

        tools = []
        middleware = []
        if skill_names:
            skills_tool = create_skills_tool()
            if skills_tool is not None:
                tools.append(skills_tool)
                middleware.append(create_skills_middleware(skill_names))

        return self._client.as_agent(
            name=self.agent_name,
            instructions=instructions,
            tools=tools or None,
            middleware=middleware or None,
            # スキルツールのエラー（MCP の isError → ToolExecutionException）を
            # 既定の "Error: Function failed." に丸めず詳細を LLM へ返す。
            # スクリプト失敗時の自己修正（コード修正→再実行）に必要
            function_invocation_configuration={"include_detailed_errors": True},
        )

    @property
    @abstractmethod
    def agent_type(self) -> str:
        """エージェントタイプ文字列 (例: 'sales', 'rnd')"""

    @property
    @abstractmethod
    def system_prompt(self) -> str:
        """システムプロンプトを返す"""

    @property
    @abstractmethod
    def agent_name(self) -> str:
        """エージェント名を返す"""

    @property
    @abstractmethod
    def agent_description(self) -> str:
        """エージェントの説明を返す"""

    @property
    @abstractmethod
    def available_functions(self) -> list[dict]:
        """利用可能な機能一覧を返す"""

    @abstractmethod
    def build_prompt(
        self, function_type: str, user_input: str, context: Optional[str] = None
    ) -> str:
        """機能に応じたプロンプトを構築"""

    def chat(
        self,
        function_type: str,
        user_input: str,
        context: Optional[str] = None,
        history: list[ChatMessage] | None = None,
    ) -> ChatResult:
        """チャット応答を生成（agent-framework SDK 経由）"""
        if history is None:
            history = []

        prompt = self.build_prompt(function_type, user_input, context)

        slog(
            "agent:run:start",
            {
                "agent": self.agent_type,
                "function": function_type,
                "prompt_length": len(prompt),
            },
        )

        # SDK の agent.run() を実行（async → sync ブリッジ）。
        # 実行中にスキルスクリプトが生成した成果物（PPTX等）は
        # リクエストスコープで回収して ChatResult.artifacts に紐づける。
        collected = artifact_context.begin_collection()
        try:
            response = _run_async(self._run_agent(prompt, history))
        finally:
            artifact_context.end_collection()

        result = self._convert_response(response)
        if collected:
            result.artifacts.extend(collected)
        return result

    async def chat_stream(
        self,
        function_type: str,
        user_input: str,
        context: Optional[str] = None,
        history: list[ChatMessage] | None = None,
    ):
        """チャット応答をストリーミング生成する非同期ジェネレータ

        yield する値:
        - ("delta", str)        : 応答テキストの増分
        - ("done", ChatResult)  : 最終結果（usage・artifacts 込み）

        chat() と異なり async 経路のため _run_async のスレッドブリッジを使わず、
        呼び出し元の contextvars（artifact_context）がそのまま伝播する。
        成果物の begin/end_collection は呼び出し側（SSE エンドポイント）が行う。
        """
        if history is None:
            history = []

        prompt = self.build_prompt(function_type, user_input, context)

        slog(
            "agent:stream:start",
            {
                "agent": self.agent_type,
                "function": function_type,
                "prompt_length": len(prompt),
            },
        )

        # async with で MCP 接続をリクエスト終了時に確実にクローズする
        async with self._create_agent() as agent:
            stream = agent.run(messages=self._build_messages(prompt, history), stream=True)
            try:
                async for update in stream:
                    if update.text:
                        yield ("delta", update.text)

                response = await stream.get_final_response()
                result = self._convert_response(response)
                yield ("done", result)
            finally:
                # クライアント切断（GeneratorExit）でも SDK 側の後処理を逃さない。
                # 現行 SDK の ResponseStream に aclose は無い（no-op）が、
                # 追加された際に追従できるよう明示しておく
                aclose = getattr(stream, "aclose", None)
                if aclose is not None:
                    await aclose()

    @staticmethod
    def _build_messages(prompt: str, history: list[ChatMessage]):
        """会話履歴＋今回のプロンプトを SDK の Message リストに変換する"""
        from agent_framework import Message

        messages = [Message(role=msg.role, text=msg.content) for msg in history]
        messages.append(Message(role="user", text=prompt))
        return messages

    async def _run_agent(
        self, prompt: str, history: list[ChatMessage]
    ) -> AgentResponse:
        """SDK Agent を実行する（MCP 接続は async with でクローズする）"""
        async with self._create_agent() as agent:
            return await agent.run(messages=self._build_messages(prompt, history))

    def _convert_response(self, response: AgentResponse) -> ChatResult:
        """SDK の AgentResponse を ChatResult に変換"""
        text = response.text or ""

        # usage の変換
        usage: dict[str, Any] = {}
        if response.usage_details:
            ud = response.usage_details
            usage = {
                "prompt_tokens": ud.get("input_token_count", 0),
                "completion_tokens": ud.get("output_token_count", 0),
                "total_tokens": ud.get("total_token_count", 0),
            }

        slog(
            "agent:run:response",
            {"text_length": len(text), "usage": usage},
        )

        return ChatResult(text=text, usage=usage)


def _run_async(coro):
    """FastAPI の既存イベントループ内で async コルーチンを実行する

    新スレッドで実行する際は contextvars を明示伝播する
    （artifact_context のリクエストスコープ回収をスレッド境界越しに維持するため）。
    """
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        import concurrent.futures
        import contextvars

        ctx = contextvars.copy_context()
        with concurrent.futures.ThreadPoolExecutor() as pool:
            return pool.submit(ctx.run, asyncio.run, coro).result()
    else:
        return asyncio.run(coro)
