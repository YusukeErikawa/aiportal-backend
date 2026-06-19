"""環境法規制対応"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 10

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='sus_regulation',
    name='環境法規制対応',
    description='市場・建物・製品の条件に応じた環境法規制リストを作成します',
    input_placeholder='対象となる市場・建物・製品の条件を入力してください',
    example_prompts=[
        '国内市場向けのオフィスチェアで対応すべき環境法規制を教えてください。',
        'EU向けに木製デスクを輸出する場合に確認すべき法規制は何ですか？',
        '新工場を建設予定です。製造施設に関連する環境法規制を整理してください。',
    ],
    recommended_files='製品仕様書、使用材料リスト、輸出先情報',
    tips='対象市場（国内/EU/北米等）、製品カテゴリ、使用素材を具体的に記載すると、より正確な法規制リストが得られます。',
    prompt_template=_PROMPT,
)
