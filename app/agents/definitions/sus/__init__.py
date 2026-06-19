"""サステナビリティ推進エージェント定義（1機能=1ファイル）

機能の追加・変更は functions/ にファイルを1枚置く（編集する）だけで完結する。
システムプロンプトは system.py、各機能は functions/<機能>.py にある。
"""
from ...agent_def import AgentDef
from .functions import FUNCTIONS
from .system import SYSTEM_PROMPT

DEFINITION = AgentDef(
    agent_type='sustainability',
    agent_name='サステナビリティ推進',
    agent_description='環境法規制対応、CSR活動企画、サステナビリティ戦略立案、省エネプロジェクト支援など、サステナビリティ推進業務を支援します',
    system_prompt=SYSTEM_PROMPT,
    functions=FUNCTIONS,
    skills=['slides', 'email-review'],
    implementation_key='generic',
    sort_order=70,
)
