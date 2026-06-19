"""画像編集 API（専用機能: ImageEditPage / ColorChangePage 用）

チャットUIに収まらない専用画面のAPI。function_type（sales_image_* 等）は
このページ群の内部識別子であり、職種エージェント機構とは独立している。

プロンプト構築は services/image_prompts.py、PIL 合成系は
services/image_compose.py、モデル分岐・外部AI呼び出しは
services/image_processing.py に分離し、ここは HTTP I/O とバリデーションのみ。
処理本体はブロッキングI/O（外部AI・PIL）のため run_in_threadpool で実行する。
"""
from __future__ import annotations

import traceback
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from ..auth import current_user
from ..core.logging import slog
from ..infra.gemini_service import GeminiGenerationError, GeminiNotConfiguredError
from ..services.image_edit_service import (
    ImageEditError,
    ImageEditNotConfiguredError,
    build_color_change_prompt,
    edit_image,
)
from ..services.image_compose import (
    get_image_size,
    resize_to_original,
    select_gpt_image_size,
)
from ..services.image_processing import (
    SWAP_FUNCTIONS,
    process_with_gemini,
    process_with_gpt_image,
)
from ..services.image_prompts import (
    build_image_fix_prompt,
    build_image_swap_prompt,
    build_material_change_prompt,
)
from ..stores import put_artifact

router = APIRouter()

_MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20MB

_VALID_MODELS = {"nb2", "nb-pro", "gpt-image-2"}
_GEMINI_MODEL_MAP = {"nb2": "gemini-3.1-flash-image", "nb-pro": "gemini-3-pro-image-preview"}


def _build_prompt_and_title(
    function_type: str,
    instruction: str,
    target_product: str,
    source_product: str,
    bbox: str,
    has_target_image: bool,
) -> tuple[str, str]:
    """function_type に応じたプロンプトとタイトルを返す"""
    if function_type == "sales_image_fix":
        return build_image_fix_prompt(instruction), "写真加工済み画像"
    if function_type == "sales_image_swap":
        prompt = build_image_swap_prompt(target_product, instruction, source_product, bbox,
                                         has_target_image=has_target_image)
        return prompt, "製品変更済み画像"
    if function_type == "sales_material_change":
        prompt = build_material_change_prompt(target_description=target_product, instruction=instruction,
                                              source_product=source_product, bbox=bbox,
                                              has_target_image=has_target_image)
        return prompt, "素材変更済み画像"
    raise HTTPException(status_code=400, detail=f"未対応の function_type: {function_type}")


