"""提案の型: 会話履歴パース（[PROPOSAL_EXTRACTED] ブロック）

routers/proposal.py から抽出したドメインロジック。
AIが書いた抽出結果ブロックの確定的パースと、ラベル⇔フィールドIDの
マッピングを担当する。
"""
from __future__ import annotations

import re

from ..core.logging import slog

_EXTRACTED_BLOCK_RE = re.compile(r"\[PROPOSAL_EXTRACTED\]([\s\S]*?)\[/PROPOSAL_EXTRACTED\]")


def _build_label_to_field_map() -> dict[str, tuple[str, str]]:
    """ラベル → (sheet_key, field_id) のマッピングを構築する"""
    from .proposal_template import PROPOSAL_TEMPLATE

    label_to_field: dict[str, tuple[str, str]] = {}
    for sheet_key, sheet in PROPOSAL_TEMPLATE.items():
        for f in sheet.get("header_fields", []):
            label_to_field[f["label"]] = (sheet_key, f["id"])
        for section in sheet.get("sections", []):
            for f in section.get("fields", []):
                label_to_field[f["label"]] = (sheet_key, f["id"])
    return label_to_field


def parse_proposal_extracted_blocks(history: list[dict]) -> dict[str, dict[str, str]]:
    """会話履歴の [PROPOSAL_EXTRACTED] ブロックを直接パースしてフィールド値を取得する。

    AIが書いた抽出結果ブロックを Python で確定的に読み取る（gpt-4.1 再抽出より確実）。
    最後のブロックが最新情報を持つ。
    """
    label_to_field = _build_label_to_field_map()

    # AI メッセージから最後の [PROPOSAL_EXTRACTED] ブロックを取得
    last_block = ""
    for msg in history:
        if msg.get("role") == "assistant":
            content = msg.get("content", "")
            m = _EXTRACTED_BLOCK_RE.search(content)
            if m:
                last_block = m.group(1)

    if not last_block:
        return {"customer": {}, "property": {}}

    result: dict[str, dict[str, str]] = {"customer": {}, "property": {}}

    for line in last_block.splitlines():
        line = line.strip()
        if not line.startswith("・"):
            continue
        line = line.lstrip("・").replace("★NEW", "").strip()
        # 「ラベル：値」または「ラベル: 値」の形式
        sep = "："
        if sep not in line:
            sep = ":"
        if sep not in line:
            continue
        label, value = line.split(sep, 1)
        label = label.strip()
        value = value.strip()
        if not value or value in ("（未確認）", "（まだ確認できた項目がありません）"):
            continue
        if label in label_to_field:
            sheet_key, field_id = label_to_field[label]
            result[sheet_key][field_id] = value

    slog("proposal:parse_extracted:done", {
        "customer_fields": len(result["customer"]),
        "property_fields": len(result["property"]),
    })
    return result


def parsed_fields_to_label_values(parsed: dict[str, dict[str, str]]) -> dict[str, str]:
    """field_id → label の逆引きでラベル→値の辞書に変換する"""
    from .proposal_template import PROPOSAL_TEMPLATE

    field_id_to_label: dict[str, str] = {}
    for sheet in PROPOSAL_TEMPLATE.values():
        for f in sheet.get("header_fields", []):
            field_id_to_label[f["id"]] = f["label"]
        for section in sheet.get("sections", []):
            for f in section.get("fields", []):
                field_id_to_label[f["id"]] = f["label"]

    label_values: dict[str, str] = {}
    for sheet_key in ("customer", "property"):
        for field_id, value in parsed.get(sheet_key, {}).items():
            label = field_id_to_label.get(field_id, field_id)
            label_values[label] = value
    return label_values


def build_meeting_notes_from_history(history: list[dict]) -> str:
    """会話履歴を抽出パイプライン用のテキストに変換する。

    - [PROPOSAL_EXTRACTED] ブロックは除去（AIの中間出力であり生情報ではないため）
    - 「アップロードファイル」の context を含むメッセージを優先的に前に置く
    - 直近 50 件の履歴を使用
    """
    file_parts: list[str] = []
    chat_parts: list[str] = []

    for msg in history[-50:]:
        role = msg.get("role", "")
        content = msg.get("content", "")

        # [PROPOSAL_EXTRACTED] ブロックを除去（AIの内部処理出力のため）
        content = _EXTRACTED_BLOCK_RE.sub("", content)
        content = content.strip()

        if not content:
            continue

        prefix = "営業担当" if role == "user" else "AI"
        line = f"{prefix}: {content}"

        # ファイルアップロードが含まれるメッセージは先頭に集める
        if "【アップロードファイル:" in content:
            file_parts.append(line)
        else:
            chat_parts.append(line)

    parts = file_parts + chat_parts
    return "\n\n".join(parts)
