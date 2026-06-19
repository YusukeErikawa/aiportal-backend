# auth/easyauth.py
# 共通基盤（aichat-backend auth/easyauth.py）から移植。
# A-0 方針: import 文のみ当リポジトリのパッケージ構成へ書き換え、ロジックは無改変。
import base64
import json
from typing import Dict, Optional

from fastapi import Request, WebSocket

from ..core.logging import slog


def _parse_client_principal(header_value: Optional[str]) -> Optional[Dict[str, str]]:
    """
    EasyAuth が付与する client principal ヘッダをパースして、
    利用しやすい最小限のユーザー情報（oid / email / name）を返す。

    想定ヘッダ:
      - X-MS-CLIENT-PRINCIPAL（App Service Authentication / EasyAuth）
      - 値は base64 された JSON
    """
    if not header_value:
        return None

    try:
        decoded = base64.b64decode(header_value).decode("utf-8")
        data = json.loads(decoded)

        # claims から必要な情報を抽出
        claims = data.get("claims") or []
        claim_map = {c.get("typ"): c.get("val") for c in claims if isinstance(c, dict)}

        # oid は Entra ID の Object ID
        oid = (claim_map.get("http://schemas.microsoft.com/identity/claims/objectidentifier") or "").strip()

        # メールは複数パターンがあり得るため、候補を順に見る
        email = (
            (claim_map.get("preferred_username") or "").strip()
            or (claim_map.get("http://schemas.xmlsoap.org/ws/2005/05/identity/claims/emailaddress") or "").strip()
            or (claim_map.get("email") or "").strip()
        )

        # 表示名
        name = (
            (claim_map.get("name") or "").strip()
            or (claim_map.get("http://schemas.xmlsoap.org/ws/2005/05/identity/claims/name") or "").strip()
            or (data.get("userDetails") or "").strip()
        )

        if not (oid or email or name):
            return None

        return {
            "oid": oid,
            "email": email,
            "name": name,
        }

    except Exception as e:
        # 認証ヘッダの壊れで落ちないようにする
        slog("easyauth:parse:error", repr(e))
        return None


def get_current_user(request: Request) -> Optional[Dict[str, str]]:
    """
    HTTP リクエスト（FastAPI Request）から、認証済みユーザー情報を取得する。
    未認証の場合は None を返す。
    """
    # ヘッダは環境により大文字/小文字が揺れる可能性があるため両方を見る
    header_value = request.headers.get("X-MS-CLIENT-PRINCIPAL") or request.headers.get("x-ms-client-principal")
    user = _parse_client_principal(header_value)

    # 必要ならデバッグログを出す（個人情報の扱いに注意）
    if user:
        slog("easyauth:user:http", {"oid": user.get("oid"), "email": user.get("email")})
    else:
        slog("easyauth:user:http:none")

    return user


def get_current_user_from_ws(websocket: WebSocket) -> Optional[Dict[str, str]]:
    """
    WebSocket（FastAPI WebSocket）から、認証済みユーザー情報を取得する。
    未認証の場合は None を返す。
    """
    header_value = websocket.headers.get("X-MS-CLIENT-PRINCIPAL") or websocket.headers.get("x-ms-client-principal")
    user = _parse_client_principal(header_value)

    if user:
        slog("easyauth:user:ws", {"oid": user.get("oid"), "email": user.get("email")})
    else:
        slog("easyauth:user:ws:none")

    return user
