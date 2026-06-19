"""監査手続支援"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 80

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='qa_audit_support',
    name='監査手続支援',
    description='監査実施時の手続き・チェックを支援します。ISO規格条項に沿った質問リスト、エビデンス確認ポイント、不適合判定基準を作成します。',
    input_placeholder='監査対象の条項・部門・工程を入力してください',
    example_prompts=[
        'ISO 9001 第8章（運用）の監査チェックリストを作成してください。対象は組立工程です。',
        '外部審査で製造部門を担当します。ISO 9001 の7.1.5（監視及び測定のための資源）に関する質問リストを準備してください。',
        '内部監査で購買部門を監査します。ISO 9001 第8.4章（外部から提供されるプロセス、製品及びサービスの管理）のチェックリストを作成してください。',
    ],
    recommended_files='ISO規格書、品質マニュアル、前回監査報告書、該当部門の手順書',
    tips='対象となるISO条項と部門・工程を指定すると、より的確な質問リストとチェック項目が作成されます。',
    prompt_template=_PROMPT,
)
