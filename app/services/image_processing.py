"""画像編集のオーケストレーション（モデル分岐・外部AI呼び出し）

routers/image.py から抽出した処理本体。gpt-image-2 / Gemini の分岐と
vision による説明文生成・2段階編集・bbox 合成を担当する。
外部クライアント（infra）への依存はこの層に閉じ、ルーターは HTTP I/O と
バリデーションのみを担う。

すべて同期関数（ブロッキングI/O）なので、async ルートからは
run_in_threadpool 経由で呼ぶこと。
"""
from __future__ import annotations

import base64
import traceback
from typing import Optional

from ..core.settings import get_settings
from ..core.logging import slog
from ..infra.gemini_service import generate_image
from ..infra.openai_client import get_azure_responses_client
from ..services.image_edit_service import edit_image
from ..services.image_compose import (
    composite_bbox_region,
    create_bbox_mask,
    resize_to_original,
)
from ..services.image_prompts import (
    build_image_swap_prompt,
    build_material_change_prompt,
    build_removal_prompt,
)
from ..stores import put_artifact

SWAP_FUNCTIONS = ("sales_image_swap", "sales_material_change")


def describe_target_product(image_bytes: bytes, mime_type: str = "image/png") -> str:
    """ターゲット画像の製品説明を gpt-4 vision で生成する（失敗時は空文字）"""
    settings = get_settings()
    client = get_azure_responses_client()
    b64 = base64.b64encode(image_bytes).decode()
    prompt = ("Analyze this office furniture product image and write a precise, comprehensive description "
              "for AI image generation. Include: product type, shape, exact colors, materials, textures, "
              "structural details, design aesthetic, distinctive features, proportions. "
              "Write as ONE detailed paragraph in English starting with the product type.")
    try:
        # この環境は Responses API 専用（chat.completions は 404）。
        resp = client.responses.create(
            model=settings.azure_openai_deployment_name,
            input=[{"role": "user", "content": [
                {"type": "input_text", "text": prompt},
                {"type": "input_image", "image_url": f"data:{mime_type};base64,{b64}", "detail": "high"},
            ]}], max_output_tokens=2000)
        return (resp.output_text or "").strip()
    except Exception as e:
        slog("image:describe_target:error", repr(e), traceback.format_exc())
        return ""


def process_with_gpt_image(
    *,
    function_type: str,
    image_bytes: bytes,
    mime_type: str,
    prompt: str,
    title: str,
    instruction: str,
    target_product: str,
    source_product: str,
    bbox: str,
    target_image_bytes: Optional[bytes],
    target_mime: str,
    orig_width: int,
    orig_height: int,
    gpt_size: str,
) -> tuple[bytes, Optional[str]]:
    """gpt-image-2 で画像編集する（戻り値: (結果bytes, STEP1画像ID)）

    ターゲット画像がある場合は vision で説明文化してプロンプトに織り込む。
    bbox 指定がある場合は「除去 → 配置」の2段階編集を行う。
    """
    if target_image_bytes is not None and function_type in SWAP_FUNCTIONS:
        desc = describe_target_product(target_image_bytes, target_mime)
        if desc:
            if function_type == "sales_image_swap":
                prompt = build_image_swap_prompt(target_product, instruction, source_product, bbox,
                                                 has_target_image=False, target_description=desc)
            else:
                prompt = build_material_change_prompt(target_description=desc, instruction=instruction,
                                                      source_product=source_product, bbox=bbox)

    mask_bytes: Optional[bytes] = None
    if bbox.strip() and function_type in SWAP_FUNCTIONS:
        mask_bytes = create_bbox_mask(orig_width, orig_height, bbox)

    step1_image_id: Optional[str] = None
    if function_type in SWAP_FUNCTIONS and mask_bytes is not None:
        removal_prompt = build_removal_prompt(source_product, bbox)
        step1_bytes = edit_image(image_bytes, removal_prompt, mime_type=mime_type,
                                 size=gpt_size, mask_bytes=mask_bytes)
        step1_bytes = resize_to_original(step1_bytes, orig_width, orig_height)
        step1_image_id = put_artifact(
            "image", step1_bytes, title=f"{title}（STEP1）", mime_type="image/png")
        result_bytes = edit_image(step1_bytes, prompt, mime_type="image/png",
                                  size=gpt_size, mask_bytes=mask_bytes)
    else:
        result_bytes = edit_image(image_bytes, prompt, mime_type=mime_type,
                                  size=gpt_size, mask_bytes=mask_bytes)
    return result_bytes, step1_image_id


def process_with_gemini(
    *,
    function_type: str,
    image_bytes: bytes,
    mime_type: str,
    prompt: str,
    title: str,
    bbox: str,
    target_image_bytes: Optional[bytes],
    target_mime: str,
    orig_width: int,
    orig_height: int,
    gemini_model: Optional[str],
) -> tuple[bytes, Optional[str]]:
    """Gemini で画像生成する（戻り値: (結果bytes, 合成なし画像ID)）

    bbox 指定がある場合は生成結果の bbox 領域だけを元画像へ合成する。
    """
    is_swap = function_type in SWAP_FUNCTIONS
    result_bytes = generate_image(
        prompt, reference_image=image_bytes, reference_mime_type=mime_type,
        target_image=target_image_bytes if is_swap else None,
        target_mime_type=target_mime if is_swap else "image/png",
        model=gemini_model)

    raw_image_id: Optional[str] = None
    if bbox.strip() and is_swap:
        raw_bytes = resize_to_original(result_bytes, orig_width, orig_height)
        raw_image_id = put_artifact(
            "image", raw_bytes, title=f"{title}（合成なし）", mime_type="image/png")
        result_bytes = composite_bbox_region(image_bytes, result_bytes, bbox)
    return result_bytes, raw_image_id
