"""英語文書翻訳・サマリ"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 20

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='finance_translation',
    name='英語文書翻訳・サマリ',
    description='財務関連の英文資料を、会計用語の正確性を保ちながら翻訳・要約します',
    input_placeholder='翻訳したい財務関連の英文資料を入力してください',
    example_prompts=[
        '海外子会社から届いた四半期決算レポート（英文）を翻訳してください。主要な業績指標と前年比の増減を重点的にお願いします。',
        'グローバルオフィス家具市場の英文調査レポートの要約を作成してください。市場規模、成長率、主要プレーヤーの動向を中心に。',
        '海外サプライヤーとの取引契約書（英文）の支払い条件に関する条項を翻訳してください。Payment Terms、Penalty Clauseの部分です。',
    ],
    recommended_files='翻訳対象の英文資料（.txt, .docx, .pdf, .xlsx）',
    tips='全文翻訳/要約翻訳/翻訳+要約のいずれかを指定できます。IFRS用語と日本基準用語の両方を併記して翻訳します。',
    prompt_template=_PROMPT,
)
