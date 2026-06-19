"""ニュースレターの作成"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 30

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='pr_newsletter',
    name='ニュースレターの作成',
    description='社内外向けのニュースレターを作成します',
    input_placeholder='ニュースレターのテーマや盛り込みたいトピックを入力してください',
    example_prompts=[
        '顧客向けの月次ニュースレターを作成してください。今月のトピックは新製品発売と展示会出展レポートです。',
        '社内向けニュースレターで、サステナビリティ活動の進捗と社員表彰を紹介したいです。',
        '設計事務所・インテリアデザイナー向けのニュースレター。新作家具コレクションと納入事例を掲載したいです。',
    ],
    recommended_files='掲載トピックの素材（記事原稿、写真、データ）',
    tips='対象読者（社内/顧客/パートナー）と配信頻度、文量の目安（A4何枚相当か）を伝えてください。',
    prompt_template=_PROMPT,
)
