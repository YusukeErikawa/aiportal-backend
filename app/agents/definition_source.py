"""エージェント定義の読込元の抽象化

レジストリ構築は必ずこの抽象を経由する。現在は Python モジュール走査
（PythonModuleSource）のみだが、将来の本番要件（Agent設定/Prompt の
Oracle DB 外部化）では DbDefinitionSource を追加実装して差し替える。
その際 definitions/ パッケージはシード/フォールバック/開発用として残せる。

注意: この モジュールは models 層に依存しない（依存方向は
routers → agents → models の一方向を維持し、循環 import を作らない）。
"""
from __future__ import annotations

import importlib
import pkgutil
from abc import ABC, abstractmethod

from ..core.logging import slog
from .agent_def import AgentDef


class DefinitionSource(ABC):
    """エージェント定義の読込元"""

    @abstractmethod
    def get_definitions(self) -> list[AgentDef]:
        """全エージェント定義を表示順で返す"""


class PythonModuleSource(DefinitionSource):
    """definitions/ 配下のパッケージを走査して DEFINITION を収集する

    各パッケージ（definitions/<職種>/）はモジュール属性 ``DEFINITION``
    として AgentDef を1つ公開する。手動の import 追記・レジストリ登録は
    不要で、パッケージを置くだけで発見される。
    """

    def __init__(self, package: str | None = None) -> None:
        # 既定は同階層の definitions パッケージ
        self._package = package or f"{__package__}.definitions"

    def get_definitions(self) -> list[AgentDef]:
        pkg = importlib.import_module(self._package)
        definitions: list[AgentDef] = []
        for module_info in pkgutil.iter_modules(pkg.__path__):
            module = importlib.import_module(f"{self._package}.{module_info.name}")
            definition = getattr(module, "DEFINITION", None)
            if definition is None:
                slog(
                    "agents:definitions:skip",
                    f"definitions/{module_info.name} に DEFINITION がありません（スキップ）",
                )
                continue
            if not isinstance(definition, AgentDef):
                slog(
                    "agents:definitions:skip",
                    f"definitions/{module_info.name} の DEFINITION が AgentDef ではありません（スキップ）",
                )
                continue
            definitions.append(definition)
        return sorted(definitions, key=lambda d: (d.sort_order, d.agent_type))
