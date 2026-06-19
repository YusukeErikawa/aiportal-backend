"""メディア対応の準備"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 40

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='pr_media_qa',
    name='メディア対応の準備',
    description='取材対応用の想定Q&Aと回答不可質問リストを作成します',
    input_placeholder='取材テーマや提供する資料の内容を入力してください',
    example_prompts=[
        '新工場の竣工に関して業界紙の取材を受けます。想定Q&Aを準備してください。',
        'サステナビリティレポートの発表に合わせて記者会見を行います。ネガティブな質問も含めた想定Q&Aをお願いします。',
        '社長インタビュー（経済誌）の事前準備として、中期経営計画に関する想定Q&Aを作成してください。',
    ],
    recommended_files='取材テーマの関連資料、プレスリリース原稿、中期経営計画、過去の取材記事',
    tips='取材メディアの種別（業界紙/一般紙/TV/Web）と記者の関心事がわかれば、より的確な想定質問が作成できます。',
    prompt_template=_PROMPT,
)
