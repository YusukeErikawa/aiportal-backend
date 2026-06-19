"""Gemini 2.5 Flash Image (NanoBanana) サービス

Google Gemini API を使って画像生成を行う。
打ち合わせ図解・画像編集系の機能で使用する。

SDK (`google-genai`) は遅延インポートする。SDK が未インストールの環境でも
モジュールのロード自体は成功させ、関数呼び出し時にのみエラーを出す。
"""

from __future__ import annotations

import base64
import traceback
from typing import Any, Optional

from ..core.settings import get_settings
from ..core.logging import slog

# 画像生成に使うモデル
_IMAGE_MODEL = "gemini-3-pro-image-preview"

_client: Any | None = None


class GeminiNotConfiguredError(RuntimeError):
    """GEMINI_API_KEY が未設定の場合、または SDK が未インストールの場合に発生"""


class GeminiGenerationError(RuntimeError):
    """画像生成が失敗した場合に発生"""


def _import_genai():
    """google-genai SDK を遅延インポートする"""
    try:
        from google import genai  # type: ignore
        from google.genai import types  # type: ignore
        return genai, types
    except ImportError as e:
        raise GeminiNotConfiguredError(
            "google-genai SDK がインストールされていません。"
            "`pip install google-genai` を実行してください。"
        ) from e


def _get_client():
    """Gemini クライアントを遅延生成する"""
    global _client
    if _client is None:
        settings = get_settings()
        if not settings.gemini_api_key:
            raise GeminiNotConfiguredError(
                "GEMINI_API_KEY が設定されていません。.env に追加してください。"
            )
        genai, _ = _import_genai()
        _client = genai.Client(api_key=settings.gemini_api_key)
        slog("gemini:client:init")
    return _client


def generate_image(
    prompt: str,
    reference_image: Optional[bytes] = None,
    reference_mime_type: str = "image/png",
    target_image: Optional[bytes] = None,
    target_mime_type: str = "image/png",
    model: Optional[str] = None,
) -> bytes:
    """テキストプロンプト（と任意の参照画像）から画像を生成し、PNG バイト列を返す。

    Parameters
    ----------
    prompt : str
        画像生成に使う英語プロンプト。
    reference_image : bytes | None
        参照画像（編集・変換系タスクで使用）。PNG/JPEG/WebP バイト列。
    reference_mime_type : str
        参照画像の MIME タイプ。デフォルト "image/png"。

    Returns
    -------
    bytes
        生成された画像の PNG バイト列。

    Raises
    ------
    GeminiNotConfiguredError
        SDK 未インストール、または API キーが未設定の場合。
    GeminiGenerationError
        生成に失敗した、または応答に画像が含まれない場合。
    """
    client = _get_client()
    _, types = _import_genai()

    slog(
        "gemini:generate:start",
        {
            "model": _IMAGE_MODEL,
            "prompt_length": len(prompt),
            "has_reference": reference_image is not None,
            "has_target": target_image is not None,
        },
    )

    try:
        if reference_image is not None:
            contents = [
                prompt,
                types.Part.from_bytes(data=reference_image, mime_type=reference_mime_type),
            ]
            if target_image is not None:
                contents.append(
                    types.Part.from_bytes(data=target_image, mime_type=target_mime_type)
                )
        else:
            contents = prompt

        response = client.models.generate_content(
            model=model or _IMAGE_MODEL,
            contents=contents,
        )
    except Exception as e:
        slog("gemini:generate:error", repr(e), traceback.format_exc())
        raise GeminiGenerationError(f"Gemini API 呼び出しエラー: {e}") from e

    # 応答から画像データを抽出
    image_bytes = _extract_image_bytes(response)
    if image_bytes is None:
        slog("gemini:generate:no-image", _summarize_response(response))
        raise GeminiGenerationError("Gemini 応答に画像データが含まれていません")

    slog("gemini:generate:ok", {"size_bytes": len(image_bytes)})
    return image_bytes


def _extract_image_bytes(response) -> bytes | None:
    """Gemini 応答オブジェクトから最初の画像バイト列を抽出する"""
    candidates = getattr(response, "candidates", None) or []
    for candidate in candidates:
        content = getattr(candidate, "content", None)
        if content is None:
            continue
        parts = getattr(content, "parts", None) or []
        for part in parts:
            inline = getattr(part, "inline_data", None)
            if inline is None:
                continue
            data = getattr(inline, "data", None)
            if data is None:
                continue
            if isinstance(data, bytes):
                return data
            if isinstance(data, str):
                try:
                    return base64.b64decode(data)
                except Exception:
                    continue
    return None


def _summarize_response(response) -> str:
    """応答の概要を文字列化する（ログ用）"""
    try:
        candidates = getattr(response, "candidates", []) or []
        summary_parts = []
        for i, c in enumerate(candidates):
            content = getattr(c, "content", None)
            parts = getattr(content, "parts", []) if content else []
            text_parts = [
                getattr(p, "text", None) for p in parts if getattr(p, "text", None)
            ]
            if text_parts:
                summary_parts.append(f"candidate[{i}]: {' | '.join(text_parts)[:200]}")
        return " ; ".join(summary_parts) or "no text parts"
    except Exception:
        return "(failed to summarize response)"
