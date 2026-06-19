"""エージェントレジストリ

DefinitionSource（現在は definitions/ パッケージ走査）から AgentDef を収集し、
implementation factory で実行クラスを解決する。

職種エージェントの追加は definitions/<職種>/ に1パッケージ置くだけで完結し、
このファイルの編集は不要。特殊な実行クラスを追加する場合のみ
_IMPLEMENTATIONS に implementation_key → クラスの対応を1行足す。
"""
from __future__ import annotations

import threading

from .agent_def import AgentDef, FunctionDef
from .base import BaseAgent
from .common_agent import CommonAgent
from .definition_source import DefinitionSource, PythonModuleSource
from .generic_agent import GenericAgent

# implementation_key → 実行クラス。定義データは Python クラスを参照しない
# （シリアライズ可能性の維持＝将来の DB 外部化の前提）ため、解決はここで行う。
_IMPLEMENTATIONS: dict[str, type[BaseAgent]] = {
    "generic": GenericAgent,
    "common": CommonAgent,
}

# 定義ソース: Oracle（要件5.3）→ 直近キャッシュ → definitions/ シードの3段
# フォールバック。ORACLE_DSN 未設定（D-9）時はシードのみで稼働する。
# TTL キャッシュは OracleDefinitionSource 内部が持つため、毎呼び出しで
# source を引いても DB アクセスは TTL ごとにしか発生しない。
# モジュールロード時には生成せず、初回利用時に遅延初期化する
# （テストで set_definition_source / reset_definition_source により差し替え可能）。
from .oracle_definition_source import OracleDefinitionSource

_source: DefinitionSource | None = None
_source_lock = threading.Lock()


def _get_source() -> DefinitionSource:
    """現在の定義ソースを返す（未初期化なら既定の3段フォールバック構成を生成）

    run_in_threadpool 経由で複数スレッドから同時に初回アクセスされても
    OracleDefinitionSource を一度しか生成しないよう double-checked locking で守る。
    """
    if _source is None:
        with _source_lock:
            if _source is None:
                _set_source(OracleDefinitionSource(fallback=PythonModuleSource()))
    return _source


def _set_source(source: DefinitionSource | None) -> None:
    global _source
    _source = source


def set_definition_source(source: DefinitionSource) -> None:
    """テスト用: 定義ソースを差し替える"""
    with _source_lock:
        _set_source(source)


def reset_definition_source() -> None:
    """テスト用: 定義ソースを未初期化に戻す（次回利用時に既定構成で再生成）"""
    with _source_lock:
        _set_source(None)


def _definitions() -> list[AgentDef]:
    """現在有効な全エージェント定義（表示順）"""
    return _get_source().get_definitions()


def get_agent_definition(agent_type: str) -> AgentDef | None:
    """エージェント定義を返す（存在しなければ None）"""
    key = getattr(agent_type, "value", agent_type)
    for definition in _definitions():
        if definition.agent_type == key:
            return definition
    return None


def get_function_definition(function_type: str) -> FunctionDef | None:
    """機能IDから FunctionDef を返す（capability 参照用）"""
    for definition in _definitions():
        function = definition.get_function(function_type)
        if function is not None:
            return function
    return None


def get_agent(agent_type) -> BaseAgent:
    """エージェントタイプに応じたエージェントインスタンスを取得

    agent_type は str（移行期間中は AgentType enum も可）。
    未知のタイプは ValueError（API 層で HTTP 400 に変換される）。
    """
    key = getattr(agent_type, "value", agent_type)
    definition = get_agent_definition(key)
    if definition is None:
        raise ValueError(f"Unknown agent type: {key}")
    agent_class = _IMPLEMENTATIONS.get(definition.implementation_key, GenericAgent)
    return agent_class(definition)


def get_all_agents_info() -> list[dict]:
    """全エージェントの情報を取得（/api/agents 互換）"""
    return [d.to_info() for d in _definitions()]


__all__ = [
    "AgentDef",
    "FunctionDef",
    "BaseAgent",
    "GenericAgent",
    "CommonAgent",
    "DefinitionSource",
    "PythonModuleSource",
    "get_agent",
    "get_agent_definition",
    "get_function_definition",
    "get_all_agents_info",
    "set_definition_source",
    "reset_definition_source",
]
