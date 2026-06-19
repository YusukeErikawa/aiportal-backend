"""店舗キャンペーンの企画書作成"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 60

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='pr_campaign',
    name='店舗キャンペーンの企画書作成',
    description='キャンペーンの企画書ドラフトを作成します',
    input_placeholder='キャンペーンの目的やテーマを入力してください',
    example_prompts=[
        '年度末の買い替え需要に合わせたショールーム来場キャンペーンを企画してください。予算は300万円程度です。',
        '新築オフィスの家具一括導入を促進するキャンペーンを考えてください。ターゲットは従業員100〜500名の企業です。',
        '在宅ワーク向け家具のオンラインキャンペーンを企画してください。SNS連動で認知拡大も狙いたいです。',
    ],
    recommended_files='過去のキャンペーン実績、ターゲット顧客データ、予算計画',
    tips='予算規模、実施期間、ターゲット（BtoB/BtoC）、達成したいKPIを伝えると実行可能な企画になります。',
    prompt_template=_PROMPT,
)
