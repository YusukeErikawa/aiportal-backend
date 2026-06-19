"""共通エージェント定義（1機能=1ファイル）

機能の追加・変更は functions/ にファイルを1枚置く（編集する）だけで完結する。
システムプロンプトは system.py、各機能は functions/<機能>.py にある。
"""
from ...agent_def import AgentDef
from .functions import FUNCTIONS
from .system import SYSTEM_PROMPT

DEFINITION = AgentDef(
    agent_type='common',
    agent_name='共通',
    agent_description='打ち合わせ図解など、部門横断で利用できる機能を提供します',
    system_prompt=SYSTEM_PROMPT,
    functions=FUNCTIONS,
    skills=['slides', 'email-review'],
    implementation_key='common',
    sort_order=10,
)
