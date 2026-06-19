"""法務エージェント定義（1機能=1ファイル）

機能の追加・変更は functions/ にファイルを1枚置く（編集する）だけで完結する。
システムプロンプトは system.py、各機能は functions/<機能>.py にある。
"""
from ...agent_def import AgentDef
from .functions import FUNCTIONS
from .system import SYSTEM_PROMPT

DEFINITION = AgentDef(
    agent_type='legal',
    agent_name='法務',
    agent_description='法律専門用語に沿った文書作成・校正、法務FAQ作成など、法務リスクマネジメント業務を支援します',
    system_prompt=SYSTEM_PROMPT,
    functions=FUNCTIONS,
    skills=['slides', 'email-review'],
    implementation_key='generic',
    sort_order=80,
)
