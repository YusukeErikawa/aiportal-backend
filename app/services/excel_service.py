"""Excel ファイル生成サービス

LLM 応答テキストから表データ（CSV コードブロック / Markdown テーブル）を抽出し、
openpyxl で .xlsx ファイルを生成する。
"""

from __future__ import annotations

import csv
import io
import re
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


def extract_tables_from_text(text: str) -> list[dict[str, Any]]:
    """LLM 応答テキストから表データを抽出する。

    優先順位:
      1. ```csv コードブロック
      2. Markdown テーブル（| で区切られた行）

    Returns:
        各テーブルを ``{"title": str, "headers": list[str], "rows": list[list[str]]}``
        で返すリスト。
    """
    tables: list[dict[str, Any]] = []
    sheet_counter = 0

    # --- 1. CSV コードブロックを抽出 ---
    csv_pattern = re.compile(
        r"(?:^|\n)(?:#{1,6}\s+(.+?)\n)?```csv\s*\n(.*?)```",
        re.DOTALL,
    )
    csv_used_spans: list[tuple[int, int]] = []
    for m in csv_pattern.finditer(text):
        csv_used_spans.append((m.start(), m.end()))
        title = (m.group(1) or "").strip()
        csv_body = m.group(2).strip()
        if not csv_body:
            continue
        rows = list(csv.reader(io.StringIO(csv_body)))
        if len(rows) < 2:
            continue
        sheet_counter += 1
        tables.append({
            "title": title or f"Sheet{sheet_counter}",
            "headers": rows[0],
            "rows": rows[1:],
        })

    # --- 2. Markdown テーブルを抽出（CSV で取得済みのスパン内は除外） ---
    md_table_pattern = re.compile(
        r"(?:^|\n)(?:#{1,6}\s+(.+?)\n)?"  # 直前の見出し（任意）
        r"(\|.+\|(?:\n\|.+\|)+)",          # テーブル本体
        re.MULTILINE,
    )
    for m in md_table_pattern.finditer(text):
        # CSV コードブロック内と重複するテーブルはスキップ
        if any(s <= m.start() < e for s, e in csv_used_spans):
            continue
        title = (m.group(1) or "").strip()
        table_text = m.group(2).strip()
        lines = [l.strip() for l in table_text.split("\n") if l.strip()]
        if len(lines) < 2:
            continue

        def _parse_md_row(line: str) -> list[str]:
            cells = line.split("|")
            # 先頭・末尾の空文字を除去
            if cells and cells[0].strip() == "":
                cells = cells[1:]
            if cells and cells[-1].strip() == "":
                cells = cells[:-1]
            return [c.strip() for c in cells]

        headers = _parse_md_row(lines[0])

        # セパレータ行の検出（--- や :---: のような行）
        start_idx = 1
        if start_idx < len(lines) and all(
            re.fullmatch(r":?-{1,}:?", c.strip())
            for c in _parse_md_row(lines[start_idx])
            if c.strip()
        ):
            start_idx = 2

        rows = [_parse_md_row(l) for l in lines[start_idx:]]
        if not rows:
            continue

        sheet_counter += 1
        tables.append({
            "title": title or f"Sheet{sheet_counter}",
            "headers": headers,
            "rows": rows,
        })

    return tables


def _try_convert_number(value: str) -> int | float | str:
    """数値っぽい文字列を数値型に変換する。変換できなければ元の文字列を返す。"""
    v = value.strip()
    if not v:
        return v
    # カンマ区切り数値を除去して試行
    cleaned = v.replace(",", "")
    # パーセント記号は文字列のまま
    if cleaned.endswith("%"):
        return v
    try:
        if "." in cleaned:
            return float(cleaned)
        return int(cleaned)
    except ValueError:
        return v


def create_excel(tables: list[dict[str, Any]], title: str = "レポート") -> bytes:
    """複数テーブルから .xlsx ファイルのバイト列を生成する。

    Args:
        tables: ``extract_tables_from_text`` の戻り値と同じ形式。
        title: デフォルトのファイルタイトル（未使用だが将来のメタデータ向け）。

    Returns:
        .xlsx ファイルのバイト列。
    """
    wb = Workbook()
    # デフォルトで作成されるシートを削除（テーブルが複数の場合にシート名を揃えるため）
    wb.remove(wb.active)  # type: ignore[arg-type]

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    header_alignment = Alignment(horizontal="center", vertical="center")

    max_col_width = 50

    for table in tables:
        raw_title = table["title"][:31]  # Excel のシート名は31文字制限
        # openpyxl が許可しない文字を除去: \ / * ? : [ ]
        sheet_title = re.sub(r'[\\/*?:\[\]]', '', raw_title).strip() or "Sheet"
        ws = wb.create_sheet(title=sheet_title)

        headers: list[str] = table["headers"]
        rows: list[list[str]] = table["rows"]

        # ヘッダー行の書き込み
        for col_idx, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col_idx, value=header)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_alignment

        # データ行の書き込み
        for row_idx, row in enumerate(rows, 2):
            for col_idx, value in enumerate(row, 1):
                converted = _try_convert_number(value)
                ws.cell(row=row_idx, column=col_idx, value=converted)

        # 列幅の自動調整
        for col_idx in range(1, len(headers) + 1):
            max_length = 0
            for row_idx in range(1, len(rows) + 2):
                cell_value = ws.cell(row=row_idx, column=col_idx).value
                if cell_value is not None:
                    # 日本語文字は幅2として計算
                    text = str(cell_value)
                    length = sum(2 if ord(c) > 127 else 1 for c in text)
                    max_length = max(max_length, length)
            # 少し余白を追加
            adjusted_width = min(max_length + 3, max_col_width)
            ws.column_dimensions[get_column_letter(col_idx)].width = adjusted_width

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
