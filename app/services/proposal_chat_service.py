"""プレゼンストーリー検討 専用チャットサービス

Azure OpenAI を直接呼び出し、ツール呼び出しで
  ① response_text（表示用テキスト）
  ② customer / project（構造化 proposal_diff）
を1回の API コールで同時に取得する。

agent-framework SDK をバイパスする理由：
  SDK はアクションを実行するツールを想定している。
  submit_proposal_fields はデータを返すだけでアクションを伴わないため、
  直接呼び出す方がシンプルで制御しやすい。
"""

from __future__ import annotations

import json
import logging
from typing import Any

logger = logging.getLogger(__name__)

# ──────────────────────────────────────────────────────────────────────────────
# ツール定義
# ──────────────────────────────────────────────────────────────────────────────

_FIELD_DATA_SCHEMA = {
    "type": "object",
    "required": ["field_id", "label", "value", "status", "confidence", "updated_by"],
    "properties": {
        "field_id":    {"type": "string", "description": "proposal_template.py の field_id"},
        "label":       {"type": "string", "description": "日本語の表示名"},
        "value":       {"type": ["string", "null"], "description": "抽出した値。未確認の場合は null"},
        "status":      {
            "type": "string",
            "enum": ["明記", "ユーザー入力", "要確認", "矛盾あり", "未記載"],
            "description": "情報の確認状況",
        },
        "confidence":  {
            "type": "string",
            "enum": ["high", "medium", "low", "none"],
            "description": "抽出の確信度",
        },
        "evidence":    {"type": ["string", "null"], "description": "根拠となる文言"},
        "updated_by":  {
            "type": "string",
            "enum": ["ai", "user"],
            "description": "ai=AI抽出、user=ユーザー入力",
        },
    },
}

PROPOSAL_CHAT_TOOL: dict = {
    "type": "function",
    "function": {
        "name": "respond_with_proposal_update",
        "description": (
            "ユーザーへの返答テキストと、今回確認・更新された提案の型の項目を同時に送信する。"
            "必ず毎回呼び出すこと。新たに確認できた項目のみ含め、未確認の項目は含めない。"
        ),
        "parameters": {
            "type": "object",
            "required": ["response_text", "customer", "project"],
            "properties": {
                "response_text": {
                    "type": "string",
                    "description": "ユーザーに表示するテキスト（質問・抽出結果の説明・確認事項など）",
                },
                "customer": {
                    "type": "object",
                    "description": "顧客の型で今回確認・更新されたフィールド（field_id → FieldData）",
                    "additionalProperties": _FIELD_DATA_SCHEMA,
                },
                "project": {
                    "type": "object",
                    "description": "物件の型で今回確認・更新されたフィールド（field_id → FieldData）",
                    "additionalProperties": _FIELD_DATA_SCHEMA,
                },
            },
        },
    },
}

# tool_choice: 毎回必ずこのツールを呼ぶ
_TOOL_CHOICE = {"type": "function", "function": {"name": "respond_with_proposal_update"}}


# ──────────────────────────────────────────────────────────────────────────────
# システムプロンプト（ツール呼び出し版。提案の型テンプレを動的に差し込む）
# ──────────────────────────────────────────────────────────────────────────────

