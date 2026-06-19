"""専門用語に沿った文書作成"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 10

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='legal_draft',
    name='専門用語に沿った文書作成',
    description='法律専門用語を用いて文書を正確に作成・校正します',
    input_placeholder='校正・作成したい文書を入力してください',
    example_prompts=[
        '取引先との業務委託契約書のドラフトを確認してください。特に免責条項と損害賠償の上限が適切か見てほしいです。',
        'NDA（秘密保持契約）の雛形を作成してください。相互開示型で、有効期間は契約終了後3年を想定しています。',
        '社内の情報セキュリティポリシーを法的観点から校正してください。個人情報保護法への対応が十分か確認したいです。',
    ],
    recommended_files='契約書ドラフト、既存の契約書テンプレート、関連する社内規程（.docx, .pdf, .txt）',
    tips='文書の種類（契約書/規程/通知文等）と、特に確認してほしいポイントを記載すると的確な校正が得られます。',
    prompt_template=_PROMPT,
)
