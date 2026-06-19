"""提案の型 3段階抽出パイプライン

Stage 1: 事実抽出（extract モデル）     → facts.json
Stage 2: シート分類（map モデル）        → sheet_output.json
Stage 3: レビュー・品質チェック（review モデル） → review.json + review.md

使用例:
    from app.services.proposal_extraction_service import run_extraction_pipeline
    result = run_extraction_pipeline(meeting_notes)
    # result = {"facts": [...], "sheet_output": {...}, "review": {...}, "review_md": "..."}
"""

from __future__ import annotations

import json
import re
import traceback
from pathlib import Path
from typing import Any

from ..core.logging import slog

# ===========================================================================
# Stage 1 プロンプト: 事実抽出
# ===========================================================================

FACT_EXTRACTION_SYSTEM_PROMPT = """\
あなたはオフィス家具メーカー（岡村製作所）の営業支援AIです。
議事録・打ち合わせメモから、提案活動に必要な事実を正確に抽出します。

## 重要ルール
1. **情報を発明しない**: 記載・会話内容に基づく事実のみ抽出する。推測・補完は "推定" として明示。
2. **納入先の区別（最重要）**:
   - 「顧客企業の商品・サービスの納入先」= 顧客企業が販売する商品やサービスを届ける相手先（顧客のビジネスの販売先・取引先）
   - 「本案件における納入先」= 今回のオフィス家具・什器を設置する場所・拠点（建物名・住所）
   - この2つを絶対に混同しないこと。
3. **ステータス判定**:
   - "明記": 議事録に明示的に書かれている
   - "推定": 文脈から合理的に推定できるが明示されていない
   - "未記載": 情報がない、または判断できない
4. JSONのみ出力（説明文・コードブロック記号は不要）。
"""

FACT_EXTRACTION_PROMPT = """\
以下の打ち合わせ内容（議事録・会話履歴）から事実を抽出し、指定のJSON形式で返してください。

## 抽出対象カテゴリ
- 顧客名
- 業界
- 事業内容
- 顧客企業の商品・サービスの納入先（顧客がビジネスとして販売・提供している先）
- 本案件における納入先（今回のオフィス家具を設置する場所）
- 移転の背景
- 現在の課題
- 顧客のニーズ
- 顧客が重視すること
- 必要スペース
- 提案の方向性
- キーパーソン
- 決定事項
- 未決事項
- 次回アクション

## 出力JSON形式
{{
  "facts": [
    {{
      "category": "カテゴリ名",
      "content": "抽出した内容。未記載の場合は空文字列。",
      "status": "明記|推定|未記載",
      "evidence": "根拠となる発言・記載（未記載の場合は空文字列）",
      "confidence": "高|中|低"
    }}
  ]
}}

## 打ち合わせ内容
{meeting_notes}
"""

# ===========================================================================
# Stage 2 プロンプト: シート分類
# ===========================================================================

CLASSIFICATION_SYSTEM_PROMPT = """\
あなたはオフィス家具メーカー（岡村製作所）の営業支援AIです。
抽出された事実を、営業提案シート（顧客の型・物件の型）の各項目にマッピングします。

## 重要ルール
1. **全項目を必ず出力**: 情報がない項目も status="未記載"、value="" で必ず含める。
2. **納入先の区別（最重要）**:
   - customer_sheet の「顧客企業の商品・サービスの納入先」= 顧客のビジネスの販売先（顧客の取引先）
   - project_sheet の「納入先」= 今回の什器を設置する建物・場所
   - 絶対に混同しないこと。
3. ステータスを正確に引き継ぐ（明記・推定・未記載）。
4. JSONのみ出力（説明文・コードブロック記号は不要）。
"""

