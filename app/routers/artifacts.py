"""成果物ダウンロード API（エージェント機構の共通基盤・職種が増えても不変）

PPTX/Excel/画像のダウンロードはすべて「ストアから bytes を返す」同一パターン
のため1ファイルに集約する。URL パスは分割前と互換。
"""
from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from ..auth import current_user
from ..stores import get_artifact, is_valid_download_id

router = APIRouter()


def _get_entry(kind: str, download_id: str, not_found_detail: str) -> dict:
    """ID形式を検証してストアからエントリを取得する"""
    if not is_valid_download_id(download_id):
        raise HTTPException(status_code=400, detail="無効なID形式です")
    entry = get_artifact(kind, download_id)
    if not entry:
        raise HTTPException(status_code=404, detail=not_found_detail)
    return entry


def _attachment_response(content: bytes, filename: str, media_type: str) -> Response:
    filename_encoded = quote(filename)
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{filename_encoded}",
        },
    )


@router.get("/api/presentation/download/{presentation_id}")
async def download_presentation(presentation_id: str, user: dict = Depends(current_user)):
    """一時ストアからPPTXファイルをダウンロード"""
    entry = _get_entry(
        "pptx",
        presentation_id,
        "プレゼンテーションが見つかりません（有効期限切れの可能性）",
    )
    return _attachment_response(
        entry["bytes"],
        f"{entry['title']}.pptx",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    )


@router.get("/api/excel/download/{excel_id}")
async def download_excel(excel_id: str, user: dict = Depends(current_user)):
    """一時ストアから Excel ファイルをダウンロード"""
    entry = _get_entry(
        "excel",
        excel_id,
        "Excelファイルが見つかりません（有効期限切れの可能性）",
    )
    return _attachment_response(
        entry["bytes"],
        f"{entry['title']}.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@router.get("/api/image/{image_id}")
async def get_image(image_id: str, user: dict = Depends(current_user)):
    """一時ストアから画像を取得（チャット画面での表示用）

    ダウンロード（attachment）ではなくインライン表示用に返す。
    """
    entry = _get_entry(
        "image", image_id, "画像が見つかりません（有効期限切れの可能性）"
    )
    return Response(
        content=entry["bytes"],
        media_type=entry.get("mime_type", "image/png"),
        headers={
            "Cache-Control": "private, max-age=3600",
        },
    )


@router.get("/api/image/download/{image_id}")
async def download_image(image_id: str, user: dict = Depends(current_user)):
    """一時ストアから画像をダウンロード（attachment）"""
    entry = _get_entry(
        "image", image_id, "画像が見つかりません（有効期限切れの可能性）"
    )
    title = entry.get("title", "image")
    mime_type = entry.get("mime_type", "image/png")
    ext = ".png" if mime_type == "image/png" else ".jpg"
    return _attachment_response(entry["bytes"], f"{title}{ext}", mime_type)
