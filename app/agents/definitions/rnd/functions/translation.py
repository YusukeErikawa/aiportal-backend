"""技術資料翻訳"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 30

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='rnd_translation',
    name='技術資料翻訳',
    description='英日/日英の技術ドキュメントを、専門用語の正確性を保ちながら翻訳します',
    input_placeholder='翻訳したい技術資料を入力してください',
    example_prompts=[
        '以下のBIFMA規格の抜粋を日本語に翻訳してください。\n\nBIFMA X5.1-2017 Section 5.3: Backrest Strength Test - Apply a force of 267N...',
        'この試験報告書の要約部分を英語に翻訳してください。海外のサプライヤーに共有します。\n\n「本試験は、タスクチェアの背もたれ強度をJIS S 1010に基づき評価したものである。試験荷重780Nにおいて...」',
        '海外メーカーから届いた新素材の技術データシートを翻訳してください。化学組成と物性値の表も含めて正確に翻訳をお願いします。',
    ],
    recommended_files='翻訳対象の技術資料（.txt, .docx, .pdf）、用語集、過去の翻訳事例',
    tips='翻訳方向（英→日/日→英）と文体（である調/です・ます調）を指定できます。専門用語の訳語に指定がある場合は合わせてお知らせください。',
    prompt_template=_PROMPT,
)
