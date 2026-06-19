"""AgentDef から動作する汎用エージェント実行クラス

ボイラープレートだった旧 *_agent.py（プロパティ5つ＋プロンプト委譲）を
1クラスに集約する。特殊ロジックが必要なエージェント（CommonAgent 等）は
このクラスを継承して chat() 等をオーバーライドする。
"""
from __future__ import annotations

from typing import Optional

from .agent_def import AgentDef
from .base import BaseAgent


class GenericAgent(BaseAgent):
    """定義データ（AgentDef）から全プロパティとプロンプト構築を行う標準実装"""

    def __init__(self, definition: AgentDef) -> None:
        super().__init__(definition)

    @property
    def agent_type(self) -> str:
        return self._definition.agent_type

    @property
    def system_prompt(self) -> str:
        return self._definition.system_prompt

    @property
    def agent_name(self) -> str:
        return self._definition.agent_name

    @property
    def agent_description(self) -> str:
        return self._definition.agent_description

    @property
    def available_functions(self) -> list[dict]:
        return [f.to_info() for f in self._definition.functions]

    def build_prompt(
        self, function_type: str, user_input: str, context: Optional[str] = None
    ) -> str:
        """機能のテンプレートにユーザー入力とコンテキストを差し込む

        旧 get_*_prompt と同一の挙動を維持する:
        - テンプレート未定義の機能はユーザー入力をそのまま返す
        - str.format() ではなく順次 replace()（テンプレート内の JSON 例などの
          波括弧を壊さないため。旧実装からの互換挙動）
        """
        function = self._definition.get_function(function_type)
        template = function.prompt_template if function else ""
        if not template:
            return user_input

        context_section = f"\n【追加コンテキスト】\n{context}" if context else ""
        return template.replace("{user_input}", user_input).replace(
            "{context}", context_section
        )
