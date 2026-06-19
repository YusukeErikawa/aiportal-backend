"""gpt-4 vision を使った画像内容分析サービス

アップロードされた画像ファイル、または DOCX/PPTX 内の埋め込み画像を分析し、
テキスト説明（OCR + 内容説明）を返す。
"""

from __future__ import annotations

import base64
import io
from typing import Optional

from ..core.logging import slog
from ..core.settings import get_settings
from ..infra.openai_client import get_azure_responses_client

_MAX_IMAGE_BYTES = 4 * 1024 * 1024   # 4MB 以上はリサイズ
_MAX_LONG_SIDE = 2048                 # リサイズ後の最長辺

_VISION_PROMPT = (
    "この画像の内容を詳しく日本語で説明してください。\n"
    "・画像内に文字・テキストがある場合はすべて正確に読み取ってください。\n"
    "・図表・グラフ・写真・イラスト・手書きがある場合は内容を説明してください。\n"
    "・説明は箇条書きでなく自然な文章で記述してください。"
)


def _resize_if_needed(image_bytes: bytes, mime_type: str) -> tuple[bytes, str]:
    """画像が大きすぎる場合にリサイズして PNG バイト列を返す。"""
    if len(image_bytes) <= _MAX_IMAGE_BYTES:
        return image_bytes, mime_type
    try:
        from PIL import Image as PILImage
        img = PILImage.open(io.BytesIO(image_bytes))
        w, h = img.size
        if max(w, h) > _MAX_LONG_SIDE:
            ratio = _MAX_LONG_SIDE / max(w, h)
            img = img.resize((int(w * ratio), int(h * ratio)), PILImage.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        resized = buf.getvalue()
        slog("vision:resize:ok", {"before_bytes": len(image_bytes), "after_bytes": len(resized)})
        return resized, "image/png"
    except Exception as e:
        slog("vision:resize:fallback", repr(e))
        return image_bytes, mime_type


def analyze_image(
    image_bytes: bytes,
    mime_type: str = "image/png",
    prompt: Optional[str] = None,
    label: str = "",
) -> str:
    """gpt-4 vision で画像を分析し、テキスト説明を返す。

    Parameters
    ----------
    image_bytes : bytes
        分析対象の画像バイト列。
    mime_type : str
        画像の MIME タイプ。
    prompt : str | None
        カスタムプロンプト。None の場合は標準プロンプトを使用。
    label : str
        ログ用ラベル（ファイル名、ページ番号など）。

    Returns
    -------
    str
        画像内容のテキスト説明。
    """
    settings = get_settings()
    client = get_azure_responses_client()

    image_bytes, mime_type = _resize_if_needed(image_bytes, mime_type)
    b64 = base64.b64encode(image_bytes).decode()

    try:
        # この環境は Responses API 専用（chat.completions は 404）。
        # 画像入力は input_image（Responses 形式）で渡す。
        response = client.responses.create(
            model=settings.azure_openai_deployment_name,
            input=[{
                "role": "user",
                "content": [
                    {"type": "input_text", "text": prompt or _VISION_PROMPT},
                    {"type": "input_image",
                     "image_url": f"data:{mime_type};base64,{b64}",
                     "detail": "high"},
                ],
            }],
            max_output_tokens=4000,
        )
        result = response.output_text or ""
        slog("vision:analyze:ok", {"label": label, "output_chars": len(result)})
        return result
    except Exception as e:
        slog("vision:analyze:error", {"label": label}, repr(e))
        return f"（画像の分析に失敗しました: {e}）"


def extract_images_from_docx(content: bytes) -> list[tuple[bytes, str]]:
    """DOCX ファイルから埋め込み画像を抽出する。

    Returns
    -------
    list of (image_bytes, mime_type)
    """
    from docx import Document

    doc = Document(io.BytesIO(content))
    images: list[tuple[bytes, str]] = []

    for rel in doc.part.rels.values():
        if "image" not in rel.reltype:
            continue
        try:
            image_bytes = rel.target_part.blob
            ct = rel.target_part.content_type or "image/png"
            # SVG など vision 非対応形式はスキップ
            if not any(t in ct for t in ("jpeg", "jpg", "png", "webp", "gif")):
                continue
            images.append((image_bytes, ct))
        except Exception as e:
            slog("vision:extract:docx:skip", repr(e))

    slog("vision:extract:docx:ok", {"images": len(images)})
    return images


def extract_images_from_pptx(content: bytes) -> list[tuple[bytes, str]]:
    """PPTX ファイルから埋め込み画像を抽出する。"""
    from pptx import Presentation as PptxPresentation

    prs = PptxPresentation(io.BytesIO(content))
    images: list[tuple[bytes, str]] = []

    for slide in prs.slides:
        for shape in slide.shapes:
            # PICTURE タイプ（shape_type == 13）
            if not hasattr(shape, "image"):
                continue
            try:
                img = shape.image
                ct = getattr(img, "content_type", None) or "image/png"
                if not any(t in ct for t in ("jpeg", "jpg", "png", "webp")):
                    continue
                images.append((img.blob, ct))
            except Exception as e:
                slog("vision:extract:pptx:skip", repr(e))

    slog("vision:extract:pptx:ok", {"images": len(images)})
    return images


def analyze_embedded_images(
    images: list[tuple[bytes, str]],
    max_images: int = 5,
) -> str:
    """埋め込み画像リストをまとめて分析し、テキストで返す。

    Parameters
    ----------
    images : list of (image_bytes, mime_type)
    max_images : int
        分析する最大画像数（API コスト制限）。

    Returns
    -------
    str
        各画像の分析結果を結合したテキスト。
    """
    if not images:
        return ""

    targets = images[:max_images]
    parts: list[str] = []

    for i, (img_bytes, mime_type) in enumerate(targets, start=1):
        result = analyze_image(img_bytes, mime_type, label=f"embedded-{i}")
        parts.append(f"【画像 {i}】\n{result}")

    skipped = len(images) - len(targets)
    suffix = f"\n（他 {skipped} 枚の画像は省略しました）" if skipped > 0 else ""
    return "\n\n".join(parts) + suffix
