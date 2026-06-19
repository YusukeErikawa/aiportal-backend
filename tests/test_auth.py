"""認証（EasyAuth 移植＋AUTH_MODE 切替）のテスト"""
from __future__ import annotations

import base64
import json

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.auth import current_user
from app.auth.easyauth import _parse_client_principal
from app.core.settings import get_settings


def _principal_header(oid: str = "oid-123", email: str = "user@example.com", name: str = "山田太郎") -> str:
    payload = {
        "claims": [
            {"typ": "http://schemas.microsoft.com/identity/claims/objectidentifier", "val": oid},
            {"typ": "preferred_username", "val": email},
            {"typ": "name", "val": name},
        ]
    }
    return base64.b64encode(json.dumps(payload).encode("utf-8")).decode("ascii")


@pytest.fixture
def auth_app():
    app = FastAPI()

    @app.get("/whoami")
    def whoami(user: dict = Depends(current_user)):
        return user

    return TestClient(app)


class TestParseClientPrincipal:
    def test_parses_oid_email_name(self):
        user = _parse_client_principal(_principal_header())
        assert user == {"oid": "oid-123", "email": "user@example.com", "name": "山田太郎"}

    def test_returns_none_for_missing_header(self):
        assert _parse_client_principal(None) is None
        assert _parse_client_principal("") is None

    def test_returns_none_for_broken_header(self):
        assert _parse_client_principal("not-base64!!") is None


class TestAuthModeNone:
    """AUTH_MODE=none（既定・VM デプロイ互換）: 認証なしで固定ユーザー"""

    def test_returns_anonymous_user_without_header(self, auth_app, monkeypatch):
        monkeypatch.setattr(get_settings(), "auth_mode", "none")
        res = auth_app.get("/whoami")
        assert res.status_code == 200
        assert res.json()["oid"] == "anonymous"


class TestAuthModeEasyAuth:
    """AUTH_MODE=easyauth: 基盤 require_user に委譲"""

    def test_unauthenticated_returns_401(self, auth_app, monkeypatch):
        monkeypatch.setattr(get_settings(), "auth_mode", "easyauth")
        # TestClient の host は "testclient" でありローカルバイパスは効かない
        res = auth_app.get("/whoami")
        assert res.status_code == 401

    def test_valid_principal_header_returns_user(self, auth_app, monkeypatch):
        monkeypatch.setattr(get_settings(), "auth_mode", "easyauth")
        res = auth_app.get(
            "/whoami", headers={"X-MS-CLIENT-PRINCIPAL": _principal_header(oid="abc")}
        )
        assert res.status_code == 200
        assert res.json()["oid"] == "abc"

    def test_principal_without_oid_returns_401(self, auth_app, monkeypatch):
        monkeypatch.setattr(get_settings(), "auth_mode", "easyauth")
        payload = base64.b64encode(
            json.dumps({"claims": [{"typ": "name", "val": "名前だけ"}]}).encode()
        ).decode()
        res = auth_app.get("/whoami", headers={"X-MS-CLIENT-PRINCIPAL": payload})
        assert res.status_code == 401