@router.post("/api/image/process")
async def process_image(
    function_type: str = Form(...),
    image: UploadFile = File(...),
    instruction: str = Form(""),
    target_product: str = Form(""),
    target_image: Optional[UploadFile] = File(None),
    source_product: str = Form(""),
    bbox: str = Form(""),
    model: str = Form("nb2"),
    user: dict = Depends(current_user),
):
    try:
        image_bytes = await image.read()
        if len(image_bytes) > _MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="画像ファイルが大きすぎます（上限20MB）")
        mime_type = image.content_type or "image/png"
        if mime_type not in ("image/png", "image/jpeg", "image/webp", "image/gif"):
            mime_type = "image/png"
        orig_width, orig_height = await run_in_threadpool(get_image_size, image_bytes)

        if model not in _VALID_MODELS:
            raise HTTPException(status_code=400, detail=f"未対応のモデル: {model}")

        target_image_bytes: Optional[bytes] = None
        target_mime = "image/png"
        if function_type in SWAP_FUNCTIONS and target_image and target_image.filename:
            target_image_bytes = await target_image.read()
            target_mime = target_image.content_type or "image/png"

        prompt, title = _build_prompt_and_title(
            function_type, instruction, target_product, source_product, bbox,
            has_target_image=target_image_bytes is not None,
        )

        raw_image_id: Optional[str] = None
        step1_image_id: Optional[str] = None
        if model == "gpt-image-2":
            result_bytes, step1_image_id = await run_in_threadpool(
                process_with_gpt_image,
                function_type=function_type, image_bytes=image_bytes, mime_type=mime_type,
                prompt=prompt, title=title, instruction=instruction,
                target_product=target_product, source_product=source_product, bbox=bbox,
                target_image_bytes=target_image_bytes, target_mime=target_mime,
                orig_width=orig_width, orig_height=orig_height,
                gpt_size=select_gpt_image_size(orig_width, orig_height),
            )
        else:
            result_bytes, raw_image_id = await run_in_threadpool(
                process_with_gemini,
                function_type=function_type, image_bytes=image_bytes, mime_type=mime_type,
                prompt=prompt, title=title, bbox=bbox,
                target_image_bytes=target_image_bytes, target_mime=target_mime,
                orig_width=orig_width, orig_height=orig_height,
                gemini_model=_GEMINI_MODEL_MAP.get(model),
            )

        result_bytes = await run_in_threadpool(
            resize_to_original, result_bytes, orig_width, orig_height
        )
        image_id = await run_in_threadpool(
            put_artifact, "image", result_bytes, title=title, mime_type="image/png"
        )
        resp: dict = {"image_id": image_id, "title": title, "model": model}
        if raw_image_id:
            resp["raw_image_id"] = raw_image_id
        if step1_image_id:
            resp["step1_image_id"] = step1_image_id
        return resp
    except HTTPException:
        raise
    except (ImageEditNotConfiguredError, GeminiNotConfiguredError) as e:
        # 画像編集・生成バックエンドの未設定は 503（color-change と同じマッピング）
        raise HTTPException(status_code=503, detail=str(e))
    except (ImageEditError, GeminiGenerationError) as e:
        slog("image:process:edit_error", repr(e))
        raise HTTPException(status_code=500, detail="画像処理中にエラーが発生しました。")
    except Exception as e:
        slog("image:process:error", repr(e), traceback.format_exc())
        raise HTTPException(status_code=500, detail="画像処理中にエラーが発生しました。")


@router.post("/api/image/color-change")
async def color_change_image(
    image: UploadFile = File(...),
    wall_color: str = Form(""),
    floor_color: str = Form(""),
    ceiling_color: str = Form(""),
    furniture_color: str = Form(""),
    extra_instruction: str = Form(""),
    output_size: str = Form("1024x1024"),
    bbox: str = Form(""),
    user: dict = Depends(current_user),
):
    try:
        image_bytes = await image.read()
        if len(image_bytes) > _MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="画像ファイルが大きすぎます（上限20MB）")
        mime_type = image.content_type or "image/png"
        if mime_type not in ("image/png", "image/jpeg", "image/webp"):
            mime_type = "image/png"
        if output_size not in {"1024x1024", "1536x1024", "1024x1536"}:
            output_size = "1024x1024"
        prompt = build_color_change_prompt(
            wall_color=wall_color or None, floor_color=floor_color or None,
            ceiling_color=ceiling_color or None, furniture_color=furniture_color or None,
            extra_instruction=extra_instruction or None, bbox=bbox or None)
        result_bytes = await run_in_threadpool(
            edit_image, image_bytes, prompt, mime_type=mime_type, size=output_size
        )
        image_id = await run_in_threadpool(
            put_artifact, "image", result_bytes, title="色変更済みCGパース", mime_type="image/png"
        )
        return {"image_id": image_id, "title": "色変更済みCGパース"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except ImageEditNotConfiguredError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except ImageEditError as e:
        slog("image:color_change:edit_error", repr(e))
        raise HTTPException(status_code=500, detail="色変更処理中にエラーが発生しました。")
    except Exception as e:
        slog("image:color_change:error", repr(e), traceback.format_exc())
        raise HTTPException(status_code=500, detail="色変更処理中にエラーが発生しました。")
