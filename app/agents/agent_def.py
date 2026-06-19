"""エージェント定義のデータモデル

「エージェント＝データ定義（AgentDef/FunctionDef）＋汎用実行クラス」の
データ側。定義はシリアライズ可能なプレーンデータに保つ（将来の DB 外部化の
前提となるため、callable や Python クラス参照を含めない）。
実装クラスの指定は implementation_key 文字列で行い、クラス解決は
agents/__init__.py の factory が担う。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

# /api/agents 互換のため、機能 info のキー出力順は旧実装の dict 定義順に揃える
_INFO_FIELD_ORDER = (
    "id",
    "name",
    "description",
    "input_placeholder",
    "example_prompts",
    "recommended_files",
    "tips",
)


@dataclass(frozen=True)
class FunctionDef:
    """エージェントの1機能の定義

    - API 公開メタデータ: id/name/description ほか（None のフィールドは
      to_info() に含めない＝旧実装でキー自体が無かった機能を再現する）
    - 実行用データ: prompt_template（{user_input}/{context} プレースホルダ）
    - capability: excel_export（応答内の表を Excel 化）等。API には公開しない。
    """

    id: str
    name: str
    description: str
    input_placeholder: Optional[str] = None
    example_prompts: Optional[list[str]] = None
    recommended_files: Optional[str] = None
    tips: Optional[str] = None
    # --- 実行用データ・capability（API 非公開） ---
    prompt_template: str = ""
    excel_export: bool = False

    def to_info(self) -> dict:
        """/api/agents の functions 要素と互換の dict を返す"""
        info: dict = {}
        for key in _INFO_FIELD_ORDER:
            value = getattr(self, key)
            if value is not None:
                info[key] = value
        return info


@dataclass(frozen=True)
class AgentDef:
    """職種エージェント1つ分の宣言的定義

    新しい職種の追加は definitions/<職種>/ パッケージにこの定義を1つ
    置くだけで完結する（enum・レジストリ等の手動更新は不要）。
    """

    agent_type: str
    agent_name: str
    agent_description: str
    system_prompt: str
    functions: list[FunctionDef] = field(default_factory=list)
    # 使用を許可するスキル名（skills/ 配下のディレクトリ名）。順序は
    # システムプロンプトへの指示文連結順になる。
    skills: list[str] = field(default_factory=list)
    # 実行クラスの選択キー（"generic" / "common" 等）。factory で解決する。
    implementation_key: str = "generic"
    # /api/agents・メニューでの表示順
    sort_order: int = 100

    def get_function(self, function_id: str) -> Optional[FunctionDef]:
        for func in self.functions:
            if func.id == function_id:
                return func
        return None

    def to_info(self) -> dict:
        """/api/agents の要素と互換の dict を返す"""
        return {
            "id": self.agent_type,
            "name": self.agent_name,
            "description": self.agent_description,
            "functions": [f.to_info() for f in self.functions],
        }
