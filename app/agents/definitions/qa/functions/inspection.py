"""製品検査基準作成"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 20

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='qa_inspection',
    name='製品検査基準作成',
    description='製品検査の基準・判定基準を策定します。JIS/ISO規格への準拠を考慮し、官能検査と計測検査の両面で数値基準を明確化します。',
    input_placeholder='検査基準を作成したい製品・工程を入力してください',
    example_prompts=[
        '新製品のオフィスチェア（ハイバック、ガスシリンダー昇降式）の最終検査基準を作成してください。JIS S 1032準拠で。',
        '木製デスクの受入検査基準を作成したい。天板・脚部・金具について、外観と寸法の判定基準を策定してください。',
        'パーティションパネルの塗装外観検査基準を作成してください。色差・光沢・付着性の判定基準を含めてください。',
    ],
    recommended_files='製品図面、適用規格（JIS/ISO）、既存の検査基準書、限度見本の写真',
    tips='対象製品の図面番号・仕様と、適用したい規格を指定すると精度の高い基準が作成されます。',
    prompt_template=_PROMPT,
)
