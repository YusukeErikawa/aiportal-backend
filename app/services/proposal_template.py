"""提案の型 テンプレート定義

ここを変更するだけでプロンプト・壁打ち・Excel出力の項目が一括変更されます。

priority:
  1 = 必須（壁打ちで最優先に埋める）
  2 = 重要（埋めることを推奨）
  3 = 参考（余裕があれば）

type:
  text     = 自由記述（デフォルト）
  checklist = 選択肢から複数選択
"""

from __future__ import annotations

# ──────────────────────────────────────────────────────────────────────────────
# テンプレート本体
# ──────────────────────────────────────────────────────────────────────────────

# ──────────────────────────────────────────────────────────────────────────────
# 共通ヘッダー情報（顧客の型・物件の型の両方の先頭に同じ内容で設置）
# ──────────────────────────────────────────────────────────────────────────────

COMMON_HEADER_FIELDS: list[dict] = [
    {"id": "project_name",        "label": "物件名",              "priority": 1},
    {"id": "customer_name",       "label": "顧客",               "priority": 1},
    {"id": "address",             "label": "住所",               "priority": 2},
    {"id": "distribution_route",  "label": "商流",               "priority": 2},
    {"id": "branch_rank",         "label": "支店ランク/ポジション", "priority": 2},
    {"id": "parent_company",      "label": "親会社",             "priority": 2},
    {"id": "contact_person",      "label": "担当者",             "priority": 1},
    {"id": "distribution_reason", "label": "商流採用理由",        "priority": 2},
    {"id": "branch",              "label": "支店",               "priority": 2},
    # 更新日は Excel 出力時に自動セットするため AI 抽出・バリデーション対象外
]


