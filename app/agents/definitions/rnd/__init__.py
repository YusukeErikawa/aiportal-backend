"""研究開発エージェント定義（1機能=1ファイル）

機能の追加・変更は functions/ にファイルを1枚置く（編集する）だけで完結する。
システムプロンプトは system.py、各機能は functions/<機能>.py にある。
"""
from ...agent_def import AgentDef
from .functions import FUNCTIONS
from .system import SYSTEM_PROMPT

DEFINITION = AgentDef(
    agent_type='rnd',
    agent_name='研究開発',
    agent_description='新製品コンセプト立案、試作品テスト計画、技術資料翻訳、特許出願支援、製品ライフサイクル評価など、製品開発業務を支援します',
    system_prompt=SYSTEM_PROMPT,
    functions=FUNCTIONS,
    skills=['slides', 'email-review'],
    implementation_key='generic',
    sort_order=20,
)
