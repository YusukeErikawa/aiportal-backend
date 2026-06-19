"""メール添削"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 20

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='sales_email_review',
    name='メール添削',
    description='ビジネスメールを校正し、改善提案を行います',
    input_placeholder='添削したいメール文面を入力してください',
    example_prompts=[
        'お客様へのお詫びメールを添削してください。納期遅延のお詫びです。',
        '初回訪問後のお礼メールを確認してください。次回アポイントの提案も含めています。',
        '見積もり送付のメールをより丁寧な表現に修正してください。',
    ],
    recommended_files='メール下書き（.txt）、過去のやり取り',
    tips='宛先の役職（部長/担当者等）や関係性（新規/既存）を伝えると、適切なトーンで添削されます。',
    prompt_template=_PROMPT,
)