PROPOSAL_TEMPLATE: dict = {

    # ─── 顧客の型シート ───────────────────────────────────
    "customer": {
        "sheet_name": "顧客の型",
        "header_fields": COMMON_HEADER_FIELDS,
        "sections": [
            {
                "id": "basic_info",
                "name": "基本情報",
                "fields": [
                    {"id": "industry",              "label": "業界",                          "priority": 1},
                    {"id": "industry_position",     "label": "業界内ポジション",              "priority": 1},
                    {"id": "philosophy",            "label": "パーパス/理念",                 "priority": 2},
                    {"id": "mid_term_keywords",     "label": "中期経営計画などからのキーワード", "priority": 2},
                    {"id": "ceo_name",              "label": "代表取締役社長",                "priority": 2},
                    {"id": "ceo_career",            "label": "代表取締役社長 経歴",           "priority": 3},
                    {"id": "ceo_university",        "label": "代表取締役社長 大学",           "priority": 3},
                    {"id": "ceo_other",             "label": "代表取締役社長 その他",         "priority": 3},
                    {"id": "exec_director_name",    "label": "代表取締役専務",                "priority": 3},
                    {"id": "exec_director_career",  "label": "代表取締役専務 経歴",           "priority": 3},
                    {"id": "exec_director_univ",    "label": "代表取締役専務 大学",           "priority": 3},
                    {"id": "exec_director_other",   "label": "代表取締役専務 その他",         "priority": 3},
                    {"id": "competitor_companies",  "label": "顧客の競合会社",               "priority": 2},
                    {"id": "our_vs_competitors",    "label": "競合会社への当社の主な実績",    "priority": 2},
                    {"id": "business_conditions",   "label": "業績状況（景気）",             "priority": 2},
                ],
            },
            {
                "id": "contact_info",
                "name": "客先担当窓口",
                "fields": [
                    {"id": "responsible_executive",  "label": "担当役員",              "priority": 1},
                    {"id": "key_person",             "label": "実務キーマン",          "priority": 1},
                    {"id": "decision_making_style",  "label": "意思決定方法（傾向）",  "priority": 1},
                ],
            },
            {
                "id": "past_transactions",
                "name": "過去の取引情報",
                "fields": [
                    {"id": "recent_5yr_track",  "label": "直近5年間の実績", "priority": 2},
                    {"id": "past_complaints",   "label": "過去のクレーム",  "priority": 2},
                ],
            },
            {
                "id": "office_situation",
                "name": "現状のオフィスの状況/働き方の状況",
                "fields": [
                    {"id": "floor_plan_available", "label": "現状図・写真など入手できているか", "priority": 2},
                ],
            },
            {
                "id": "customer_issues",
                "name": "顧客の課題（仮説）",
                "fields": [
                    {"id": "predicted_issues",    "label": "予測される顧客の課題",          "priority": 1},
                    {"id": "customer_priorities", "label": "顧客は何を重要視するか（優先順位）", "priority": 1},
                ],
            },
            {
                "id": "competitor_trends",
                "name": "競合の動向",
                "fields": [
                    {"id": "competitor_share",          "label": "競合のシェア",           "priority": 2},
                    {"id": "competitor_products",       "label": "主な採用アイテム/サービス", "priority": 2},
                    {"id": "competitor_adopt_reason",   "label": "競合採用理由",           "priority": 2},
                ],
            },
            {
                "id": "other_players_customer",
                "name": "他プレイヤーの動向（PM会社/デザイン会社など）",
                "fields": [
                    {"id": "other_player_company",  "label": "会社名",  "priority": 2},
                    {"id": "other_player_contact",  "label": "担当者",  "priority": 3},
                    {"id": "other_player_reason",   "label": "採用理由", "priority": 3},
                ],
            },
            {
                "id": "network_promotion",
                "name": "その他人脈・互恵・他部門の促進状況",
                "fields": [
                    {"id": "promotion_status", "label": "促進状況", "priority": 3},
                ],
            },
            {
                "id": "other_concerns",
                "name": "その他懸念事項",
                "fields": [
                    {"id": "key_stakeholders",    "label": "特筆すべき主要株主・仕入先・販売先",    "priority": 3},
                    {"id": "office_renewal_info", "label": "賃貸オフィス更新時期・坪数・人数・出社率", "priority": 2},
                ],
            },
            {
                "id": "touch_points",
                "name": "接点（打ち手）",
                "type": "checklist",
                "fields": [
                    {"id": "recommended_touch_points", "label": "推奨する接点・打ち手", "priority": 2},
                ],
                "options": [
                    "ナレッジワーク", "エビデンス白書", "トレンド事例", "Office KIT", "その他フッキング",
                    "WeLabo", "CO-DOラボ", "CO-Rizラボ", "CO-ENラボ", "その他ラボ",
                    "Point0", "Terminal0",
                    "GコートSR", "事業所案内", "納入先案内", "スペースシミュレーター",
                    "グランドフェア", "グランドフェアVIP", "Work summit", "各種セミナー", "その他イベント",
                    "グランドコンサート", "役員表敬訪問", "支店長訪問", "会食（役員）", "会食（担当窓口）",
                    "デマンドセンター", "インサイドセールス", "保守契約メニュー", "WORK MILL",
                    "互恵窓口連携", "協業",
                ],
            },
        ],
    },

    # ─── 物件の型シート ───────────────────────────────────
    "property": {
        "sheet_name": "物件の型",
        "header_fields": COMMON_HEADER_FIELDS,
        "sections": [
            {
                "id": "basic_info",
                "name": "基本情報",
                "fields": [
                    {"id": "delivery_destination",    "label": "納入先",              "priority": 1},
                    {"id": "construction_company",    "label": "建設会社",            "priority": 2},
                    {"id": "delivery_address",        "label": "納入住所",            "priority": 2},
                    {"id": "floor_area",              "label": "床面積",              "priority": 2},
                    {"id": "headcount",               "label": "人員",               "priority": 2},
                    {"id": "construction_period",     "label": "工期",               "priority": 1},
                    {"id": "project_type",            "label": "種別（移転/新築/改装）", "priority": 1},
                    {"id": "total_requirement",       "label": "引合内容（総需要）",  "priority": 2},
                    {"id": "breakdown_furniture",     "label": "内訳：什器",          "priority": 2},
                    {"id": "breakdown_partition",     "label": "内訳：間仕切",        "priority": 2},
                    {"id": "breakdown_interior",      "label": "内訳：内装",          "priority": 2},
                    {"id": "breakdown_custom_furn",   "label": "内訳：造作家具",      "priority": 2},
                    {"id": "breakdown_ict",           "label": "内訳：ICT",           "priority": 2},
                    {"id": "breakdown_sk_pm",         "label": "内訳：SK/PM",         "priority": 2},
                ],
            },
            {
                "id": "decision_points",
                "name": "物件における決定のポイント",
                "fields": [
                    {"id": "decision_priority", "label": "決定要因の優先順位",           "priority": 1},
                    {"id": "decision_method",   "label": "決定の方法（トップダウン/投票制等）", "priority": 1},
                ],
            },
            {
                "id": "stakeholders",
                "name": "顧客ステークホルダーの整理",
                "fields": [
                    {"id": "decision_maker",         "label": "決定者",                     "priority": 1},
                    {"id": "decision_maker_status",  "label": "決定者の接点と促進状況",     "priority": 1},
                    {"id": "key_person",             "label": "キーパーソン",               "priority": 1},
                    {"id": "key_person_status",      "label": "キーパーソンの接点と促進状況", "priority": 1},
                    {"id": "vip_executive",          "label": "VIP/役員",                  "priority": 2},
                    {"id": "vip_status",             "label": "VIP/役員の接点と促進状況",   "priority": 2},
                ],
            },
            {
                "id": "background_purpose",
                "name": "物件の背景/目的",
                "fields": [
                    {"id": "relocation_reason", "label": "移転（新築・改装）理由",   "priority": 1},
                    {"id": "project_team",      "label": "プロジェクトチームの構成", "priority": 2},
                ],
            },
            {
                "id": "needs_and_core",
                "name": "顧客の課題(ニーズ)と提案のコア",
                "fields": [
                    {"id": "customer_needs", "label": "顧客の課題(ニーズ)", "priority": 1},
                    {"id": "proposal_core",  "label": "提案のコア",         "priority": 1},
                ],
            },
            {
                "id": "other_players",
                "name": "他プレイヤーの情報",
                "fields": [
                    {"id": "pm_company",     "label": "PM会社",    "priority": 2},
                    {"id": "design_company", "label": "デザイン会社", "priority": 2},
                ],
            },
            {
                "id": "competitor_moves",
                "name": "競合の動き",
                "fields": [
                    {"id": "competitor_strengths", "label": "物件における競合の強み", "priority": 2},
                ],
            },
            {
                "id": "expectations",
                "name": "当社への期待",
                "fields": [
                    {"id": "our_strengths",  "label": "物件における当社の強み", "priority": 1},
                    {"id": "our_weaknesses", "label": "物件における当社の弱み", "priority": 2},
                ],
            },
            {
                "id": "past_transactions",
                "name": "過去の取引履歴",
                "fields": [
                    {"id": "our_share",         "label": "当社のシェア",          "priority": 2},
                    {"id": "personal_network",  "label": "人脈・互恵",           "priority": 2},
                    {"id": "complaints",        "label": "クレーム",             "priority": 2},
                ],
            },
            {
                "id": "activity_summary_section",
                "name": "物件における活動実績サマリ",
                "fields": [
                    {"id": "activity_summary",  "label": "過去の活動実績", "priority": 2},
                ],
            },
            {
                "id": "others",
                "name": "その他",
                "fields": [
                    {"id": "others",  "label": "その他", "priority": 3},
                ],
            },
        ],
    },
}


