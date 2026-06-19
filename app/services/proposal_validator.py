"""提案の型 構造化JSON バリデーター

proposal_diff（AI差分）と proposalJson（フロント全体）の両方を検証する。
field_id / status / confidence / value の整合性チェックと正規化を行う。
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────────────────────────────────────
# 定数
# ──────────────────────────────────────────────────────────────────────────────

VALID_STATUSES = {"明記", "ユーザー入力", "要確認", "矛盾あり", "未記載"}
VALID_CONFIDENCES = {"high", "medium", "low", "none"}
VALID_UPDATED_BY = {"ai", "user"}
VALID_SHEET_KEYS = {"customer", "project"}


# テンプレートのキー（customer/property）→ 内部キー（customer/project）の対応
_TEMPLATE_KEY_TO_INTERNAL = {"customer": "customer", "property": "project"}


def _build_valid_field_ids() -> dict[str, set[str]]:
    """proposal_template.py から有効な field_id セットを構築する。

    テンプレートのキー property は内部キー project に変換する。
    """
    from .proposal_template import PROPOSAL_TEMPLATE

    valid: dict[str, set[str]] = {"customer": set(), "project": set()}
    for sheet_key, sheet in PROPOSAL_TEMPLATE.items():
        internal_key = _TEMPLATE_KEY_TO_INTERNAL.get(sheet_key)
        if internal_key is None:
            continue
        target = valid[internal_key]
        for f in sheet.get("header_fields", []):
            target.add(f["id"])
        for section in sheet.get("sections", []):
            for f in section.get("fields", []):
                target.add(f["id"])
    return valid


def _sanitize_field(field_data: dict[str, Any], field_id: str) -> dict[str, Any]:
    """1フィールドを正規化して返す。異常値はデフォルトに置き換える。"""
    value = field_data.get("value")
    if isinstance(value, str) and not value.strip():
        value = None

    status = field_data.get("status", "未記載")
    if status not in VALID_STATUSES:
        logger.warning("Invalid status %r for field %r → 要確認", status, field_id)
        status = "要確認"

    confidence = field_data.get("confidence", "none")
    if confidence not in VALID_CONFIDENCES:
        logger.warning("Invalid confidence %r for field %r → low", confidence, field_id)
        confidence = "low"

    updated_by = field_data.get("updated_by", "ai")
    if updated_by not in VALID_UPDATED_BY:
        updated_by = "ai"

    # value が null の場合は status/confidence を強制
    if value is None:
        status = "未記載"
        confidence = "none"

    evidence = field_data.get("evidence")
    if isinstance(evidence, str) and not evidence.strip():
        evidence = None

    return {
        "field_id": field_id,
        "label": field_data.get("label", field_id),
        "value": value,
        "status": status,
        "confidence": confidence,
        "evidence": evidence,
        "updated_by": updated_by,
    }


# ──────────────────────────────────────────────────────────────────────────────
# 公開 API
# ──────────────────────────────────────────────────────────────────────────────

def validate_proposal_diff(diff: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """AI が返した proposal_diff を検証・正規化して返す。

    - 未知の field_id はドロップ（汚染防止）
    - 不正な status / confidence はデフォルト値に置き換え
    - value=null の場合は status=未記載 に強制

    Returns
    -------
    dict: { "customer": {field_id: FieldData}, "project": {field_id: FieldData} }
    """
    valid_ids = _build_valid_field_ids()
    result: dict[str, dict[str, Any]] = {"customer": {}, "project": {}}

    for sheet_key in VALID_SHEET_KEYS:
        sheet_data = diff.get(sheet_key, {})
        if not isinstance(sheet_data, dict):
            logger.warning("proposal_diff.%s is not dict, skipping", sheet_key)
            continue
        known_ids = valid_ids.get(sheet_key, set())
        for field_id, field_data in sheet_data.items():
            if field_id not in known_ids:
                logger.debug("Unknown field_id %r in %s → dropped", field_id, sheet_key)
                continue
            if not isinstance(field_data, dict):
                logger.warning("field_data for %r is not dict → skipped", field_id)
                continue
            result[sheet_key][field_id] = _sanitize_field(field_data, field_id)

    logger.info(
        "validate_proposal_diff: customer=%d, project=%d",
        len(result["customer"]), len(result["project"]),
    )
    return result


def validate_proposal_json(
    proposal_json: dict[str, Any],
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Excel出力時に呼ぶ。proposalJson 全体を検証・正規化する。

    Returns
    -------
    (validated_json, issues): 正規化済みJSON と 問題一覧（ログ・確認事項シート用）
    """
    valid_ids = _build_valid_field_ids()
    result: dict[str, dict[str, Any]] = {"customer": {}, "project": {}}
    issues: list[str] = []

    for sheet_key in VALID_SHEET_KEYS:
        sheet_data = proposal_json.get(sheet_key, {})
        if not isinstance(sheet_data, dict):
            issues.append(f"{sheet_key}: データ形式が不正（dictではない）")
            continue
        known_ids = valid_ids.get(sheet_key, set())
        for field_id, field_data in sheet_data.items():
            if field_id not in known_ids:
                issues.append(f"{sheet_key}.{field_id}: 未知のfield_id（無視）")
                continue
            if not isinstance(field_data, dict):
                issues.append(f"{sheet_key}.{field_id}: フィールドデータが不正")
                continue
            sanitized = _sanitize_field(field_data, field_id)
            result[sheet_key][field_id] = sanitized

            # 問題のある状態を issues に記録
            status = sanitized["status"]
            if status in ("要確認", "矛盾あり"):
                issues.append(
                    f"{sheet_key}.{field_id}（{sanitized['label']}）: status={status}"
                    + (f"、evidence={sanitized['evidence']}" if sanitized["evidence"] else "")
                )

    logger.info(
        "validate_proposal_json: customer=%d, project=%d, issues=%d",
        len(result["customer"]), len(result["project"]), len(issues),
    )
    return result, issues
