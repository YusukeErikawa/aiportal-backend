"""認証（共通基盤 EasyAuth 整合）

- easyauth.py / require_user.py は共通基盤からの移植（ロジック無改変）
- current_user は当リポジトリ固有のラッパー（FastAPI 依存性）:
  AUTH_MODE による切替を担い、VM デプロイ（タスクスケジューラ実行・EasyAuth なし）
  でも動作する現行互換を維持する

    AUTH_MODE=none（既定）: 認証スキップ。固定のダミーユーザーを返す（VM 運用互換）
    AUTH_MODE=easyauth    : 基盤の require_user に委譲（未認証は 401）

エンドポイントでは `user: dict = Depends(current_user)` を使う。
"""
from __future__ import annotations

from fastapi import Request

from ..core.settings import get_settings
from .easyauth import get_current_user, get_current_user_from_ws
from .require_user import require_user

# AUTH_MODE=none のときに返す固定ユーザー（VM 運用互換。
# チャット履歴等の所有者として一貫した oid を持たせる）
_ANONYMOUS_USER = {
    "oid": "anonymous",
    "email": "anonymous@local",
    "name": "Anonymous User",
}


def current_user(request: Request) -> dict:
    """FastAPI 依存性: AUTH_MODE に応じて認証ユーザーを返す"""
    # auth_mode は呼び出し時に get_settings() 経由で読む
    # （テストでの設定インスタンスへの monkeypatch を可能にするため）
    if get_settings().auth_mode != "easyauth":
        return dict(_ANONYMOUS_USER)
    return require_user(request)


__all__ = [
    "current_user",
    "require_user",
    "get_current_user",
    "get_current_user_from_ws",
]
