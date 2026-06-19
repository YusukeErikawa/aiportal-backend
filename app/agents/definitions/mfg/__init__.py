"""生産・製造エージェント定義（1機能=1ファイル）

機能の追加・変更は functions/ にファイルを1枚置く（編集する）だけで完結する。
システムプロンプトは system.py、各機能は functions/<機能>.py にある。
"""
from ...agent_def import AgentDef
from .functions import FUNCTIONS
from .system import SYSTEM_PROMPT

DEFINITION = AgentDef(
    agent_type='manufacturing',
    agent_name='生産・製造',
    agent_description='製造コスト分析、効率化検討、作業標準書作成、改善提案、評価レポート作成で製造現場を支援します',
    system_prompt=SYSTEM_PROMPT,
    functions=FUNCTIONS,
    skills=['slides', 'email-review'],
    implementation_key='generic',
    sort_order=60,
)
