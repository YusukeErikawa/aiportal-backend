"""社会貢献活動の企画"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 20

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='sus_csr_plan',
    name='社会貢献活動の企画',
    description='SDGsと紐付けたCSR・社会貢献活動の企画を立案します',
    input_placeholder='CSR活動のテーマや方向性を入力してください',
    example_prompts=[
        '工場の端材を活用した地域の子ども向け木工教室を企画したいです。',
        'オフィス家具のリユース事業をCSR活動として立ち上げたいのですが、どう企画すればよいですか？',
        'SDGsゴール12（つくる責任 つかう責任）に貢献する活動を3案提案してください。',
    ],
    recommended_files='既存CSR活動の実績、予算情報、関連する社内リソース情報',
    tips='活動の規模感（予算・人員）、対象地域、連携したい外部団体などがあれば記載してください。',
    prompt_template=_PROMPT,
)
