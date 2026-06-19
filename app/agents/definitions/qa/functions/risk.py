"""リスク評価"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 70

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='qa_risk',
    name='リスク評価',
    description='品質リスクの評価・分析を支援します。FMEA的アプローチ（発生度x影響度x検出度）でRPNを算出し、対策優先度を明確化します。',
    input_placeholder='リスク評価の対象（製品・工程）を入力してください',
    example_prompts=[
        '新製品のオフィスチェア（メッシュバック、ヘッドレスト付き）の設計FMEAを実施してください。主要な故障モードとリスク評価をお願いします。',
        '塗装工程（前処理→電着塗装→粉体塗装→乾燥）の工程FMEAを実施してください。',
        '来期の品質リスクを評価したい。新規サプライヤーへの切替、新製品立ち上げ、設備老朽化の3点について分析してください。',
    ],
    recommended_files='製品図面、工程フロー図、過去の不良データ、クレーム履歴',
    tips='対象の製品構造や工程フローを添付すると、漏れのないリスク洗い出しが可能です。',
    prompt_template=_PROMPT,
)
