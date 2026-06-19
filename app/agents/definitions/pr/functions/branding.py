"""企業ブランディング戦略立案"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 50

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='pr_branding',
    name='企業ブランディング戦略立案',
    description='企業ブランド戦略の立案・ポジショニング分析を行います',
    input_placeholder='ブランディングの課題や目的を入力してください',
    example_prompts=[
        '「価格で選ばれる会社」から「デザインと品質で選ばれる会社」にブランドイメージを転換したいです。',
        '競合3社（コクヨ、イトーキ、ウチダ）との差別化を明確にしたいです。当社のブランドポジショニングを分析してください。',
        'リブランディングを検討中です。新しいタグラインとキーメッセージの案を提案してください。',
    ],
    recommended_files='現在のブランドガイドライン、ブランド調査結果、競合分析資料',
    tips='現在のブランドの課題認識と目指すべき姿を具体的に伝えると、より的確な戦略が立案されます。',
    prompt_template=_PROMPT,
)
