"""API 層の回帰テスト（FastAPI TestClient・LLM 呼び出しなし）

- /api/agents のレスポンスがベースラインと一致すること
- 未知 agent_type の検証が router/service 層で行われること
  （Pydantic 層ではなく get_agent() の ValueError → 400/404）
- OpenAPI スキーマが生成可能なこと（循環 import・起動性の検証）
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="module")
def client():
    from app.main import app

    # lifespan は起動時の依存導入等を含むため、ここでは起動せずに検証する
    return TestClient(app)


def test_list_agents_matches_baseline(client):
    expected = json.loads((FIXTURES / "agents_info.json").read_text(encoding="utf-8"))
    res = client.get("/api/agents")
    assert res.status_code == 200
    assert res.json() == {"agents": expected}


def test_get_agent_info_returns_str_id(client):
    res = client.get("/api/agents/legal")
    assert res.status_code == 200
    body = res.json()
    assert body["id"] == "legal"
    assert body["name"] == "法務"


def test_get_agent_info_unknown_returns_404(client):
    res = client.get("/api/agents/no-such-agent")
    assert res.status_code == 404


def test_chat_with_unknown_agent_returns_400(client):
    res = client.post(
        "/api/chat",
        json={"agent_type": "no-such-agent", "function_type": "x", "message": "hi"},
    )
    assert res.status_code == 400


def test_openapi_schema_is_generatable(client):
    res = client.get("/openapi.json")
    assert res.status_code == 200
    paths = res.json()["paths"]
    assert "/api/chat" in paths
    assert "/api/agents" in paths
