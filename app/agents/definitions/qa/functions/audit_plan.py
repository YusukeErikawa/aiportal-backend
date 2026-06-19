"""監査計画書作成"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 60

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='qa_audit_plan',
    name='監査計画書作成',
    description='内部・外部監査の計画書を作成します。ISO 9001/14001等の規格要求事項を考慮し、前回指摘事項のフォローアップを含みます。',
    input_placeholder='監査の種別、対象部門・工程、日程等を入力してください',
    example_prompts=[
        'ISO 9001内部監査の年間計画を作成してください。対象は本社工場の製造部門（プレス、溶接、塗装、組立、検査）です。',
        '主要サプライヤー3社への第二者監査の計画書を作成してください。鋼材加工、樹脂成形、ファブリック縫製の各社です。',
        '来月のISO 9001/14001統合内部監査の計画書を作成。前回の指摘事項は文書管理の不備と廃棄物分別の不徹底でした。',
    ],
    recommended_files='前回監査報告書、是正処置記録、ISO規格書、組織図、工程フロー図',
    tips='前回監査での指摘事項を入力すると、フォローアップ項目を含む計画が作成されます。',
    prompt_template=_PROMPT,
)
