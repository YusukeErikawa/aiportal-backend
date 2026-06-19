"""提案の型 Excel生成サービス（新版）

sheet_output.json の内容から2シート構成の Excel を生成する。

シート構成:
  - 顧客の型（customer_sheet）
  - 物件の型（project_sheet）

列構成:
  大項目 | 項目名 | 抽出内容 | ステータス | 根拠 | 信頼度

カラーコーディング:
  明記   → 白
  推定   → 薄黄（#FFFDE7）
  未記載 → 薄グレー（#F5F5F5）
"""

from __future__ import annotations

import io
from datetime import datetime
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
from openpyxl.utils import get_column_letter

# ステータス → スタイルのマッピング（新フォーマット対応）
_STATUS_FILL_NEW: dict[str, PatternFill] = {
    "明記":        PatternFill("solid", fgColor="FFFFFF"),   # 白
    "ユーザー入力": PatternFill("solid", fgColor="E8F5E9"),   # 薄緑
    "要確認":      PatternFill("solid", fgColor="FFFDE7"),   # 薄黄
    "矛盾あり":    PatternFill("solid", fgColor="FFEBEE"),   # 薄赤
    "未記載":      PatternFill("solid", fgColor="F5F5F5"),   # 薄グレー
}

_CONFIDENCE_LABEL = {"high": "高", "medium": "中", "low": "低", "none": "-"}

# ------------------------------------------------------------------
# スタイル定数
# ------------------------------------------------------------------

_FONT_HEADER = Font(bold=True, color="FFFFFF", size=10)
_FONT_BODY   = Font(color="000000", size=9)

_FILL_HEADER   = PatternFill("solid", fgColor="2E75B6")   # 青：ヘッダー行
_FILL_MEIKI    = PatternFill("solid", fgColor="FFFFFF")   # 白：明記
_FILL_SUITEI   = PatternFill("solid", fgColor="FFFDE7")   # 薄黄：推定
_FILL_MISHUKI  = PatternFill("solid", fgColor="F5F5F5")   # 薄グレー：未記載

_THIN = Side(style="thin", color="CCCCCC")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)

_WRAP = Alignment(wrap_text=True, vertical="top")
_WRAP_CENTER = Alignment(wrap_text=True, vertical="top", horizontal="center")

# 列定義: (ヘッダーラベル, 幅, wrap_text)
_COLUMNS = [
    ("大項目",   20, False),
    ("項目名",   25, False),
    ("抽出内容", 40, True),
    ("ステータス", 12, False),
    ("根拠",     40, True),
    ("信頼度",   10, False),
]

# ステータス別フィル
_STATUS_FILL: dict[str, PatternFill] = {
    "明記":   _FILL_MEIKI,
    "推定":   _FILL_SUITEI,
    "未記載": _FILL_MISHUKI,
}


# ------------------------------------------------------------------
# 内部ユーティリティ
# ------------------------------------------------------------------

def _normalize_value(value: Any, status: str) -> str:
    """値を文字列化する。

    - status="未記載" の場合は空文字列を返す（セルを空にする）。
    - リスト/配列の場合は "・\n" で結合する。
    """
    if status == "未記載":
        return ""
    if isinstance(value, list):
        return "・\n".join(str(v) for v in value if v)
    if value is None:
        return ""
    return str(value).strip()