# ──────────────────────────────────────────────────────────────────────────────
# ユーティリティ
# ──────────────────────────────────────────────────────────────────────────────

def get_template_as_prompt_text() -> str:
    """AIのシステムプロンプトに埋め込む構造テキストを生成する。"""
    lines: list[str] = []
    for sheet in PROPOSAL_TEMPLATE.values():
        lines.append(f"\n【{sheet['sheet_name']}】")

        # ヘッダー項目
        lines.append("＜ヘッダー＞")
        for f in sheet.get("header_fields", []):
            mark = "★必須" if f["priority"] == 1 else ("☆重要" if f["priority"] == 2 else "")
            lines.append(f"  ・{f['label']}" + (f"（{mark}）" if mark else ""))

        # セクション
        for section in sheet.get("sections", []):
            lines.append(f"＜{section['name']}＞")
            for f in section.get("fields", []):
                mark = "★必須" if f["priority"] == 1 else ("☆重要" if f["priority"] == 2 else "")
                lines.append(f"  ・{f['label']}" + (f"（{mark}）" if mark else ""))

    return "\n".join(lines)


def get_field_id_mapping_text() -> str:
    """抽出プロンプト用：フィールドIDと日本語ラベルの対応表テキストを生成する。"""
    lines: list[str] = []
    for sheet_key, sheet in PROPOSAL_TEMPLATE.items():
        lines.append(f"\n# {sheet['sheet_name']}（sheet_key: {sheet_key}）")
        for f in sheet.get("header_fields", []):
            lines.append(f'  "{sheet_key}.{f["id"]}": "{f["label"]}"')
        for section in sheet.get("sections", []):
            for f in section.get("fields", []):
                lines.append(f'  "{sheet_key}.{f["id"]}": "{f["label"]}"')
    return "\n".join(lines)


