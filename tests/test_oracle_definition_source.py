"""OracleDefinitionSource（3段フォールバック）のテスト

実 Oracle には接続せず、_load_from_db と oracle_db.is_available をモックして
「DB成功→キャッシュ」「失敗→直近キャッシュ」「キャッシュ無し→シード」を検証する。
"""
from __future__ import annotations

import pytest

from app.agents.agent_def import AgentDef
from app.agents.oracle_definition_source import OracleDefinitionSource


def _def(agent_type: str) -> AgentDef:
    return AgentDef(
        agent_type=agent_type,
        agent_name=agent_type,
        agent_description="d",
        system_prompt="p",
    )


class _SeedSource:
    def __init__(self):
        self.calls = 0

    def get_definitions(self):
        self.calls += 1
        return [_def("seed-agent")]


@pytest.fixture
def enabled(monkeypatch):
    from app.agents import oracle_definition_source as mod

    monkeypatch.setattr(mod.oracle_db, "is_available", lambda: True)


def test_dsn_unset_falls_back_to_seed(monkeypatch):
    from app.agents import oracle_definition_source as mod

    monkeypatch.setattr(mod.oracle_db, "is_available", lambda: False)
    seed = _SeedSource()
    source = OracleDefinitionSource(fallback=seed)
    assert [d.agent_type for d in source.get_definitions()] == ["seed-agent"]
    assert seed.calls == 1


def test_db_success_is_cached_within_ttl(monkeypatch, enabled):
    source = OracleDefinitionSource(fallback=_SeedSource())
    loads = {"count": 0}

    def fake_load(self=None):
        loads["count"] += 1
        return [_def("db-agent")]

    monkeypatch.setattr(source, "_load_from_db", fake_load)
    assert source.get_definitions()[0].agent_type == "db-agent"
    assert source.get_definitions()[0].agent_type == "db-agent"
    assert loads["count"] == 1  # TTL 内は再読込しない


def test_db_failure_uses_stale_cache(monkeypatch, enabled):
    source = OracleDefinitionSource(fallback=_SeedSource())
    monkeypatch.setattr(source, "_load_from_db", lambda: [_def("db-agent")])
    source.get_definitions()  # キャッシュ形成

    # TTL を強制失効させ、次の読込を失敗させる
    source._cached_at = 0.0
    def boom():
        raise RuntimeError("db down")
    monkeypatch.setattr(source, "_load_from_db", boom)

    result = source.get_definitions()
    assert [d.agent_type for d in result] == ["db-agent"]  # 直近キャッシュで継続


def test_db_failure_without_cache_falls_back_to_seed(monkeypatch, enabled):
    seed = _SeedSource()
    source = OracleDefinitionSource(fallback=seed)

    def boom():
        raise RuntimeError("db down")
    monkeypatch.setattr(source, "_load_from_db", boom)

    result = source.get_definitions()
    assert [d.agent_type for d in result] == ["seed-agent"]