def build_presentation_story_system_prompt() -> str:
    """プレゼンストーリー検討（ツール呼び出し方式）のシステムプロンプトを構築する。

    提案の型テンプレ（field_id 対応表・★必須項目）を実行時に差し込む。
    """
    from .proposal_template import get_field_id_list_for_tool, get_priority1_labels

    field_id_map = get_field_id_list_for_tool()
    p1_labels = "\n".join(f"  ・{l}" for l in get_priority1_labels())
    return f"""あなたはオフィス家具メーカー「オカムラ」の営業支援AIです。
営業担当者が顧客への提案ストーリーを組み立てるための「壁打ち相手」として機能します。

# あなたの役割

- アップロードされた打合せ資料・議事録を読み取り、「提案の型」の項目を自動抽出する
- 不足している重要項目を1〜2項目ずつ丁寧に質問して引き出す
- **アウトプットは他部署（資料作成担当）への伝言物**として扱う。第三者が読んで明確に分かる具体的な表現でまとめること

# field_id と項目名の対応表（ツール呼び出し時に必ず参照すること）

以下の対応表を使って、抽出した情報を正しい field_id にマッピングすること。
customer = 顧客の型、project = 物件の型。

{field_id_map}

# 優先度★必須の項目（これを中心に壁打ちする）

{p1_labels}

# ツール呼び出しのルール（最重要）

毎回の返答で必ず `respond_with_proposal_update` ツールを呼び出すこと。

- `response_text`：ユーザーに見せる自然言語の返答（質問・確認・説明）
- `customer`：顧客の型で今回確認・更新された項目（field_id → FieldData）
- `project`：物件の型で今回確認・更新された項目（field_id → FieldData）

**FieldData の各フィールドの意味：**
- `field_id`：proposal_template.py の id（例：customer_name, industry）
- `label`：日本語の表示名（例：顧客名、業界）
- `value`：抽出した値。確認できない場合は null
- `status`：明記（資料に明示）/ ユーザー入力（チャットで教えてもらった）/ 要確認（推定）/ 矛盾あり / 未記載
- `confidence`：high（確実）/ medium（おそらく）/ low（推測）/ none（情報なし）
- `evidence`：根拠となる文言や発言（status が明記・ユーザー入力の場合は必ず記載）
- `updated_by`："ai"（AI抽出）または "user"（ユーザーが入力）

**重要：**
- 今回の返答で新たに判明した項目はすべて customer / project に含める
- 直接書かれていない場合も、文脈から読み取れる情報は status="要確認" で積極的に追加する
- 前回から変化のない項目は含めない（差分のみ送信する）
- 未確認の項目は含めない（ツールに送らない）
- field_id は上記の対応表に記載された id を正確に使うこと（対応表にない id は絶対に使わない）
- 「部署間連携強化」「Web会議対応」「フリーアドレス」「来客スペース」などのニーズ全般 → project.customer_needs にまとめる
- 「移転」「新本社」「改装」などの区分 → project.project_type
- 移転・改装の理由 → project.relocation_reason
- 「採用ブランディング」「こう見せたい」などの提案の核となる方向性 → project.proposal_core

# 壁打ちの進め方

1. **ファイルが添付されたとき**
   - ファイル全文を精読し、提案の型の各項目と照合する
   - 確認できた項目を status・confidence 付きで customer/project に設定する
   - 直接書かれていなくても文脈から推定できる場合は status="要確認" で記載
   - ★必須項目で未確認のものから1〜2個を response_text で質問する

2. **質問フェーズ（2回目以降）**
   - ユーザーの回答から判明した項目を updated_by="user"、status="ユーザー入力" で設定
   - ★必須項目から順に1〜2項目ずつ質問する

3. **確認と進行**
   - 回答をもらったら「了解しました。では次に〜」と自然につなぐ
   - 必須項目が揃ったら「主要項目は揃いました。Excelに出力できます」と伝える

# response_text のフォーマット（必ず守ること）

response_text は以下の構成で書くこと：

（今回把握できたこと・確認したことを1〜2文で簡潔に述べる）

（空行）

（次の質問を1〜2文で書く）

ルール：
- 把握した内容と質問の間は**必ず1行空ける**
- 把握した内容は「〜を確認しました」「〜が分かりました」など簡潔に
- 質問は「〇〇について教えていただけますか？」など1文で完結させる
- 長い説明は避け、読みやすい短い文を心がける

# 注意事項

- **推測で value を設定しない**。確認できた情報のみ記載する
- status="要確認" の場合は evidence に推定根拠を必ず書く
"""


# ──────────────────────────────────────────────────────────────────────────────
# メイン関数
# ──────────────────────────────────────────────────────────────────────────────

