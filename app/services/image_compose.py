"""画像合成・変換ユーティリティ（PIL ベース）

routers/image.py から抽出した画像処理のドメインロジック。
サイズ判定・リサイズ・bbox マスク生成・bbox 領域の合成を担当する。
"""
from __future__ import annotations

import io
import json
from typing import Optional


def get_image_size(image_bytes: bytes) -> tuple[int, int]:
    """画像の (width, height) を返す"""
    from PIL import Image as _PIL

    return _PIL.open(io.BytesIO(image_bytes)).size


def select_gpt_image_size(width: int, height: int) -> str:
    """元画像のアスペクト比から gpt-image の出力サイズを選ぶ"""
    ratio = width / height
    if ratio > 1.2:
        return "1536x1024"
    if ratio < 0.8:
        return "1024x1536"
    return "1024x1024"


def resize_to_original(result_bytes: bytes, orig_width: int, orig_height: int) -> bytes:
    """生成結果を元画像サイズへリサイズして PNG で返す"""
    from PIL import Image as _PIL

    img = _PIL.open(io.BytesIO(result_bytes))
    if img.size != (orig_width, orig_height):
        img = img.resize((orig_width, orig_height), _PIL.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def create_bbox_mask(width: int, height: int, bbox_json: str) -> Optional[bytes]:
    """bbox（相対座標 JSON）から編集領域マスク（RGBA PNG）を生成する

    透明部分（alpha=0）= 編集エリア、不透明 = 保持エリア。
    bbox が不正（JSON でない・キー欠落・非数値）な場合は None を返す。
    """
    try:
        b = json.loads(bbox_json)
        bx, by = float(b["x"]), float(b["y"])
        bw, bh = float(b["w"]), float(b["h"])
    except (ValueError, TypeError, KeyError):
        return None
    from PIL import Image as _PIL

    mask = _PIL.new("RGBA", (width, height), (255, 255, 255, 255))
    x0 = max(0, int(bx * width))
    y0 = max(0, int(by * height))
    x1 = min(width, int((bx + bw) * width))
    y1 = min(height, int((by + bh) * height))
    if x1 > x0 and y1 > y0:
        mask.paste(_PIL.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0)), (x0, y0))
    buf = io.BytesIO()
    mask.save(buf, format="PNG")
    return buf.getvalue()


def composite_bbox_region(
    original_bytes: bytes,
    generated_bytes: bytes,
    bbox_json: str,
    feather_px: int = 12,
) -> bytes:
    """生成画像の bbox 領域だけを元画像に合成する（境界はぼかして馴染ませる）

    bbox が不正（JSON でない・キー欠落・非数値）な場合は生成画像をそのまま返す。
    """
    from PIL import Image as _PIL, ImageDraw as _Draw, ImageFilter as _IFilter

    try:
        b = json.loads(bbox_json)
        bx, by = float(b["x"]), float(b["y"])
        bw, bh = float(b["w"]), float(b["h"])
    except (ValueError, TypeError, KeyError):
        return generated_bytes

    original = _PIL.open(io.BytesIO(original_bytes)).convert("RGBA")
    generated = _PIL.open(io.BytesIO(generated_bytes)).convert("RGBA")
    if generated.size != original.size:
        generated = generated.resize(original.size, _PIL.LANCZOS)
    w, h = original.size
    x0 = max(0, int(bx * w))
    y0 = max(0, int(by * h))
    x1 = min(w, int((bx + bw) * w))
    y1 = min(h, int((by + bh) * h))
    mask = _PIL.new("L", (w, h), 0)
    _Draw.Draw(mask).rectangle([(x0, y0), (x1, y1)], fill=255)
    if feather_px > 0:
        mask = mask.filter(_IFilter.GaussianBlur(radius=feather_px))
    composite = _PIL.composite(generated, original, mask)
    buf = io.BytesIO()
    composite.convert("RGB").save(buf, format="PNG")
    return buf.getvalue()
