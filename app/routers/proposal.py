"""提案の型 Excel 生成 API（専用機能）

プレゼンストーリー検討（sales_presentation_story）の会話履歴から
[PROPOSAL_EXTRACTED] ブロックをパースし、提案の型 Excel を生成する。
履歴パースのドメインロジックは services/proposal_history_parser.py に分離し、
ここは I/O とオーケストレーションのみ。
"""
from __future__ import annotations

import traceback
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from ..auth import current_user
from ..core.logging import slog
from ..infra.repositories.proposal_artifact_repository import ProposalArtifactRepository
from ..services.proposal_excel_service import (
    create_proposal_excel,
    create_proposal_excel_from_json,
)
from ..services.proposal_extraction_service import build_sheet_output_from_labels
from ..services.proposal_history_parser import (
    parse_proposal_extracted_blocks,
    parsed_fields_to_label_values,
)
from ..services.proposal_validator import validate_proposal_json
from ..stores import is_valid_download_id, put_artifact

router = APIRouter()


class ProposalHistoryMessage(BaseModel):
    """会話履歴の1メッセージ（role と content 以外は無視する）"""
    role: str = ""
    content: str = ""


class ProposalExcelRequest(BaseModel):
    history: list[ProposalHistoryMessage] = []
    customer_name: str = ""
    property_name: str = ""
    # プレゼンストーリー検討の編集パネル方式。構造化 proposalJson が渡された場合は
    # こちらを正として Excel を生成する（履歴パースより優先）
    proposal_json: dict | None = None


def _generate_excel_from_json(request: ProposalExcelRequest) -> dict:
    """編集パネル方式: 構造化 proposalJson を検証して Excel を生成する。"""
    validated_json, issues = validate_proposal_json(request.proposal_json or {})
    if issues:
        slog("proposal:excel:validation_issues", {"count": len(issues)})

    # 顧客名・物件名がリクエストで指定され、JSON 側に未設定なら補う
    if request.customer_name and "customer_name" not in validated_json.get("customer", {}):
        validated_json.setdefault("customer", {})["customer_name"] = {
            "field_id": "customer_name", "label": "顧客名", "value": request.customer_name,
            "status": "明記", "confidence": "high", "evidence": None, "updated_by": "user",
        }
    if request.property_name and "delivery_destination" not in validated_json.get("project", {}):
        validated_json.setdefault("project", {})["delivery_destination"] = {
            "field_id": "delivery_destination", "label": "納入先", "value": request.property_name,
            "status": "明記", "confidence": "high", "evidence": None, "updated_by": "user",
        }

    try:
        excel_bytes = create_proposal_excel_from_json(validated_json, issues)
    except Exception as e:
        slog("proposal:excel:error", repr(e), traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Excel生成エラー: {str(e)}")

    customer_label = request.customer_name or "export"
    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    title = f"提案の型_{customer_label}_{timestamp}"
    excel_id = put_artifact("excel", excel_bytes, title=title)
    ProposalArtifactRepository.save(excel_id, {
        "facts": [],
        "sheet_output": validated_json,
        "review": {"issues": issues},
        "review_md": "",
    })
    slog("proposal:excel:done", {"excel_id": excel_id, "issues": len(issues)})
    return {"excel_id": excel_id, "title": title}


@router.post("/api/proposal/generate-excel")
async def generate_proposal_excel(request: ProposalExcelRequest, user: dict = Depends(current_user)):
    """提案の型 Excel を生成する。

    - 編集パネル方式（proposal_json あり）: 構造化 JSON をバリデーションして Excel 化（優先）
    - 履歴パース方式（従来）: 会話の [PROPOSAL_EXTRACTED] ブロックをパースして Excel 化
    """
    # ── 編集パネル方式: 構造化 proposalJson を正として Excel 生成 ──
    if request.proposal_json:
        return await run_in_threadpool(_generate_excel_from_json, request)

    if not request.history:
        raise HTTPException(status_code=400, detail="会話履歴が空です。議事録をアップロードしてから実行してください。")

    history = [msg.model_dump() for msg in request.history]

    # ① [PROPOSAL_EXTRACTED] ブロックを直接パース（主要な情報源）し、
    #    ラベル→値の辞書に変換する
    parsed = parse_proposal_extracted_blocks(history)
    label_values = parsed_fields_to_label_values(parsed)

    # ② 全項目スケルトンに値を埋めてsheet_output形式に変換
    sheet_output = build_sheet_output_from_labels(label_values)

    # ③ 顧客名・物件名がリクエストで指定された場合は上書き
    if request.customer_name:
        _inject_value(sheet_output["customer_sheet"], "顧客名", request.customer_name)
    if request.property_name:
        _inject_value(sheet_output["project_sheet"], "納入先", request.property_name)

    slog("proposal:excel:start", {
        "label_values": len(label_values),
        "customer_items": len(sheet_output["customer_sheet"]),
        "project_items": len(sheet_output["project_sheet"]),
    })

    try:
        excel_bytes = create_proposal_excel(sheet_output)
    except Exception as e:
        slog("proposal:excel:error", repr(e), traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Excel生成エラー: {str(e)}")

    customer_label = request.customer_name or "export"
    timestamp = datetime.now().strftime("%Y%m%d_%H%M")
    title = f"提案の型_{customer_label}_{timestamp}"

    excel_id = put_artifact("excel", excel_bytes, title=title)

    # 構造化アーティファクト（JSON）はバイナリストアと別のリポジトリで管理
    ProposalArtifactRepository.save(excel_id, {
        "facts": [],
        "sheet_output": sheet_output,
        "review": {},
        "review_md": "",
    })

    slog("proposal:excel:done", {
        "excel_id": excel_id,
        "customer_sheet": len(sheet_output.get("customer_sheet", [])),
        "project_sheet": len(sheet_output.get("project_sheet", [])),
    })

    return {
        "excel_id": excel_id,
        "title": title,
    }


def _inject_value(sheet: list[dict], name: str, value: str) -> None:
    """シートリスト内の特定項目名の value を上書きする。見つからなければ何もしない。"""
    for item in sheet:
        if item.get("name") == name:
            item["value"] = value
            item["status"] = "明記"
            return


def _get_proposal_artifact(excel_id: str) -> dict:
    if not is_valid_download_id(excel_id):
        raise HTTPException(status_code=400, detail="無効なID形式です")
    entry = ProposalArtifactRepository.find(excel_id)
    if not entry:
        raise HTTPException(status_code=404, detail="アーティファクトが見つかりません（有効期限切れの可能性）")
    return entry


@router.get("/api/proposal/artifacts/{excel_id}/facts")
async def get_proposal_facts(excel_id: str, user: dict = Depends(current_user)):
    """提案の型 抽出パイプラインの事実リスト（Stage 1 出力）を返す。"""
    entry = _get_proposal_artifact(excel_id)
    return {"facts": entry["facts"]}


@router.get("/api/proposal/artifacts/{excel_id}/sheet_output")
async def get_proposal_sheet_output(excel_id: str, user: dict = Depends(current_user)):
    """提案の型 抽出パイプラインのシート出力（Stage 2 出力）を返す。"""
    entry = _get_proposal_artifact(excel_id)
    return {"sheet_output": entry["sheet_output"]}


@router.get("/api/proposal/artifacts/{excel_id}/review")
async def get_proposal_review(excel_id: str, user: dict = Depends(current_user)):
    """提案の型 抽出パイプラインのレビュー結果（Stage 3 出力）を返す。"""
    entry = _get_proposal_artifact(excel_id)
    return {
        "review": entry["review"],
        "review_md": entry["review_md"],
    }