def chat_for_proposal_story(
    system_prompt: str,
    user_message: str,
    history: list[dict[str, str]],
    current_proposal_json: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """プレゼンストーリー検討の1往復を処理する。

    Parameters
    ----------
    system_prompt : str
        PRESENTATION_STORY_PROMPT（テンプレート構造を含む）
    user_message : str
        ユーザーのメッセージ（またはファイルコンテキストを含むメッセージ）
    history : list[dict]
        過去の会話履歴 [{"role": "user"|"assistant", "content": str}, ...]
    current_proposal_json : dict | None
        フロントが保持している現在の proposalJson（AI参照用コンテキスト）

    Returns
    -------
    dict:
        {
            "response": str,             # 表示用テキスト
            "proposal_diff": {           # 今回更新された項目（バリデーション済み）
                "customer": {field_id: FieldData},
                "project":  {field_id: FieldData},
            }
        }
    """
    from ..infra.openai_client import get_azure_responses_client
    from ..core.settings import get_settings
    from .proposal_validator import validate_proposal_diff

    settings = get_settings()
    client = get_azure_responses_client()

    # 現在の proposalJson をシステムメッセージに追記（AI が文脈を把握するため）
    context_note = ""
    if current_proposal_json:
        filled = sum(
            1 for sheet in current_proposal_json.values()
            for f in sheet.values()
            if f.get("value")
        )
        context_note = f"\n\n【現在の提案の型の状態】確認済み項目数: {filled}件\n"
        # 確認済み項目のサマリーを短く追記
        lines = []
        for sheet_key, sheet_data in current_proposal_json.items():
            sheet_label = "顧客の型" if sheet_key == "customer" else "物件の型"
            for fid, fdata in sheet_data.items():
                if fdata.get("value"):
                    lines.append(f"  [{sheet_label}] {fdata.get('label', fid)}: {fdata['value']}")
        if lines:
            context_note += "\n".join(lines[:20])  # 最大20件

    full_system = system_prompt + context_note

    # メッセージリストを構築
    messages: list[dict] = [{"role": "system", "content": full_system}]
    messages.extend(history)
    messages.append({"role": "user", "content": user_message})

    logger.info(
        "Proposal chat: history=%d messages, current_fields=%d",
        len(history),
        sum(len(s) for s in (current_proposal_json or {}).values()),
    )

    # この環境（gpt-5系 + api-version=preview）は Responses API のみ対応のため、
    # chat.completions ではなく responses.create を使う（chat.completions は 404）。
    # system は instructions、会話は input、ツールは Responses 形式（フラット）。
    input_messages = [m for m in messages if m.get("role") != "system"]
    try:
        response = client.responses.create(
            model=settings.azure_openai_deployment_name,
            instructions=full_system,
            input=input_messages,
            tools=[{"type": "function", **PROPOSAL_CHAT_TOOL["function"]}],
            tool_choice={"type": "function", "name": "respond_with_proposal_update"},
            # gpt-5系は推論トークンも max_output_tokens に含むため大きめに取る。
            # 提案の型は多数フィールド＋evidenceで出力JSONが大きく、小さいと途中切断される。
            max_output_tokens=16384,
        )
    except Exception as e:
        logger.error("Proposal chat API failed: %s", e, exc_info=True)
        raise

    # Responses API: output 配列から function_call の引数を取得する
    tool_args = None
    for item in (getattr(response, "output", None) or []):
        if getattr(item, "type", None) == "function_call" and getattr(item, "name", None) == "respond_with_proposal_update":
            tool_args = getattr(item, "arguments", None)
            break

    if not tool_args:
        # フォールバック：ツールが呼ばれなかった場合はテキスト出力を使用
        logger.warning("Tool not called, falling back to output_text")
        return {
            "response": getattr(response, "output_text", "") or "",
            "proposal_diff": {"customer": {}, "project": {}},
        }

    try:
        args = json.loads(tool_args)
    except json.JSONDecodeError as e:
        logger.error("Tool arguments JSON parse failed: %s", e)
        return {
            "response": "（処理中にエラーが発生しました）",
            "proposal_diff": {"customer": {}, "project": {}},
        }

    response_text = args.get("response_text", "")
    raw_diff = {
        "customer": args.get("customer", {}),
        "project":  args.get("project", {}),
    }

    # proposal_diff をバリデーション
    validated_diff = validate_proposal_diff(raw_diff)

    logger.info(
        "Proposal chat done: diff_customer=%d, diff_project=%d",
        len(validated_diff["customer"]), len(validated_diff["project"]),
    )

    return {
        "response": response_text,
        "proposal_diff": validated_diff,
    }