def _build_sheet(wb: Workbook, sheet_name: str, items: list[dict]) -> None:
    """1シートを構築する。

    Args:
        wb: Workbook。
        sheet_name: シート名（"顧客の型" or "物件の型"）。
        items: sheet_output.json の customer_sheet または project_sheet リスト。
    """
    ws = wb.create_sheet(title=sheet_name)

    # --- 列幅設定 ---
    for col_idx, (_, width, _wrap) in enumerate(_COLUMNS, 1):
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    # --- ヘッダー行 (row 1) ---
    for col_idx, (label, _, _wrap) in enumerate(_COLUMNS, 1):
        cell = ws.cell(row=1, column=col_idx, value=label)
        cell.font = _FONT_HEADER
        cell.fill = _FILL_HEADER
        cell.border = _BORDER
        cell.alignment = _WRAP_CENTER

    # オートフィルター
    ws.auto_filter.ref = f"A1:{get_column_letter(len(_COLUMNS))}1"

    # --- データ行 ---
    for row_idx, item in enumerate(items, 2):
        category = str(item.get("category", ""))
        name     = str(item.get("name", ""))
        status   = str(item.get("status", "未記載"))
        evidence = str(item.get("evidence", ""))
        confidence = str(item.get("confidence", ""))
        value    = _normalize_value(item.get("value", ""), status)

        row_data = [category, name, value, status, evidence, confidence]
        fill = _STATUS_FILL.get(status, _FILL_MEIKI)

        for col_idx, cell_value in enumerate(row_data, 1):
            cell = ws.cell(row=row_idx, column=col_idx, value=cell_value)
            cell.font = _FONT_BODY
            cell.fill = fill
            cell.border = _BORDER

            # 抽出内容（列3）と根拠（列5）はラップ
            _, _, should_wrap = _COLUMNS[col_idx - 1]
            cell.alignment = _WRAP if should_wrap else Alignment(vertical="top")

        # 行高さ: 抽出内容が長い場合は高くする
        content_len = len(value)
        row_height = max(15, min(content_len // 20 * 13 + 15, 200))
        ws.row_dimensions[row_idx].height = row_height


# ------------------------------------------------------------------
# 公開 API
# ------------------------------------------------------------------

def create_proposal_excel(sheet_output: dict) -> bytes:
    """sheet_output.json の内容から Excel を生成する。

    Args:
        sheet_output: {"customer_sheet": [...], "project_sheet": [...]}
            各リストのアイテムは以下のキーを持つ dict:
            - category:   大項目名
            - name:       項目名
            - value:      抽出内容（str または list[str]）
            - status:     "明記" | "推定" | "未記載"
            - evidence:   根拠
            - confidence: "高" | "中" | "低"

    Returns:
        .xlsx ファイルのバイト列。
    """
    customer_items: list[dict] = sheet_output.get("customer_sheet", [])
    project_items:  list[dict] = sheet_output.get("project_sheet", [])

    wb = Workbook()
    # デフォルトシートを削除
    default_sheet = wb.active
    if default_sheet is not None:
        wb.remove(default_sheet)

    _build_sheet(wb, "顧客の型", customer_items)
    _build_sheet(wb, "物件の型", project_items)

    # 凡例シート
    _build_legend_sheet(wb)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _write_data_row(ws, row_idx: int, row_data: list, fill: PatternFill) -> None:
    """1データ行をスタイル付きで書き込む。"""
    for col_idx, cell_value in enumerate(row_data, 1):
        cell = ws.cell(row=row_idx, column=col_idx, value=cell_value)
        cell.font = _FONT_BODY
        cell.fill = fill
        cell.border = _BORDER
        _, _, should_wrap = _COLUMNS[col_idx - 1]
        cell.alignment = _WRAP if should_wrap else Alignment(vertical="top")
    content_len = len(str(row_data[2]))
    ws.row_dimensions[row_idx].height = max(15, min(content_len // 20 * 13 + 15, 200))


def _build_sheet_from_json(
    wb: Workbook,
    sheet_name: str,
    sheet_key: str,
    proposal_json: dict[str, dict],
    row_definitions: list[dict],
    update_date: str,
) -> None:
    """proposalJson から1シートを構築する（field_id ベースで照合）。

    row_definitions は proposal_template.get_excel_row_definitions() から取得した
    [{"category": 大項目, "field_id": id, "label": ラベル}, ...] のリスト。

    update_date は Excel 出力時の当日日付（自動セット）。基本情報の先頭に「更新日」
    行として挿入する。テンプレート・proposalJson には含めない。
    """
    ws = wb.create_sheet(title=sheet_name)
    col_widths = [20, 28, 40, 14, 40, 10]
    headers = ["大項目", "項目名", "抽出内容", "ステータス", "根拠", "信頼度"]
    for i, (w, h) in enumerate(zip(col_widths, headers), 1):
        ws.column_dimensions[get_column_letter(i)].width = w
        cell = ws.cell(row=1, column=i, value=h)
        cell.font = _FONT_HEADER
        cell.fill = _FILL_HEADER
        cell.border = _BORDER
        cell.alignment = _WRAP_CENTER

    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}1"

    # --- 更新日（自動セット・基本情報の先頭） ---
    _write_data_row(
        ws,
        2,
        ["基本情報", "更新日", update_date, "明記", "（出力時に自動設定）", "-"],
        _STATUS_FILL_NEW["明記"],
    )

    sheet_data = proposal_json.get(sheet_key, {})
    for row_idx, row_def in enumerate(row_definitions, 3):
        category = row_def["category"]
        field_id = row_def["field_id"]
        name = row_def["label"]

        # field_id で直接照合（単一の正）
        field_data = sheet_data.get(field_id)

        value = field_data.get("value", "") if field_data else ""
        status = field_data.get("status", "未記載") if field_data else "未記載"
        evidence = field_data.get("evidence", "") if field_data else ""
        confidence = _CONFIDENCE_LABEL.get(
            field_data.get("confidence", "none") if field_data else "none", "-"
        )

        if not value:
            status = "未記載"
            value = ""

        fill = _STATUS_FILL_NEW.get(status, _FILL_MEIKI)
        row_data = [category, name, value, status, evidence or "", confidence]
        _write_data_row(ws, row_idx, row_data, fill)


def _build_review_sheet(wb: Workbook, issues: list[str]) -> None:
    """確認事項シートを追加する（未記載・要確認・矛盾ありの項目一覧）。"""
    ws = wb.create_sheet(title="確認事項")
    ws.column_dimensions["A"].width = 12
    ws.column_dimensions["B"].width = 60

    headers = ["ステータス", "内容"]
    for i, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=i, value=h)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="C62828")
        cell.border = _BORDER

    if not issues:
        ws.cell(row=2, column=1, value="問題なし")
        ws.cell(row=2, column=2, value="すべての必須項目が確認済みです。")
        return

    for row_idx, issue in enumerate(issues, 2):
        status_part = "要確認" if "要確認" in issue else ("矛盾あり" if "矛盾あり" in issue else "未記載")
        fill = _STATUS_FILL_NEW.get(status_part, _FILL_MEIKI)
        ws.cell(row=row_idx, column=1, value=status_part).fill = fill
        ws.cell(row=row_idx, column=2, value=issue).fill = fill


def create_proposal_excel_from_json(
    proposal_json: dict[str, dict],
    issues: list[str] | None = None,
) -> bytes:
    """proposalJson（構造化JSON）から直接 Excel を生成する。

    Args:
        proposal_json: バリデーション済みの構造化JSON
            { "customer": {field_id: FieldData}, "project": {field_id: FieldData} }
        issues: バリデーション時に検出した問題一覧（確認事項シートに出力）

    Returns:
        .xlsx ファイルのバイト列
    """
    from .proposal_template import get_excel_row_definitions

    # 行定義は proposal_template.py が単一の正
    row_defs = get_excel_row_definitions()

    # 更新日は出力時の当日日付を自動セット（両シート共通）
    update_date = datetime.now().strftime("%Y/%m/%d")

    wb = Workbook()
    if wb.active:
        wb.remove(wb.active)

    _build_sheet_from_json(wb, "顧客の型", "customer", proposal_json, row_defs["customer"], update_date)
    _build_sheet_from_json(wb, "物件の型", "project", proposal_json, row_defs["project"], update_date)
    _build_review_sheet(wb, issues or [])
    _build_legend_sheet_new(wb)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _build_legend_sheet_new(wb: Workbook) -> None:
    """凡例シートを追加する（新ステータス対応版）。"""
    ws = wb.create_sheet(title="凡例")
    ws.column_dimensions["A"].width = 16
    ws.column_dimensions["B"].width = 55
    ws.column_dimensions["C"].width = 14

    for i, h in enumerate(["ステータス", "意味", "背景色"], 1):
        ws.cell(row=1, column=i).font = Font(bold=True)
        ws.cell(row=1, column=i).value = h

    legend = [
        ("明記",         "議事録・資料に明示的に記載されている",             "白"),
        ("ユーザー入力", "チャットでユーザーが直接入力した情報",               "薄緑"),
        ("要確認",       "推定できるが明記されていない（人間による確認推奨）", "薄黄"),
        ("矛盾あり",     "複数箇所で内容が矛盾している",                     "薄赤"),
        ("未記載",       "情報が確認できなかった項目",                       "薄グレー"),
    ]
    for row_idx, (status, meaning, color) in enumerate(legend, 2):
        fill = _STATUS_FILL_NEW.get(status, _FILL_MEIKI)
        for ci, val in enumerate([status, meaning, color], 1):
            cell = ws.cell(row=row_idx, column=ci, value=val)
            cell.fill = fill
            cell.border = _BORDER


def _build_legend_sheet(wb: Workbook) -> None:
    """凡例シートを追加する。"""
    ws = wb.create_sheet(title="凡例")
    ws.column_dimensions["A"].width = 15
    ws.column_dimensions["B"].width = 50
    ws.column_dimensions["C"].width = 20

    header_data = [("ステータス", "意味", "背景色")]
    legend_data = [
        ("明記",   "議事録に明示的に記載されている情報",           "白"),
        ("推定",   "文脈から合理的に推定した情報（人間による確認推奨）", "薄黄"),
        ("未記載", "情報が記載・推定できなかった項目",              "薄グレー"),
    ]

    for col_idx, header in enumerate(header_data[0], 1):
        cell = ws.cell(row=1, column=col_idx, value=header)
        cell.font = Font(bold=True)

    for row_idx, (status, meaning, color) in enumerate(legend_data, 2):
        ws.cell(row=row_idx, column=1, value=status)
        ws.cell(row=row_idx, column=2, value=meaning)
        ws.cell(row=row_idx, column=3, value=color)
        fill = _STATUS_FILL.get(status, _FILL_MEIKI)
        for col_idx in range(1, 4):
            ws.cell(row=row_idx, column=col_idx).fill = fill
            ws.cell(row=row_idx, column=col_idx).border = _BORDER
