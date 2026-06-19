"""アップロードファイルのテキスト・コンテンツ抽出

チャット添付ファイル（.pdf/.docx/.xlsx/.pptx/.csv/.msg/テキスト/画像）から
LLM コンテキスト用の文字列を生成する。形式ごとの専用抽出を主とし、
未対応形式・専用抽出の失敗時は MarkItDown にフォールバックする。
"""
from __future__ import annotations

import io
from pathlib import Path

from docx import Document
from pptx import Presentation as PptxPresentation
from pypdf import PdfReader

from .core.logging import slog

_IMAGE_MIME_TYPES = {"image/png", "image/jpeg", "image/jpg", "image/webp", "image/gif"}
_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tiff", ".tif"}


def _markitdown_extract(filename: str, content: bytes) -> str:
    """MarkItDown で任意形式を Markdown テキスト化する（未対応形式のフォールバック）。

    markitdown 未インストール・変換失敗時は空文字を返す（呼び出し側で握りつぶす）。
    """
    try:
        from markitdown import MarkItDown
    except Exception:
        return ""
    import os
    import tempfile

    suffix = Path(filename).suffix or ".bin"
    tmp_path = ""
    try:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tf:
            tf.write(content)
            tmp_path = tf.name
        result = MarkItDown().convert(tmp_path)
        return (getattr(result, "text_content", "") or "").strip()
    except Exception as e:
        slog("file_extract:markitdown:failed", {"filename": filename}, repr(e))
        return ""
    finally:
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def extract_text_from_file(filename: str, content: bytes) -> str:
    """ファイルの拡張子に応じてテキストを抽出

    対応形式: .pdf, .docx, .xlsx, .pptx, .csv, .msg, .txt その他テキスト。
    未対応形式・専用抽出の失敗時は MarkItDown にフォールバックする。
    """
    ext = Path(filename).suffix.lower()

    if ext == ".doc":
        raise ValueError(".doc形式は非対応です。.docx形式に変換してください")

    try:
        if ext == ".pdf":
            reader = PdfReader(io.BytesIO(content))
            return "\n".join(page.extract_text() or "" for page in reader.pages)

        elif ext == ".docx":
            doc = Document(io.BytesIO(content))
            return "\n".join(para.text for para in doc.paragraphs)

        elif ext == ".xlsx":
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
            parts: list[str] = []
            for sheet_name in wb.sheetnames:
                ws = wb[sheet_name]
                parts.append(f"【シート: {sheet_name}】")
                for row in ws.iter_rows(values_only=True):
                    cells = [str(c) if c is not None else "" for c in row]
                    if any(cells):
                        parts.append("\t".join(cells))
            return "\n".join(parts)

        elif ext == ".pptx":
            prs = PptxPresentation(io.BytesIO(content))
            parts = []
            for i, slide in enumerate(prs.slides, 1):
                parts.append(f"【スライド {i}】")
                for shape in slide.shapes:
                    if shape.has_text_frame:
                        parts.append(shape.text_frame.text)
            return "\n".join(parts)

        elif ext == ".csv":
            import csv as csv_mod
            text = content.decode("utf-8", errors="ignore")
            reader = csv_mod.reader(io.StringIO(text))
            return "\n".join("\t".join(row) for row in reader)

        elif ext == ".msg":
            import extract_msg
            msg = extract_msg.Message(io.BytesIO(content))
            parts = []
            if msg.subject:
                parts.append(f"件名: {msg.subject}")
            if msg.sender:
                parts.append(f"差出人: {msg.sender}")
            if msg.to:
                parts.append(f"宛先: {msg.to}")
            if msg.date:
                parts.append(f"日時: {msg.date}")
            if msg.body:
                parts.append(f"\n{msg.body.strip()}")
            return "\n".join(parts)

        else:
            # 未対応拡張子 → MarkItDown → だめならテキストデコード
            md = _markitdown_extract(filename, content)
            if md:
                return md
            try:
                return content.decode("utf-8")
            except UnicodeDecodeError:
                return content.decode("cp932", errors="ignore")

    except Exception as e:
        # 専用抽出が失敗 → MarkItDown フォールバック（穴埋め役）
        md = _markitdown_extract(filename, content)
        if md:
            slog("file_extract:markitdown:fallback", {"filename": filename}, repr(e))
            return md
        raise


def is_image_file(filename: str, mime_type: str) -> bool:
    ext = Path(filename).suffix.lower()
    return mime_type in _IMAGE_MIME_TYPES or ext in _IMAGE_EXTENSIONS


def extract_full_content(filename: str, content: bytes, mime_type: str) -> str:
    """テキスト抽出 + 埋め込み画像の vision 分析を組み合わせてコンテキストを生成する。"""
    from .services.vision_service import (
        analyze_image,
        analyze_embedded_images,
        extract_images_from_docx,
        extract_images_from_pptx,
    )

    ext = Path(filename).suffix.lower()

    if is_image_file(filename, mime_type):
        slog("file_extract:vision:start", {"filename": filename})
        result = analyze_image(content, mime_type or "image/png", label=filename)
        return f"【画像ファイルの内容（AI分析）】\n{result}"

    try:
        text = extract_text_from_file(filename, content)
    except Exception as e:
        text = f"（テキスト抽出失敗: {e}）"

    embedded_analysis = ""
    if ext == ".docx":
        images = extract_images_from_docx(content)
        if images:
            embedded_analysis = "\n\n【ファイル内の画像内容（AI分析）】\n" + analyze_embedded_images(images)
    elif ext == ".pptx":
        images = extract_images_from_pptx(content)
        if images:
            embedded_analysis = "\n\n【スライド内の画像内容（AI分析）】\n" + analyze_embedded_images(images)

    combined = (text + embedded_analysis).strip()
    if not combined:
        raise ValueError("ファイルからコンテンツを抽出できませんでした")
    return combined
