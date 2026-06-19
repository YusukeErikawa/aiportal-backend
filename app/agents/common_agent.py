"""共通エージェント - 部門横断の機能を提供"""

from __future__ import annotations

import json
import re
import time
import traceback
from typing import Any, Optional

from .base import _run_async
from .generic_agent import GenericAgent
from ..core.logging import slog
from ..models.api_models import ChatMessage, ChatResult
from ..infra import gemini_service
from ..infra.gemini_service import GeminiGenerationError, GeminiNotConfiguredError


class CommonAgent(GenericAgent):
    """共通エージェント（implementation_key="common"）

    メタデータ・プロンプトは definitions/common/ の定義データから供給される
    （GenericAgent の標準実装）。このクラスは打ち合わせ図解の特殊ロジック
    （GPT-4o で議事録解析 → Gemini 2.5 Flash Image で画像生成の2段階処理）
    のみを持つ。
    """

    def chat(
        self,
        function_type: str,
        user_input: str,
        context: Optional[str] = None,
        history: list[ChatMessage] | None = None,
    ) -> ChatResult:
        """チャット応答を生成

        common_meeting_diagram の場合は、GPT-4o で議事録解析 → Gemini で画像生成
        の2段階処理を行う。それ以外の function_type は基底クラスの処理に委譲する。

        注意: 図解経路は super().chat() を通らないため artifact_context の
        スキル成果物回収は行われない（画像 artifact を ChatResult に直接設定する）。
        この経路にスキルスクリプト由来の成果物を足す場合は、BaseAgent.chat と
        同様に begin_collection/end_collection で囲むこと。
        """
        if function_type != "common_meeting_diagram":
            return super().chat(function_type, user_input, context, history)

        return self._handle_meeting_diagram(user_input, context, history or [])

    async def chat_stream(
        self,
        function_type: str,
        user_input: str,
        context: Optional[str] = None,
        history: list[ChatMessage] | None = None,
    ):
        """ストリーミング応答

        打ち合わせ図解は2段階処理（解析→画像生成）でトークンストリーミングに
        馴染まないため、非ストリームで実行して結果を一括 delta として返す。
        それ以外の機能は GenericAgent の標準ストリーミングに委譲する。
        """
        if function_type != "common_meeting_diagram":
            async for event in super().chat_stream(function_type, user_input, context, history):
                yield event
            return

        import asyncio

        # asyncio.to_thread は contextvars を伝播する（成果物回収を維持）
        result = await asyncio.to_thread(
            self._handle_meeting_diagram, user_input, context, history or []
        )
        if result.text:
            yield ("delta", result.text)
        yield ("done", result)

    def _handle_meeting_diagram(
        self,
        user_input: str,
        context: Optional[str],
        history: list[ChatMessage],
    ) -> ChatResult:
        """打ち合わせ図解の2段階処理"""
        t0 = time.time()

        # 段階1: GPT-4o で議事録解析と画像プロンプト生成
        analysis = self._analyze_meeting(user_input, context, history)
        slog(
            "common:diagram:analyzed",
            {
                "style": analysis.get("style"),
                "title": analysis.get("title"),
                "stage1_ms": int((time.time() - t0) * 1000),
            },
        )

        # 段階2: Gemini で画像生成（失敗しても要約テキストは返す）
        image_artifact: dict | None = None
        error_note = ""
        image_prompt = analysis.get("image_prompt", "")

        if not image_prompt:
            slog("common:diagram:skip", "No image_prompt from analysis; skipping image generation")
            error_note = "図解用のプロンプトを生成できませんでした。"
        else:
            try:
                t1 = time.time()
                image_bytes = gemini_service.generate_image(image_prompt)
                slog(
                    "common:diagram:image-generated",
                    {"stage2_ms": int((time.time() - t1) * 1000)},
                )
                image_artifact = self._store_image(
                    image_bytes, analysis.get("title", "打ち合わせ図解")
                )
            except GeminiNotConfiguredError as e:
                slog("common:diagram:not-configured", repr(e))
                error_note = f"Gemini API が設定されていません（{e}）。要点のみ表示します。"
            except GeminiGenerationError as e:
                slog("common:diagram:generation-failed", repr(e))
                error_note = "図解画像の生成に失敗しました。要点のみ表示します。"
            except Exception as e:
                slog("common:diagram:error", repr(e), traceback.format_exc())
                error_note = "図解画像の生成中にエラーが発生しました。要点のみ表示します。"

        # 応答テキストを組み立て
        summary = analysis.get("japanese_summary", "").strip()
        if not summary:
            summary = "（議事録の要約を生成できませんでした）"

        if error_note:
            text = f"{summary}\n\n---\n⚠️ {error_note}"
        else:
            text = summary

        artifacts: list[dict[str, Any]] = [image_artifact] if image_artifact else []

        total_ms = int((time.time() - t0) * 1000)
        slog(
            "common:diagram:complete",
            {"total_ms": total_ms, "has_image": image_artifact is not None},
        )

        return ChatResult(
            text=text,
            usage=analysis.get("usage", {}),
            artifacts=artifacts,
        )

    def _analyze_meeting(
        self,
        user_input: str,
        context: Optional[str],
        history: list[ChatMessage],
    ) -> dict:
        """GPT-4o で議事録を解析し、画像プロンプトと要約を JSON で取得"""
        prompt = self.build_prompt("common_meeting_diagram", user_input, context)

        slog(
            "common:analysis:start",
            {"prompt_length": len(prompt), "user_input_length": len(user_input)},
        )

        response = _run_async(self._run_agent(prompt, history))
        text = response.text or ""

        usage: dict = {}
        if response.usage_details:
            ud = response.usage_details
            usage = {
                "prompt_tokens": ud.get("input_token_count", 0),
                "completion_tokens": ud.get("output_token_count", 0),
                "total_tokens": ud.get("total_token_count", 0),
            }

        analysis = self._parse_analysis(text)
        analysis["usage"] = usage
        return analysis

    def _parse_analysis(self, text: str) -> dict:
        """LLM の応答から JSON を抽出する。失敗時はテキストをそのまま要約として扱う。"""
        if not text.strip():
            return {
                "image_prompt": "",
                "japanese_summary": "",
                "title": "打ち合わせ図解",
                "style": "auto",
            }

        json_str: str | None = None

        # パターン1: コードブロック内の JSON
        block_match = re.search(
            r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL
        )
        if block_match:
            json_str = block_match.group(1)
        else:
            # パターン2: テキスト全体から最初の { と最後の } の間を抽出
            start = text.find("{")
            end = text.rfind("}")
            if start >= 0 and end > start:
                json_str = text[start : end + 1]

        if json_str:
            try:
                data = json.loads(json_str)
                return {
                    "image_prompt": str(data.get("image_prompt", "")).strip(),
                    "japanese_summary": str(data.get("japanese_summary", "")).strip()
                    or text.strip(),
                    "title": str(data.get("title", "打ち合わせ図解")).strip()
                    or "打ち合わせ図解",
                    "style": str(data.get("style", "auto")).strip() or "auto",
                }
            except json.JSONDecodeError as e:
                slog(
                    "common:analysis:parse-failed",
                    repr(e),
                    "using raw text",
                )

        # JSON パース失敗時はテキストそのものを要約として扱い、画像は生成しない
        return {
            "image_prompt": "",
            "japanese_summary": text.strip(),
            "title": "打ち合わせ図解",
            "style": "auto",
        }

    def _store_image(self, image_bytes: bytes, title: str) -> dict:
        """画像を一時ストアに登録し、artifact dict を返す"""
        from ..stores import put_artifact

        image_id = put_artifact("image", image_bytes, title=title, mime_type="image/png")

        slog(
            "common:image:stored",
            {"id": image_id, "title": title, "size": len(image_bytes)},
        )

        return {
            "type": "image",
            "download_id": image_id,
            "title": title,
            "size": len(image_bytes),
            "mime_type": "image/png",
        }
