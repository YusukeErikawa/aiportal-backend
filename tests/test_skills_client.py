"""backend 側スキルクライアント（app/skills）のテスト

D-10: 指示文の HTTP フェッチ（TTL キャッシュ・縮退）と
function middleware（least-privilege 検証・PPTX 成果物回収）を検証する。
HTTP は httpx.get のモックで代替し、実 MCP サーバには接続しない。
"""
from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest

from app import artifact_context
from app import skills as skills_client
from app.core.settings import get_settings


@pytest.fixture(autouse=True)
def _clean_cache():
    skills_client.reset_instructions_cache_for_tests()
    yield
    skills_client.reset_instructions_cache_for_tests()


def _enable_mcp(monkeypatch, url: str = "http://127.0.0.1:8100"):
    monkeypatch.setattr(get_settings(), "mcp_skills_url", url)


# ------------------------------------------------------------
# get_instructions_for（HTTP フェッチ＋TTL キャッシュ＋縮退）
# ------------------------------------------------------------


def test_instructions_disabled_without_url(monkeypatch):
    monkeypatch.setattr(get_settings(), "mcp_skills_url", "")

    def fail_get(*a, **kw):  # HTTP には到達しないこと
        raise AssertionError("HTTP should not be called")

    monkeypatch.setattr("httpx.get", fail_get)
    assert skills_client.get_instructions_for(["slides"]) == ""


def test_instructions_empty_list_skips_http(monkeypatch):
    _enable_mcp(monkeypatch)
    monkeypatch.setattr(
        "httpx.get", lambda *a, **kw: pytest.fail("HTTP should not be called")
    )
    assert skills_client.get_instructions_for([]) == ""


def test_instructions_fetch_and_ttl_cache(monkeypatch):
    _enable_mcp(monkeypatch)
    calls = []

    def fake_get(url, params=None, timeout=None):
        calls.append((url, dict(params or {})))
        return SimpleNamespace(text="INSTRUCTIONS", raise_for_status=lambda: None)

    monkeypatch.setattr("httpx.get", fake_get)

    assert skills_client.get_instructions_for(["slides"]) == "INSTRUCTIONS"
    assert skills_client.get_instructions_for(["slides"]) == "INSTRUCTIONS"
    # TTL 内の2回目はキャッシュで返る（HTTP は1回だけ）
    assert len(calls) == 1
    assert calls[0][0] == "http://127.0.0.1:8100/skills/instructions"
    assert calls[0][1] == {"names": "slides"}


def test_instructions_stale_cache_on_failure(monkeypatch):
    _enable_mcp(monkeypatch)
    monkeypatch.setattr(
        "httpx.get",
        lambda *a, **kw: SimpleNamespace(text="CACHED", raise_for_status=lambda: None),
    )
    assert skills_client.get_instructions_for(["slides"]) == "CACHED"

    # TTL を強制失効させ、フェッチが失敗する状況にする → 直近キャッシュで継続
    monkeypatch.setattr(skills_client, "_TTL_SECONDS", 0)

    def boom(*a, **kw):
        raise ConnectionError("server down")

    monkeypatch.setattr("httpx.get", boom)
    assert skills_client.get_instructions_for(["slides"]) == "CACHED"


def test_instructions_degrade_to_empty_without_cache(monkeypatch):
    _enable_mcp(monkeypatch)

    def boom(*a, **kw):
        raise ConnectionError("server down")

    monkeypatch.setattr("httpx.get", boom)
    assert skills_client.get_instructions_for(["slides"]) == ""


# ------------------------------------------------------------
# create_skills_tool
# ------------------------------------------------------------


def test_create_skills_tool_disabled_without_url(monkeypatch):
    monkeypatch.setattr(get_settings(), "mcp_skills_url", "")
    assert skills_client.create_skills_tool() is None


def test_create_skills_tool_points_to_mcp_endpoint(monkeypatch):
    _enable_mcp(monkeypatch, "http://127.0.0.1:8100/")
    tool = skills_client.create_skills_tool()
    assert tool is not None
    assert str(tool.url).rstrip("/") == "http://127.0.0.1:8100/mcp"


