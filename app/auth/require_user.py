# auth/require_user.py
# 共通基盤（aichat-backend auth/require_user.py）から移植。
# A-0 方針: import 文のみ当リポジトリのパッケージ構成へ書き換え、ロジックは無改変。
# AUTH_MODE による切替は auth/__init__.py のラッパー（current_user）が担う。
from fastapi import Request, HTTPException
from .easyauth import get_current_user

LOCAL_HOSTS = {"127.0.0.1", "localhost"}

def _is_local_request(request: Request) -> bool:
    """ローカル実行かどうかを厳密に判定"""
    host = request.client.host if request.client else ""
    return (
        host in LOCAL_HOSTS
        and "x-ms-client-principal" not in request.headers
    )

def require_user(request: Request):
    """
    App Service: 必ず認証必須
    ローカル: 認証バイパス
    """
    # ✅ ローカル開発専用
    if _is_local_request(request):
        return {
            "oid": "local-user",
            "email": "local@example.com",
            "name": "Local User",
        }

    # ✅ App Service 環境
    user = get_current_user(request)
    if not user or not user.get("oid"):
        raise HTTPException(status_code=401, detail="未認証です。")

    return user
