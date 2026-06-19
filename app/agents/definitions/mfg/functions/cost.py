"""製造コスト分析"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 10

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='mfg_cost',
    name='製造コスト分析',
    description='製造原価・コスト構造を分析し、コスト削減施策を提案します。材料費・労務費・経費の構成比分析と削減余地の特定を行います。',
    input_placeholder='分析対象の製品・コスト情報を入力してください',
    example_prompts=[
        'オフィスチェア（ミドルクラス）の製造原価を分析してください。材料費が全体の60%を占めており、削減余地を検討したい。',
        'デスクの梱包・物流コストが上昇しています。現状の梱包仕様と物流ルートを見直して削減策を提案してください。',
        '塗装工程のコスト構造を分析してください。塗料ロスと色替え段取りのコストが大きいと感じています。',
    ],
    recommended_files='製造原価計算書、BOM（部品表）、工程別コストデータ、見積書',
    tips='コストの内訳データ（材料費・労務費・経費の金額や構成比）を添えると、より精度の高い分析が可能です。',
    prompt_template=_PROMPT,
)
