"""PowerPoint 直接生成 API（レガシー・専用機能）

チャット経由のスライド生成（sales_presentation_draft）とは別の、
プレゼン内容を直接 POST して PPTX を得る旧エンドポイント。
"""
from __future__ import annotations

import time
import traceback

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool

from ..agents import get_agent
from ..auth import current_user
from ..core.logging import slog
from ..models import PresentationRequest
from ..stores import extract_pptx_from_text

router = APIRouter()


@router.post("/api/presentation/generate")
async def generate_presentation(request: PresentationRequest, user: dict = Depends(current_user)):
    """PowerPointを生成（SDK Agent 経由）

    sales エージェントの chat() を使ってスライド生成を実行し、
    artifacts から PPTX を取得して一時ストアに保存する。
    """
    try:
        t0 = time.time()
        slog("presentation:generate:start", {"title": request.title})

        agent = get_agent("sales")

        # 同期的な agent.chat はイベントループをブロックするためスレッドプールへ退避
        result = await run_in_threadpool(
            agent.chat,
            function_type="sales_presentation_draft",
            user_input=request.content,
            context=f"タイトル: {request.title}" if request.title else None,
        )

        generation_time_ms = int((time.time() - t0) * 1000)
        slog("presentation:generate:done", {"generation_time_ms": generation_time_ms})

        # ChatResult のテキストから PPTX パスを抽出してストアに登録
        artifacts = extract_pptx_from_text(result.text)
        pptx_artifact = next((a for a in artifacts if a.get("download_id")), None)

        if not pptx_artifact:
            raise HTTPException(
                status_code=500,
                detail="PowerPoint生成エラー: ファイルが生成されませんでした",
            )

        return {
            "id": pptx_artifact["download_id"],
            "title": pptx_artifact.get("title", request.title),
            "slide_count": pptx_artifact.get("slide_count", 0),
            "file_size": pptx_artifact.get("size", 0),
            "generation_time_ms": generation_time_ms,
        }
    except HTTPException:
        raise
    except Exception as e:
        slog("presentation:generate:error", repr(e), traceback.format_exc())
        raise HTTPException(
            status_code=500, detail="PowerPoint生成中にエラーが発生しました"
        )