CLASSIFICATION_PROMPT = """\
以下の事実リスト（facts.json）を、営業提案シートの各項目にマッピングしてください。

## 顧客の型（customer_sheet）の項目定義

### 基本情報
- 顧客名
- 業界
- 事業内容
- 業界内ポジション
- 顧客企業の商品・サービスの納入先（顧客のビジネスの販売先・取引先）
- 顧客の競合会社
- 顧客の主な実績
- 業績状況

### 顧客理解
- 顧客の課題
- 顧客が重視すること
- 意思決定方法
- キーパーソン
- 決定要因の優先順位
- 採用しているサービス・アイテム
- 採用理由

### 関係性・接点
- 過去の取引情報
- 過去のクレーム
- 現状のオフィス状況
- 接点・打ち手
- 他プレイヤーとの関係
- 特筆すべき事項

## 物件の型（project_sheet）の項目定義

### 基本情報
- 納入先（今回の什器を設置する建物・場所）
- 納入住所
- 床面積
- 人員
- 工期
- 種別
- 予算
- 什器内容

### 物件の背景・目的
- 移転・新築・改装理由
- プロジェクトチームの構成
- 顧客データホルダー
- 注文者
- キーパーソン
- VIP・役員
- 物件における決定ポイント
- 決定方法

### 顧客の課題と提案
- 顧客の課題・ニーズ
- 提案のコア
- 顧客の重視ポイント
- 必要スペース
- 現在のオフィス課題
- 働き方の変化

### 競合・他プレイヤー
- PM会社
- デザイン会社
- その他プレイヤー
- 競合の動き
- 競合の強み
- 当社の強み
- 当社の弱み

### 過去取引・案件サマリ
- 過去の取引履歴
- シェア
- 人脈・互恵
- クレーム
- 案件における活動サマリ
- 次回アクション

## 出力JSON形式
{{
  "customer_sheet": [
    {{
      "category": "大項目名（基本情報など）",
      "name": "項目名",
      "value": "内容（未記載の場合は空文字列）",
      "status": "明記|推定|未記載",
      "evidence": "根拠（未記載の場合は空文字列）",
      "confidence": "高|中|低"
    }}
  ],
  "project_sheet": [
    {{
      "category": "大項目名",
      "name": "項目名",
      "value": "内容（未記載の場合は空文字列）",
      "status": "明記|推定|未記載",
      "evidence": "根拠（未記載の場合は空文字列）",
      "confidence": "高|中|低"
    }}
  ]
}}

## 事実リスト（facts.json）
{facts_json}
"""

# ===========================================================================
# Stage 3 プロンプト: レビュー・品質チェック
# ===========================================================================

REVIEW_SYSTEM_PROMPT = """\
あなたはオフィス家具メーカー（岡村製作所）のベテラン営業マネージャーです。
AIが抽出した提案シートの内容を批判的に検証し、問題点を報告します。

## チェック観点
1. **納入先の混同チェック（最重要）**: 「顧客企業の商品・サービスの納入先」と「本案件の納入先」が混同されていないか
2. **矛盾チェック**: 顧客名・業界・事業内容の一貫性、ニーズと提案方向性の整合性
3. **未記載項目の確認**: 重要な項目（顧客名・キーパーソン・課題・提案方向性）が未記載でないか
4. **推定項目の確認**: 推定で記載した項目は人間による確認が必要
5. **全体品質評価**: 高・中・低
"""

REVIEW_PROMPT = """\
以下の事実リストと提案シート出力を検証し、指定のJSON形式でレビュー結果を返してください。

## 検証のポイント
- 「顧客企業の商品・サービスの納入先」と「本案件の納入先（設置場所）」が正しく区別されているか
- ニーズ・課題と提案のコアが整合しているか
- 顧客名・業界・担当者情報に一貫性があるか
- 重要フィールドが未記載になっていないか（必須の情報が欠落していれば指摘）
- 推定で記入した項目のうち、人間が確認すべきものはどれか

## 出力JSON形式
{{
  "issues": [
    {{
      "type": "矛盾|誤分類|整合性エラー",
      "description": "問題の詳細説明",
      "affected_field": "影響を受けるフィールド名"
    }}
  ],
  "warnings": [
    {{
      "type": "未記載|推定|要確認",
      "description": "警告の詳細説明"
    }}
  ],
  "human_review_needed": [
    "人間が確認すべき事項の説明"
  ],
  "overall_quality": "高|中|低",
  "summary": "全体的な抽出品質のサマリーコメント（日本語2〜3文）"
}}

## 事実リスト（facts.json）
{facts_json}

## 提案シート出力（sheet_output.json）
{sheet_output_json}
"""


# ===========================================================================
# ユーティリティ
# ===========================================================================

def _clean_json_response(raw: str) -> str:
    """LLM 応答からコードブロック記号などを取り除いて JSON 文字列にする。"""
    text = raw.strip()
    # ```json ... ``` または ``` ... ``` を除去
    text = re.sub(r"^```[a-z]*\n?", "", text)
    text = re.sub(r"```\s*$", "", text)
    text = text.strip()
    # JSON オブジェクト/配列の先頭・末尾を探す
    for start_char, end_char in [('{', '}'), ('[', ']')]:
        start = text.find(start_char)
        end = text.rfind(end_char)
        if start != -1 and end != -1 and end > start:
            return text[start:end + 1]
    return text


