"""法務FAQ作成"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 20

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='legal_faq',
    name='法務FAQ作成',
    description='社内向けの法務関連よくある質問と回答集を作成します',
    input_placeholder='FAQ作成のテーマやカテゴリを入力してください',
    example_prompts=[
        '営業部門向けにNDA締結の手続きに関するFAQを作成してください。',
        '新入社員向けにコンプライアンスの基本ルール（贈答品・接待の基準、SNS利用等）のFAQを作ってください。',
        '下請法に関して、購買部門からよく聞かれる質問をQ&A形式でまとめてください。',
    ],
    recommended_files='関連する社内規程、過去の問い合わせ履歴',
    tips='対象部門と想定される質問レベル（基礎/実務/応用）を指定すると、読者に合った内容になります。',
    prompt_template=_PROMPT,
)
