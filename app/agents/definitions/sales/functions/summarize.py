"""文章要約"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 10

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='sales_summarize',
    name='文章要約',
    description='長い文章やファイルを、ポイントを絞って読みやすく要約します',
    input_placeholder='要約したいファイルを添付するか、文章を貼り付けてください',
    example_prompts=[
        '上司への報告用に、添付の議事録を300字程度で要約してください。決定事項とToDoを中心にまとめてほしいです。',
        'クライアントへの提案資料に使いたいので、この調査レポートの数値・データと主要な結論を箇条書きで要約してください。',
        '社内共有用に、このプロジェクト資料のリスクとスケジュールを重点的に、文章形式で要約してください。',
    ],
    recommended_files='議事録、レポート、製品カタログ、調査資料（.txt, .docx, .pdf）',
    tips='要約の目的（報告用/共有用/判断用）や文字数の目安を指定すると、より適切な粒度で要約されます。',
    prompt_template=_PROMPT,
)