def _parse_json_safely(raw: str, stage: str) -> Any:
    """JSON パースを試みる。失敗時は警告ログを出してデフォルト値を返す。"""
    cleaned = _clean_json_response(raw)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as e:
        slog("proposal:extract:json-parse-error", {"stage": stage, "raw": raw[:500]}, repr(e))
        return None


def _save_artifact(output_dir: str, filename: str, content: str) -> None:
    """アーティファクトをファイルに保存する（output_dir が指定された場合）。"""
    if not output_dir:
        return
    path = Path(output_dir) / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    slog("proposal:extract:artifact-saved", {"path": str(path)})


# ===========================================================================
# Stage 関数
# ===========================================================================

def _stage1_extract_facts(meeting_notes: str, output_dir: str | None) -> list[dict]:
    """Stage 1: 議事録から事実を抽出する。"""
    from ..infra.openai_client import get_llm_client

    slog("proposal:extract:stage1:start", {"input_chars": len(meeting_notes)})
    client = get_llm_client("extract")

    prompt = FACT_EXTRACTION_PROMPT.format(meeting_notes=meeting_notes)

    try:
        raw = client.complete(
            prompt=prompt,
            system_prompt=FACT_EXTRACTION_SYSTEM_PROMPT,
            temperature=0.0,
            max_tokens=4096,
        )
        parsed = _parse_json_safely(raw, "stage1")

        if parsed and isinstance(parsed, dict) and "facts" in parsed:
            facts = parsed["facts"]
        elif parsed and isinstance(parsed, list):
            facts = parsed
        else:
            slog("proposal:extract:stage1:unexpected-format", "using empty facts")
            facts = []

        slog("proposal:extract:stage1:ok", {"facts": len(facts)})

        if output_dir:
            _save_artifact(output_dir, "facts.json", json.dumps({"facts": facts}, ensure_ascii=False, indent=2))

        return facts

    except Exception as e:
        slog("proposal:extract:stage1:error", repr(e), traceback.format_exc())
        return []


def _stage2_classify_to_sheets(facts: list[dict], output_dir: str | None) -> dict:
    """Stage 2: 事実をシート項目にマッピングする。"""
    from ..infra.openai_client import get_llm_client

    slog("proposal:extract:stage2:start", {"facts": len(facts)})
    client = get_llm_client("map")

    facts_json_str = json.dumps({"facts": facts}, ensure_ascii=False, indent=2)
    prompt = CLASSIFICATION_PROMPT.format(facts_json=facts_json_str)

    # 事実がない場合でも全項目を空で返す最低限の出力を要求
    if not facts:
        slog("proposal:extract:stage2:no-facts", "proceeding with empty input")

    try:
        raw = client.complete(
            prompt=prompt,
            system_prompt=CLASSIFICATION_SYSTEM_PROMPT,
            temperature=0.0,
            max_tokens=8192,
        )
        parsed = _parse_json_safely(raw, "stage2")

        if parsed and isinstance(parsed, dict):
            sheet_output = {
                "customer_sheet": parsed.get("customer_sheet", []),
                "project_sheet": parsed.get("project_sheet", []),
            }
        else:
            slog("proposal:extract:stage2:unexpected-format", "using empty sheets")
            sheet_output = {"customer_sheet": [], "project_sheet": []}

        slog(
            "proposal:extract:stage2:ok",
            {
                "customer_sheet_items": len(sheet_output["customer_sheet"]),
                "project_sheet_items": len(sheet_output["project_sheet"]),
            },
        )

        if output_dir:
            _save_artifact(
                output_dir,
                "sheet_output.json",
                json.dumps(sheet_output, ensure_ascii=False, indent=2),
            )

        return sheet_output

    except Exception as e:
        slog("proposal:extract:stage2:error", repr(e), traceback.format_exc())
        return {"customer_sheet": [], "project_sheet": []}