# ------------------------------------------------------------
# create_skills_middleware（least-privilege＋PPTX 回収）
# ------------------------------------------------------------


def _make_context(function_name: str, arguments: dict, result=None):
    return SimpleNamespace(
        function=SimpleNamespace(name=function_name),
        arguments=arguments,
        result=result,
    )


def _run_middleware(middleware, context, next_result=None):
    called = {"next": False}

    async def call_next():
        called["next"] = True
        if next_result is not None:
            context.result = next_result

    asyncio.run(middleware(context, call_next))
    return called["next"]


def test_middleware_denies_unassigned_skill():
    middleware = skills_client.create_skills_middleware(["email-review"])
    context = _make_context("run_skill_script", {"skill": "slides", "script": "x.py"})

    next_called = _run_middleware(middleware, context)

    assert next_called is False  # MCP サーバへ到達させない
    assert "not available" in context.result
    assert "email-review" in context.result


def test_middleware_allows_assigned_skill():
    middleware = skills_client.create_skills_middleware(["slides"])
    context = _make_context("load_skill", {"skill": "slides"})

    next_called = _run_middleware(middleware, context, next_result="SKILL BODY")

    assert next_called is True
    assert context.result == "SKILL BODY"


def test_middleware_passes_through_non_skill_tools():
    middleware = skills_client.create_skills_middleware(["slides"])
    context = _make_context("some_other_tool", {"skill": "not-checked"})

    assert _run_middleware(middleware, context, next_result="OK") is True
    assert context.result == "OK"


def test_middleware_collects_pptx_artifact(tmp_path):
    middleware = skills_client.create_skills_middleware(["slides"])
    pptx_path = tmp_path / "deck.pptx"
    pptx_path.write_bytes(b"PK-fake-pptx")
    script_output = json.dumps(
        {"success": True, "path": str(pptx_path), "title": "テスト資料"},
        ensure_ascii=False,
    )
    context = _make_context(
        "run_skill_script",
        {"skill": "slides", "script": "scripts/generate_template_pptx.py"},
    )

    collected = artifact_context.begin_collection()
    try:
        _run_middleware(middleware, context, next_result=script_output)
    finally:
        artifact_context.end_collection()

    # スクリプト出力に download_id が追記され、成果物が回収されている
    data = json.loads(context.result)
    assert data["download_id"]
    assert len(collected) == 1
    assert collected[0]["download_id"] == data["download_id"]
    assert collected[0]["title"] == "テスト資料"

    from app.stores import get_artifact

    stored = get_artifact("pptx", data["download_id"])
    assert stored is not None


def test_middleware_collects_pptx_from_content_list(tmp_path):
    """MCP ツールの結果がコンテンツ要素（.text 持ち）のリストで返る形にも対応する"""
    middleware = skills_client.create_skills_middleware(["slides"])
    pptx_path = tmp_path / "deck2.pptx"
    pptx_path.write_bytes(b"PK-fake-pptx-2")
    script_output = json.dumps({"success": True, "path": str(pptx_path), "title": "T"})
    item = SimpleNamespace(text=script_output)
    context = _make_context("run_skill_script", {"skill": "slides", "script": "s.py"})

    collected = artifact_context.begin_collection()
    try:
        _run_middleware(middleware, context, next_result=[item])
    finally:
        artifact_context.end_collection()

    assert len(collected) == 1
    assert json.loads(item.text)["download_id"] == collected[0]["download_id"]


def test_middleware_leaves_non_pptx_output_untouched():
    middleware = skills_client.create_skills_middleware(["slides"])
    context = _make_context("run_skill_script", {"skill": "slides", "script": "s.py"})

    collected = artifact_context.begin_collection()
    try:
        _run_middleware(middleware, context, next_result="plain text output")
    finally:
        artifact_context.end_collection()

    assert context.result == "plain text output"
    assert collected == []
