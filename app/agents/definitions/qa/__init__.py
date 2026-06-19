"""品質保証エージェント定義（1機能=1ファイル）

機能の追加・変更は functions/ にファイルを1枚置く（編集する）だけで完結する。
システムプロンプトは system.py、各機能は functions/<機能>.py にある。
"""
from ...agent_def import AgentDef
from .functions import FUNCTIONS
from .system import SYSTEM_PROMPT

DEFINITION = AgentDef(
    agent_type='qa',
    agent_name='品質保証',
    agent_description='品質向上施策の提案、検査基準策定、トレーニング資料作成、過去事例検索、改善・再発防止、監査支援、リスク評価をサポートします',
    system_prompt=SYSTEM_PROMPT,
    functions=FUNCTIONS,
    skills=['slides', 'email-review'],
    implementation_key='generic',
    sort_order=30,
)
