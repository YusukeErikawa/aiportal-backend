"""チャット履歴永続化（C-3）のテスト

実 Oracle には接続しない:
- graceful degradation（ORACLE_DSN 未設定＝既定）の挙動
- 永続化有効時の契約（room_id 採番・message_order・403）はリポジトリをモックして検証
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.models.api_models import ChatResult


@pytest.fixture
def client():
    from app.main import app

    return TestClient(app)


class _FakeAgent:
    def chat(self, function_type, user_input, context=None, history=None):
        return ChatResult(text="応答テキスト", usage={})


class TestGracefulDegradation:
    """ORACLE_DSN 未設定（既定）: 履歴永続化はオフで全機能が従来どおり動く"""

    def test_chatrooms_returns_empty(self, client):
        res = client.get("/api/chatrooms")
        assert res.status_code == 200
        assert res.json() == {"rooms": [], "persistence_enabled": False}

    def test_messages_returns_503(self, client):
        assert client.get("/api/messages", params={"room_id": "x"}).status_code == 503

    def test_patch_endpoints_return_503(self, client):
        assert client.patch("/api/chatrooms/x/title", json={"title": "t"}).status_code == 503
        assert client.patch("/api/chatrooms/x/pin", json={"pinned": True}).status_code == 503
        assert client.patch("/api/chatrooms/x/delete").status_code == 503

    def test_chat_works_without_room_id(self, client, monkeypatch):
        from app.routers import chat as chat_router

        monkeypatch.setattr(chat_router, "get_agent", lambda agent_type: _FakeAgent())
        res = client.post(
            "/api/chat",
            json={"agent_type": "legal", "function_type": "legal_faq", "message": "hi"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["response"] == "応答テキスト"
        assert "room_id" not in body  # 永続化オフでは付与しない


class TestPersistenceEnabled:
    """永続化有効時（oracle_db.is_available をモック）の契約"""

    @pytest.fixture
    def enabled(self, monkeypatch):
        from app.routers import chat as chat_router
        from app.routers import chatrooms as chatrooms_router

        monkeypatch.setattr(chat_router.oracle_db, "is_available", lambda: True)
        monkeypatch.setattr(chatrooms_router.oracle_db, "is_available", lambda: True)

    def test_chat_returns_room_id_and_order(self, client, monkeypatch, enabled):
        from app.infra.repositories.chat_history_repository import ChatHistoryRepository
        from app.routers import chat as chat_router

        saved = {}

        def fake_ensure_room(*, room_id, category_id, user_oid, room_name):
            saved["category_id"] = category_id
            return room_id or "room-new-001"

        def fake_save_turn(*, room_id, user_oid, user_content, assistant_content):
            saved["pair"] = (user_content, assistant_content)
            return 2

        monkeypatch.setattr(chat_router, "get_agent", lambda agent_type: _FakeAgent())
        monkeypatch.setattr(ChatHistoryRepository, "ensure_room", fake_ensure_room)
        monkeypatch.setattr(ChatHistoryRepository, "save_turn", fake_save_turn)

        res = client.post(
            "/api/chat",
            json={"agent_type": "legal", "function_type": "legal_faq", "message": "質問です"},
        )
        body = res.json()
        assert body["room_id"] == "room-new-001"
        assert body["message_order"] == 2
        assert saved["category_id"] == "legal:legal_faq"
        assert saved["pair"] == ("質問です", "応答テキスト")

    def test_chat_with_existing_room_id_is_reused(self, client, monkeypatch, enabled):
        from app.infra.repositories.chat_history_repository import ChatHistoryRepository
        from app.routers import chat as chat_router

        monkeypatch.setattr(chat_router, "get_agent", lambda agent_type: _FakeAgent())
        monkeypatch.setattr(
            ChatHistoryRepository, "ensure_room",
            lambda *, room_id, category_id, user_oid, room_name: room_id,
        )
        monkeypatch.setattr(
            ChatHistoryRepository, "save_turn",
            lambda *, room_id, user_oid, user_content, assistant_content: 6,
        )
        res = client.post(
            "/api/chat",
            json={
                "agent_type": "legal", "function_type": "legal_faq",
                "message": "続き", "room_id": "room-keep",
            },
        )
        assert res.json()["room_id"] == "room-keep"

    def test_foreign_room_returns_403(self, client, monkeypatch, enabled):
        from app.infra.repositories.chat_history_repository import (
            ChatHistoryRepository,
            PermissionDenied,
        )
        from app.routers import chat as chat_router

        def deny(**kwargs):
            raise PermissionDenied("他ユーザーのルームです。")

        monkeypatch.setattr(chat_router, "get_agent", lambda agent_type: _FakeAgent())
        monkeypatch.setattr(ChatHistoryRepository, "ensure_room", deny)
        res = client.post(
            "/api/chat",
            json={
                "agent_type": "legal", "function_type": "legal_faq",
                "message": "x", "room_id": "others-room",
            },
        )
        assert res.status_code == 403

    def test_save_failure_does_not_break_response(self, client, monkeypatch, enabled):
        """履歴保存失敗でもチャット応答は成功で返る（C-3a 方針）"""
        from app.infra.repositories.chat_history_repository import (
            ChatHistoryError,
            ChatHistoryRepository,
        )
        from app.routers import chat as chat_router

        def fail_save(**kwargs):
            raise ChatHistoryError("保存に失敗しました")

        monkeypatch.setattr(chat_router, "get_agent", lambda agent_type: _FakeAgent())
        monkeypatch.setattr(
            ChatHistoryRepository, "ensure_room",
            lambda *, room_id, category_id, user_oid, room_name: "room-x",
        )
        monkeypatch.setattr(ChatHistoryRepository, "save_turn", fail_save)
        res = client.post(
            "/api/chat",
            json={"agent_type": "legal", "function_type": "legal_faq", "message": "x"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["response"] == "応答テキスト"
        assert body["room_id"] == "room-x"  # ルームは確保済み
        assert "message_order" not in body  # 保存は失敗

    def test_chatrooms_list_and_patch(self, client, monkeypatch, enabled):
        from app.infra.repositories.chat_history_repository import ChatHistoryRepository

        monkeypatch.setattr(
            ChatHistoryRepository, "list_rooms",
            lambda user_oid: [{"room_id": "r1", "room_name": "会話1", "pinned": False,
                               "category_id": "legal:legal_faq",
                               "created_at": None, "last_message_at": None}],
        )
        res = client.get("/api/chatrooms")
        assert res.json()["persistence_enabled"] is True
        assert res.json()["rooms"][0]["room_id"] == "r1"

        called = {}
        monkeypatch.setattr(
            ChatHistoryRepository, "update_title",
            lambda room_id, user_oid, new_title: called.update(title=new_title),
        )
        assert client.patch("/api/chatrooms/r1/title", json={"title": "新名"}).status_code == 200
        assert called["title"] == "新名"
