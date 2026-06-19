"""POST /api/chat/stream（SSE）のテスト

実 LLM は呼ばず、get_agent をモックしてイベントの枠組み
（delta → done、エラー時 error、開始前バリデーション 400）を検証する。
"""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app.models.api_models import ChatResult


def _parse_sse(body: str) -> list[tuple[str, dict]]:
    events = []
    for block in body.strip().split("\n\n"):
        lines = block.splitlines()
        event = next(l[len("event: "):] for l in lines if l.startswith("event: "))
        data = next(l[len("data: "):] for l in lines if l.startswith("data: "))
        events.append((event, json.loads(data)))
    return events


class _FakeAgent:
    async def chat_stream(self, function_type, user_input, context=None, history=None):
        yield ("delta", "こん")
        yield ("delta", "にちは")
        yield ("done", ChatResult(text="こんにちは", usage={"total_tokens": 5}))


class _FakeAgentWithArtifact:
    async def chat_stream(self, function_type, user_input, context=None, history=None):
        from app import artifact_context

        yield ("delta", "資料を作成しました")
        # スキルスクリプトの成果物回収を模擬（リクエストスコープに追加）
        artifact_context.add_artifact({"type": "pptx", "download_id": "abcdefabcdef"})
        yield ("done", ChatResult(text="資料を作成しました", usage={}))


class _FailingAgent:
    async def chat_stream(self, function_type, user_input, context=None, history=None):
        yield ("delta", "途中まで")
        raise RuntimeError("boom")


@pytest.fixture
def client():
    from app.main import app

    return TestClient(app)


def _post_stream(client, payload):
    return client.post("/api/chat/stream", json=payload)


def test_stream_yields_deltas_then_done(client, monkeypatch):
    from app.routers import chat as chat_router

    monkeypatch.setattr(chat_router, "get_agent", lambda agent_type: _FakeAgent())
    res = _post_stream(client, {"agent_type": "legal", "function_type": "legal_faq", "message": "hi"})
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/event-stream")

    events = _parse_sse(res.text)
    assert [e for e, _ in events] == ["delta", "delta", "done"]
    assert events[0][1]["text"] == "こん"
    done = events[-1][1]
    # 既存 /api/chat と同形のレスポンス
    assert done["response"] == "こんにちは"
    assert done["agent_type"] == "legal"
    assert done["usage"] == {"total_tokens": 5}


def test_stream_collects_skill_artifacts(client, monkeypatch):
    from app.routers import chat as chat_router

    monkeypatch.setattr(chat_router, "get_agent", lambda agent_type: _FakeAgentWithArtifact())
    res = _post_stream(client, {"agent_type": "sales", "function_type": "sales_presentation_draft", "message": "作って"})
    events = _parse_sse(res.text)
    done = dict(events)["done"]
    assert done["artifacts"] == [{"type": "pptx", "download_id": "abcdefabcdef"}]


def test_stream_emits_error_event_on_failure(client, monkeypatch):
    from app.routers import chat as chat_router

    monkeypatch.setattr(chat_router, "get_agent", lambda agent_type: _FailingAgent())
    res = _post_stream(client, {"agent_type": "legal", "function_type": "legal_faq", "message": "hi"})
    events = _parse_sse(res.text)
    assert events[-1][0] == "error"
    assert "エラー" in events[-1][1]["detail"]


def test_stream_unknown_agent_returns_400_before_streaming(client):
    res = _post_stream(client, {"agent_type": "no-such", "function_type": "x", "message": "hi"})
    assert res.status_code == 400


class _NoDoneAgent:
    async def chat_stream(self, function_type, user_input, context=None, history=None):
        yield ("delta", "途中まで出して")
        # done を yield せずに終了（接続断・サーバ側中断の模擬）


def test_stream_without_done_ends_cleanly(client, monkeypatch):
    """done 欠落時もストリーム自体は正常終了する（フロントは受信済み内容で確定する設計）"""
    from app.routers import chat as chat_router

    monkeypatch.setattr(chat_router, "get_agent", lambda agent_type: _NoDoneAgent())
    res = _post_stream(client, {"agent_type": "legal", "function_type": "legal_faq", "message": "hi"})
    assert res.status_code == 200
    events = _parse_sse(res.text)
    assert [e for e, _ in events] == ["delta"]


def test_common_meeting_diagram_streams_as_single_chunk(client, monkeypatch):
    """打ち合わせ図解は非ストリーム実行＋一括 delta のフォールバック経路を通る"""
    from app.agents import get_agent
    from app.models.api_models import ChatResult
    from app.routers import chat as chat_router

    agent = get_agent("common")
    monkeypatch.setattr(
        agent,
        "_handle_meeting_diagram",
        lambda user_input, context, history: ChatResult(
            text="図解の要約", usage={}, artifacts=[{"type": "image", "download_id": "a" * 12}]
        ),
    )
    monkeypatch.setattr(chat_router, "get_agent", lambda agent_type: agent)

    res = _post_stream(
        client,
        {"agent_type": "common", "function_type": "common_meeting_diagram", "message": "議事録"},
    )
    events = _parse_sse(res.text)
    assert [e for e, _ in events] == ["delta", "done"]
    done = dict(events)["done"]
    assert done["response"] == "図解の要約"
    assert done["artifacts"][0]["type"] == "image"
