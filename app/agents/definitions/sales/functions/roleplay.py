"""商談ロールプレイング"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 70

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='sales_roleplay',
    name='商談ロールプレイング',
    description='AIが顧客役を演じ、リアルな商談シミュレーションを行います',
    input_placeholder='商談の設定（業種・役職・状況など）を入力してください',
    example_prompts=[
        'IT企業（社員300名）の総務部長との商談です。オフィス移転に伴う家具一式の提案をします。予算は3,000万円程度、競合2社と比較検討中です。',
        '製造業の工場併設オフィスのリニューアル案件です。施設管理課の課長が相手で、現状の老朽化した家具の入れ替えを検討しています。コスト重視の傾向があります。',
        'スタートアップ企業のCEOへの初回訪問です。急成長で人員が倍増し、オフィスが手狭になっています。ブランドイメージを重視しており、デザイン性の高い家具を求めています。',
    ],
    recommended_files='提案資料、見積書、顧客のヒアリングシート',
    tips='業種・企業規模・相手の役職・商談の背景を具体的に設定すると、よりリアルなシミュレーションになります。商談終了後にフィードバックが提供されます。',
    prompt_template=_PROMPT,
)
