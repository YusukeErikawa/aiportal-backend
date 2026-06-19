"""写真撮影の構想"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 80

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='pr_photo_concept',
    name='写真撮影の構想',
    description='商品・イベント撮影の企画・構成案を作成します',
    input_placeholder='撮影の目的やテーマを入力してください',
    example_prompts=[
        '新作チェアのカタログ撮影を企画してください。30脚の製品を2日間で撮影する想定です。',
        'オフィス納入事例の撮影を計画しています。IT企業のフリーアドレスオフィスで、使用シーンを中心に撮りたいです。',
        'SNS用のライフスタイル写真を撮影したいです。在宅ワークシーンで、自然光を活かした温かみのある写真をイメージしています。',
    ],
    recommended_files='撮影対象の製品情報、使用媒体の仕様、参考イメージ写真',
    tips='使用媒体（カタログ/Web/SNS/広告）と求める世界観を伝えると、的確なカット割りが提案されます。',
    prompt_template=_PROMPT,
)
