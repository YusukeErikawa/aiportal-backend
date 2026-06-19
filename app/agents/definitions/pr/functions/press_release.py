"""プレスリリースのアイデア出し"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 10

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='pr_press_release',
    name='プレスリリースのアイデア出し',
    description='プレスリリースのテーマ・構成案を作成します',
    input_placeholder='プレスリリースのテーマや素材情報を入力してください',
    example_prompts=[
        '新製品のエルゴノミクスチェアの発売についてプレスリリースを作りたいです。独自の腰部サポート機構が特徴です。',
        'オフィスリニューアル事例（IT企業・300名規模）をプレスリリースにしたいです。ABW導入で生産性が15%向上した事例です。',
        'サステナビリティへの取り組み（リサイクル率90%達成）を発表したいのですが、構成案を提案してください。',
    ],
    recommended_files='製品資料、事例データ、プレスリリースの過去実績',
    tips='伝えたいニュースの核心と配信先メディア（業界紙/一般紙/Web等）を伝えると、訴求角度が最適化されます。',
    prompt_template=_PROMPT,
)
