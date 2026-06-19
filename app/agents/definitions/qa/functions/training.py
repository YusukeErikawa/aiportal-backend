"""品質トレーニング資料"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 30

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='qa_training',
    name='品質トレーニング資料',
    description='品質教育・研修用の資料を作成します。対象者のレベルに応じた内容で、事例ベースの学習と確認テストを含みます。',
    input_placeholder='研修テーマ、対象者、所要時間を入力してください',
    example_prompts=[
        '新入社員向けに品質管理の基礎研修資料を作成してください。QC7つ道具の概要、2時間の研修想定です。',
        '中堅検査員向けに、外観検査のスキルアップ研修資料を作成してください。官能検査の精度向上がテーマです。',
        '管理職向けにISO 9001内部監査員養成研修の資料を作成してください。1日研修で、演習問題つき。',
    ],
    recommended_files='過去の研修資料、品質マニュアル、検査手順書、不良事例写真',
    tips='対象者のレベル（新人/中堅/管理職）と研修時間を明記すると、適切な深度の資料が作成されます。',
    prompt_template=_PROMPT,
)
