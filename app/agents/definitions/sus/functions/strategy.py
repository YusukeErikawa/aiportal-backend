"""サステナビリティ戦略立案"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 30

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='sus_strategy',
    name='サステナビリティ戦略立案',
    description='ESG観点でのサステナビリティ経営戦略を立案します',
    input_placeholder='戦略立案の背景や現在の取り組み状況を入力してください',
    example_prompts=[
        '2030年に向けたサステナビリティ中期計画を策定したいです。現在の取り組みは省エネとリサイクル率向上が中心です。',
        '統合報告書に掲載するマテリアリティを特定したいです。候補課題の洗い出しを手伝ってください。',
        'SBT認定の取得を目指しています。Scope1/2/3の削減目標をどう設定すべきか相談したいです。',
    ],
    recommended_files='現在のサステナビリティレポート、中期経営計画、GHG排出量データ',
    tips='現在の取り組み状況、経営層の方針、参考にしたい同業他社の事例があれば共有してください。',
    prompt_template=_PROMPT,
)
