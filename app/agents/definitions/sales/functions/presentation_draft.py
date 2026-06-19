"""プレゼン資料作成"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 40

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='sales_presentation_draft',
    name='プレゼン資料作成',
    description='プレゼン資料のスライド構成と文案を作成します',
    input_placeholder='プレゼンのテーマ・構成を入力してください',
    example_prompts=[
        '新製品紹介のプレゼン資料を作成してください。10枚程度、15分のプレゼン用です。',
        'オフィス環境改善の提案資料。課題→解決策→導入効果の流れで作成してください。',
        '展示会用のショートプレゼン（5分）のスライド構成を作成してください。',
    ],
    recommended_files='製品カタログ、事例資料、お客様の課題リスト',
    tips='スライド枚数と発表時間を指定してください。作成後「PowerPointをダウンロード」でPPTXファイルを取得できます。',
    prompt_template=_PROMPT,
)
