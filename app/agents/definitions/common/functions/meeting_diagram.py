"""打ち合わせ図解"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 10

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='common_meeting_diagram',
    name='打ち合わせ図解',
    description='議事録から打ち合わせ内容を図解画像として生成します',
    input_placeholder='議事録・打ち合わせメモを入力してください',
    example_prompts=[
        '新製品企画の打ち合わせ議事録を図解してください。',
        '先週のチームミーティングの内容を整理した図を作ってください。',
        'この議事録の意思決定プロセスをフローチャートにしてください。',
    ],
    recommended_files='議事録（.txt, .docx, .pdf）、打ち合わせメモ',
    tips='議事録の性質（ブレスト/意思決定/スケジュール調整など）に応じて、最適な図解スタイル（ホワイトボード風/フローチャート/マインドマップなど）を自動判定します。',
    prompt_template=_PROMPT,
)