def _stage3_review(
    facts: list[dict],
    sheet_output: dict,
    output_dir: str | None,
) -> tuple[dict, str]:
    """Stage 3: 抽出結果をレビューする。

    Returns:
        (review_dict, review_markdown_text)
    """
    from ..infra.openai_client import get_llm_client

    slog("proposal:extract:stage3:start")
    client = get_llm_client("review")

    facts_json_str = json.dumps({"facts": facts}, ensure_ascii=False, indent=2)
    sheet_output_json_str = json.dumps(sheet_output, ensure_ascii=False, indent=2)
    prompt = REVIEW_PROMPT.format(
        facts_json=facts_json_str,
        sheet_output_json=sheet_output_json_str,
    )

    default_review: dict = {
        "issues": [],
        "warnings": [],
        "human_review_needed": [],
        "overall_quality": "低",
        "summary": "レビューを実行できませんでした。",
    }

    try:
        raw = client.complete(
            prompt=prompt,
            system_prompt=REVIEW_SYSTEM_PROMPT,
            temperature=0.0,
            max_tokens=4096,
        )
        parsed = _parse_json_safely(raw, "stage3")

        if parsed and isinstance(parsed, dict):
            review = {
                "issues": parsed.get("issues", []),
                "warnings": parsed.get("warnings", []),
                "human_review_needed": parsed.get("human_review_needed", []),
                "overall_quality": parsed.get("overall_quality", "中"),
                "summary": parsed.get("summary", ""),
            }
        else:
            slog("proposal:extract:stage3:unexpected-format", "using default review")
            review = default_review

        # Markdown 形式のレビューを生成
        review_md = _build_review_markdown(review)

        slog(
            "proposal:extract:stage3:ok",
            {
                "issues": len(review["issues"]),
                "warnings": len(review["warnings"]),
                "quality": review.get("overall_quality"),
            },
        )

        if output_dir:
            _save_artifact(output_dir, "review.json", json.dumps(review, ensure_ascii=False, indent=2))
            _save_artifact(output_dir, "review.md", review_md)

        return review, review_md

    except Exception as e:
        slog("proposal:extract:stage3:error", repr(e), traceback.format_exc())
        review_md = _build_review_markdown(default_review)
        return default_review, review_md


def _build_review_markdown(review: dict) -> str:
    """review.json を人間が読みやすい Markdown に変換する。"""
    lines: list[str] = []
    lines.append("# 提案の型 抽出レビューレポート\n")

    quality = review.get("overall_quality", "不明")
    quality_emoji = {"高": "✅", "中": "⚠️", "低": "❌"}.get(quality, "❓")
    lines.append(f"## 全体品質: {quality_emoji} {quality}\n")
    lines.append(f"{review.get('summary', '')}\n")

    issues = review.get("issues", [])
    if issues:
        lines.append("## 問題点\n")
        for issue in issues:
            lines.append(f"- **[{issue.get('type', '')}]** {issue.get('description', '')}")
            if issue.get("affected_field"):
                lines.append(f"  - 影響フィールド: `{issue['affected_field']}`")
        lines.append("")

    warnings = review.get("warnings", [])
    if warnings:
        lines.append("## 警告\n")
        for warn in warnings:
            lines.append(f"- **[{warn.get('type', '')}]** {warn.get('description', '')}")
        lines.append("")

    human_needed = review.get("human_review_needed", [])
    if human_needed:
        lines.append("## 人間による確認が必要な項目\n")
        for item in human_needed:
            lines.append(f"- {item}")
        lines.append("")

    return "\n".join(lines)


# ===========================================================================
# シート定義（項目一覧）
# ここを変更するとExcel出力の行定義も変わる
# ===========================================================================

CUSTOMER_SHEET_ITEMS: list[tuple[str, str]] = [
    # (大項目, 項目名)
    ("基本情報", "顧客名"),
    ("基本情報", "業界"),
    ("基本情報", "事業内容"),
    ("基本情報", "業界内ポジション"),
    ("基本情報", "顧客企業の商品・サービスの納入先"),
    ("基本情報", "顧客の競合会社"),
    ("基本情報", "顧客の主な実績"),
    ("基本情報", "業績状況"),
    ("顧客理解", "顧客の課題"),
    ("顧客理解", "顧客が重視すること"),
    ("顧客理解", "意思決定方法"),
    ("顧客理解", "キーパーソン"),
    ("顧客理解", "決定要因の優先順位"),
    ("顧客理解", "採用しているサービス・アイテム"),
    ("顧客理解", "採用理由"),
    ("関係性・接点", "過去の取引情報"),
    ("関係性・接点", "過去のクレーム"),
    ("関係性・接点", "現状のオフィス状況"),
    ("関係性・接点", "接点・打ち手"),
    ("関係性・接点", "他プレイヤーとの関係"),
    ("関係性・接点", "特筆すべき事項"),
]

