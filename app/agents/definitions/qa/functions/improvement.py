"""品質向上施策提案"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 10

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='qa_improvement',
    name='品質向上施策提案',
    description='品質改善に向けた施策・改善案を提案します。QC7つ道具やFMEAなどのフレームワークを活用し、コスト・効果・実現性の3軸で評価します。',
    input_placeholder='現在の品質課題や改善したいポイントを入力してください',
    example_prompts=[
        'オフィスチェアの座面ウレタンのへたりクレームが増加しています。直近3ヶ月で前年比150%。原因分析と改善施策を提案してください。',
        'デスク天板のエッジ貼りの剥がれ不良が工程内で月20件発生しています。改善策を検討してください。',
        '塗装工程の色差不良を現在の3%から1%以下に低減したい。コストを抑えた施策を提案してください。',
    ],
    recommended_files='品質データ（不良率推移、クレーム一覧）、工程フロー図、過去の改善報告書',
    tips='現状の不良率や発生件数など、定量データを添えると具体的な施策を提案できます。対象製品・工程を明記してください。',
    prompt_template=_PROMPT,
)
