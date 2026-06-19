"""Azure gpt-image-2 を使った画像編集サービス（CGパース色変更など）"""

from __future__ import annotations

import base64
import io
import traceback
from typing import Optional

from ..core.settings import get_settings
from ..core.logging import slog


class ImageEditNotConfiguredError(RuntimeError):
    """デプロイ名が未設定の場合に発生"""


class ImageEditError(RuntimeError):
    """画像編集が失敗した場合に発生"""


def edit_image(
    image_bytes: bytes,
    prompt: str,
    mime_type: str = "image/png",
    size: str = "1024x1024",
    mask_bytes: Optional[bytes] = None,
) -> bytes:
    """Azure gpt-image-2 で画像を編集し、PNG バイト列を返す。

    Parameters
    ----------
    image_bytes : bytes
        編集元の画像（PNG/JPEG）。
    prompt : str
        編集内容を指示する英語プロンプト。
    mime_type : str
        元画像の MIME タイプ。
    size : str
        出力サイズ。"1024x1024" / "1536x1024" / "1024x1536"。
    mask_bytes : bytes | None
        RGBA PNG マスク。透明部分（alpha=0）= 編集エリア、不透明 = 保持エリア。
    """
    settings = get_settings()
    deployment = settings.azure_image_deployment_name
    if not deployment:
        raise ImageEditNotConfiguredError(
            "AZURE_IMAGE_DEPLOYMENT_NAME が設定されていません。.env に追加してください。"
        )

    slog(
        "image-edit:edit:start",
        {
            "deployment": deployment,
            "prompt_length": len(prompt),
            "size": size,
            "has_mask": mask_bytes is not None,
        },
    )

    try:
        from ..infra.openai_client import get_azure_openai_client

        # gpt-image-2 は 2025-04-01-preview 以降が必要
        client = get_azure_openai_client(api_version="2025-04-01-preview")

        # マスクを使う場合は画像を PNG に変換する（API 要件）
        if mask_bytes is not None:
            from PIL import Image as _PIL
            img = _PIL.open(io.BytesIO(image_bytes)).convert("RGBA")
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            image_bytes = buf.getvalue()
            mime_type = "image/png"

        kwargs: dict = dict(
            model=deployment,
            image=("input.png", io.BytesIO(image_bytes), "image/png"),
            prompt=prompt,
            n=1,
            size=size,
        )
        if mask_bytes is not None:
            kwargs["mask"] = ("mask.png", io.BytesIO(mask_bytes), "image/png")

        response = client.images.edit(**kwargs)

    except Exception as e:
        slog("image-edit:edit:error", repr(e), traceback.format_exc())
        raise ImageEditError(f"画像編集 API エラー: {e}") from e

    result = response.data[0]

    # b64_json または url のどちらかで返る
    b64 = getattr(result, "b64_json", None)
    if b64:
        image_data = base64.b64decode(b64)
    else:
        url = getattr(result, "url", None)
        if not url:
            raise ImageEditError("API 応答に画像データが含まれていません")
        import urllib.request
        with urllib.request.urlopen(url) as resp:
            image_data = resp.read()

    slog("image-edit:edit:ok", {"output_bytes": len(image_data)})
    return image_data


def build_color_change_prompt(
    wall_color: Optional[str],
    floor_color: Optional[str],
    ceiling_color: Optional[str],
    furniture_color: Optional[str],
    extra_instruction: Optional[str],
    bbox: Optional[str] = None,
) -> str:
    """CGパース色変更用のプロンプトを構築する。"""
    import json as _json

    changes: list[str] = []
    if wall_color:
        changes.append(f"Change the wall color to {wall_color}")
    if floor_color:
        changes.append(f"Change the floor color to {floor_color}")
    if ceiling_color:
        changes.append(f"Change the ceiling color to {ceiling_color}")
    if furniture_color:
        changes.append(f"Change the furniture and fixtures color to {furniture_color}")

    if not changes and not extra_instruction:
        raise ValueError("色変更の指定が何もありません")

    # bbox から対象エリアの説明を生成
    area_clause = ""
    if bbox:
        try:
            b = _json.loads(bbox)
            cx = b["x"] + b["w"] / 2
            cy = b["y"] + b["h"] / 2
            h_pos = "left" if cx < 0.33 else ("center" if cx < 0.67 else "right")
            v_pos = "top" if cy < 0.33 else ("middle" if cy < 0.67 else "bottom")
            area_clause = f"Apply these changes ONLY to the {v_pos}-{h_pos} area of the image. Leave all other areas completely unchanged. "
        except Exception:
            pass

    base = (
        "This is an architectural CG perspective rendering of an office space. "
        "Please apply the following color changes while keeping the overall composition, "
        "furniture layout, lighting direction, and spatial structure exactly the same. "
        "Only change the specified colors; do not alter the room shape, furniture shapes, or overall scene. "
    )

    if area_clause:
        base += area_clause

    if changes:
        base += ". ".join(changes) + ". "
    if extra_instruction:
        base += f"Additional instruction: {extra_instruction}. "

    base += (
        "The result should look like a professional architectural CG rendering "
        "with natural lighting and realistic materials."
    )
    return base
