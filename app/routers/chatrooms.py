"""チャット履歴 API（エージェント機構の共通基盤・職種が増えても不変）

履歴の永続化先は Oracle（PORTAL_CHAT_ROOMS / PORTAL_CHAT_MESSAGES）。
ORACLE_DSN 未設定時（D-9: graceful degradation）は一覧が空・更新系は 503 を返し、
チャット機能自体は従来どおり動作する。
メッセージ明細は基盤互換の `GET /api/messages?room_id=...` 形式。
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from ..auth import current_user
from ..infra import oracle_db
from ..infra.repositories.chat_history_repository import (
    ChatHistoryError,
    ChatHistoryRepository,
    PermissionDenied,
)

# Oracle への同期 I/O はイベントループをブロックするため、全エンドポイントで
# run_in_threadpool に退避する（chat.py と同方針）
router = APIRouter()

_DISABLED_DETAIL = "履歴永続化が無効です（ORACLE_DSN 未設定）。"


def _require_oracle() -> None:
    if not oracle_db.is_available():
        raise HTTPException(status_code=503, detail=_DISABLED_DETAIL)


class TitleUpdateRequest(BaseModel):
    title: str


class PinUpdateRequest(BaseModel):
    pinned: bool


@router.get("/api/chatrooms")
async def list_chatrooms(user: dict = Depends(current_user)):
    """ログインユーザーのチャットルーム一覧を返す（永続化無効時は空リスト）"""
    if not oracle_db.is_available():
        return {"rooms": [], "persistence_enabled": False}
    try:
        rooms = await run_in_threadpool(ChatHistoryRepository.list_rooms, user["oid"])
    except ChatHistoryError as e:
        raise HTTPException(status_code=500, detail=str(e))
    return {"rooms": rooms, "persistence_enabled": True}


@router.get("/api/messages")
async def list_messages(room_id: str, user: dict = Depends(current_user)):
    """ルームのメッセージ明細を返す（基盤互換のクエリパラメータ形式）"""
    _require_oracle()
    try:
        messages = await run_in_threadpool(
            ChatHistoryRepository.list_messages, room_id, user["oid"]
        )
    except PermissionDenied as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ChatHistoryError as e:
        raise HTTPException(status_code=500, detail=str(e))
    return {"room_id": room_id, "messages": messages}


@router.patch("/api/chatrooms/{room_id}/title")
async def update_chatroom_title(
    room_id: str, request: TitleUpdateRequest, user: dict = Depends(current_user)
):
    _require_oracle()
    if not request.title.strip():
        raise HTTPException(status_code=400, detail="タイトルが空です。")
    try:
        await run_in_threadpool(
            ChatHistoryRepository.update_title, room_id, user["oid"], request.title.strip()
        )
    except PermissionDenied as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ChatHistoryError as e:
        raise HTTPException(status_code=500, detail=str(e))
    return {"room_id": room_id, "title": request.title.strip()}


@router.patch("/api/chatrooms/{room_id}/pin")
async def update_chatroom_pin(
    room_id: str, request: PinUpdateRequest, user: dict = Depends(current_user)
):
    _require_oracle()
    try:
        await run_in_threadpool(
            ChatHistoryRepository.update_pin, room_id, user["oid"], request.pinned
        )
    except PermissionDenied as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ChatHistoryError as e:
        raise HTTPException(status_code=500, detail=str(e))
    return {"room_id": room_id, "pinned": request.pinned}


@router.patch("/api/chatrooms/{room_id}/delete")
async def delete_chatroom(room_id: str, user: dict = Depends(current_user)):
    """論理削除（基盤と同じくレコードは保持する）"""
    _require_oracle()
    try:
        await run_in_threadpool(ChatHistoryRepository.update_delete, room_id, user["oid"])
    except PermissionDenied as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ChatHistoryError as e:
        raise HTTPException(status_code=500, detail=str(e))
    return {"room_id": room_id, "deleted": True}