PROJECT_SHEET_ITEMS: list[tuple[str, str]] = [
    ("基本情報", "納入先"),
    ("基本情報", "納入住所"),
    ("基本情報", "床面積"),
    ("基本情報", "人員"),
    ("基本情報", "工期"),
    ("基本情報", "種別"),
    ("基本情報", "予算"),
    ("基本情報", "什器内容"),
    ("物件の背景・目的", "移転・新築・改装理由"),
    ("物件の背景・目的", "プロジェクトチームの構成"),
    ("物件の背景・目的", "顧客データホルダー"),
    ("物件の背景・目的", "注文者"),
    ("物件の背景・目的", "キーパーソン"),
    ("物件の背景・目的", "VIP・役員"),
    ("物件の背景・目的", "物件における決定ポイント"),
    ("物件の背景・目的", "決定方法"),
    ("顧客の課題と提案", "顧客の課題・ニーズ"),
    ("顧客の課題と提案", "提案のコア"),
    ("顧客の課題と提案", "顧客の重視ポイント"),
    ("顧客の課題と提案", "必要スペース"),
    ("顧客の課題と提案", "現在のオフィス課題"),
    ("顧客の課題と提案", "働き方の変化"),
    ("競合・他プレイヤー", "PM会社"),
    ("競合・他プレイヤー", "デザイン会社"),
    ("競合・他プレイヤー", "その他プレイヤー"),
    ("競合・他プレイヤー", "競合の動き"),
    ("競合・他プレイヤー", "競合の強み"),
    ("競合・他プレイヤー", "当社の強み"),
    ("競合・他プレイヤー", "当社の弱み"),
    ("過去取引・案件サマリ", "過去の取引履歴"),
    ("過去取引・案件サマリ", "シェア"),
    ("過去取引・案件サマリ", "人脈・互恵"),
    ("過去取引・案件サマリ", "クレーム"),
    ("過去取引・案件サマリ", "案件における活動サマリ"),
    ("過去取引・案件サマリ", "次回アクション"),
]


def build_sheet_output_from_labels(label_values: dict[str, str]) -> dict:
    """項目ラベル→値の辞書から、create_proposal_excelが期待するsheet_output形式に変換する。

    [PROPOSAL_EXTRACTED] ブロックのパース結果をExcel出力形式に変換するために使用する。
    すべての定義済み項目を行として出力し、値があれば「明記」、なければ「未記載」とする。
    """
    def _make_item(category: str, name: str) -> dict:
        value = label_values.get(name, "")
        if value:
            return {
                "category": category,
                "name": name,
                "value": value,
                "status": "明記",
                "evidence": "会話から抽出済み",
                "confidence": "高",
            }
        return {
            "category": category,
            "name": name,
            "value": "",
            "status": "未記載",
            "evidence": "",
            "confidence": "",
        }

    customer_sheet = [_make_item(cat, name) for cat, name in CUSTOMER_SHEET_ITEMS]
    project_sheet  = [_make_item(cat, name) for cat, name in PROJECT_SHEET_ITEMS]

    return {"customer_sheet": customer_sheet, "project_sheet": project_sheet}


# ===========================================================================
# パイプライン本体
# ===========================================================================

def run_extraction_pipeline(
    meeting_notes: str,
    output_dir: str | None = None,
) -> dict:
    """3段階抽出パイプラインを実行する。

    Args:
        meeting_notes: 議事録・会話履歴などの生テキスト。
        output_dir: アーティファクトの保存先ディレクトリ（省略時は保存しない）。

    Returns:
        {
            "facts": list[dict],
            "sheet_output": {"customer_sheet": [...], "project_sheet": [...]},
            "review": dict,
            "review_md": str,
        }
    """
    slog(
        "proposal:extract:pipeline:start",
        {"input_len": len(meeting_notes), "output_dir": output_dir},
    )

    # Stage 1: 事実抽出
    facts: list[dict] = []
    try:
        facts = _stage1_extract_facts(meeting_notes, output_dir)
    except Exception as e:
        slog("proposal:extract:pipeline:stage1-error", "continuing", repr(e))

    # Stage 2: シート分類（Stage 1 が失敗しても続行）
    sheet_output: dict = {"customer_sheet": [], "project_sheet": []}
    try:
        sheet_output = _stage2_classify_to_sheets(facts, output_dir)
    except Exception as e:
        slog("proposal:extract:pipeline:stage2-error", "continuing", repr(e))

    # Stage 3: レビュー（Stage 2 が失敗しても続行）
    review: dict = {
        "issues": [],
        "warnings": [],
        "human_review_needed": [],
        "overall_quality": "低",
        "summary": "パイプラインの実行中にエラーが発生しました。",
    }
    review_md = _build_review_markdown(review)
    try:
        review, review_md = _stage3_review(facts, sheet_output, output_dir)
    except Exception as e:
        slog("proposal:extract:pipeline:stage3-error", "continuing", repr(e))

    slog("proposal:extract:pipeline:complete")

    return {
        "facts": facts,
        "sheet_output": sheet_output,
        "review": review,
        "review_md": review_md,
    }