def get_field_id_list_for_tool() -> str:
    """ツール呼び出し用：シート別に field_id（接頭辞なし）とラベルの対応を生成する。

    field_id は接頭辞なしの素の id（例: customer_name）。
    顧客の型 / 物件の型 の見出しで区切る。
    """
    lines: list[str] = []
    for sheet_key, sheet in PROPOSAL_TEMPLATE.items():
        # テンプレートのキー property は内部キー project として表示する
        header = "## customer（顧客の型）" if sheet_key == "customer" else "## project（物件の型）"
        lines.append(f"\n{header}")
        for f in sheet.get("header_fields", []):
            lines.append(f'  {f["id"]} = {f["label"]}')
        for section in sheet.get("sections", []):
            for f in section.get("fields", []):
                lines.append(f'  {f["id"]} = {f["label"]}（{section["name"]}）')
    return "\n".join(lines)


# テンプレートのキー（customer/property）→ 内部キー（customer/project）の対応
_TEMPLATE_KEY_TO_INTERNAL = {"customer": "customer", "property": "project"}


def get_excel_row_definitions() -> dict[str, list[dict]]:
    """Excel出力の行定義を PROPOSAL_TEMPLATE から生成する（単一の正）。

    ヘッダー項目はセクション「基本情報」に含める。
    テンプレートのキー property は内部キー project に変換する。

    Returns
    -------
    {
        "customer": [{"category": 大項目, "field_id": id, "label": ラベル}, ...],
        "project":  [...],
    }
    """
    result: dict[str, list[dict]] = {"customer": [], "project": []}

    for sheet_key, sheet in PROPOSAL_TEMPLATE.items():
        internal_key = _TEMPLATE_KEY_TO_INTERNAL.get(sheet_key)
        if internal_key is None:
            continue
        rows = result[internal_key]

        # ヘッダー項目は「基本情報」カテゴリにまとめる
        for f in sheet.get("header_fields", []):
            rows.append({"category": "基本情報", "field_id": f["id"], "label": f["label"]})

        # セクションごとの項目（セクション名を大項目とする）
        for section in sheet.get("sections", []):
            category = section["name"]
            for f in section.get("fields", []):
                rows.append({"category": category, "field_id": f["id"], "label": f["label"]})

    return result


def get_priority1_labels() -> list[str]:
    """優先度1（必須）の項目ラベル一覧を返す。"""
    labels: list[str] = []
    for sheet in PROPOSAL_TEMPLATE.values():
        for f in sheet.get("header_fields", []):
            if f["priority"] == 1:
                labels.append(f["label"])
        for section in sheet.get("sections", []):
            for f in section.get("fields", []):
                if f["priority"] == 1:
                    labels.append(f"{section['name']}：{f['label']}")
    return labels
