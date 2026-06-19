"""効率化余地検討"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 20

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='mfg_efficiency',
    name='効率化余地検討',
    description='製造工程の効率化ポイントを検討します。IE手法（動作分析、工程分析）やTOC（制約理論）の観点でボトルネックを特定し、改善案を提示します。',
    input_placeholder='効率化を検討したい工程・ラインの情報を入力してください',
    example_prompts=[
        'オフィスチェアの組立ラインのタクトタイムが目標を超過しています。工程分析と効率化のポイントを検討してください。',
        'プレス工程の段取り替えに毎回40分かかっています。SMED手法で短縮余地を検討してください。',
        '製造リードタイムが受注から出荷まで15営業日。10営業日に短縮したい。ボトルネックの特定と対策を提案してください。',
    ],
    recommended_files='工程フロー図、タイムスタディデータ、レイアウト図、生産計画表',
    tips='各工程のサイクルタイムや段取り時間のデータがあると、ボトルネックの特定精度が上がります。',
    prompt_template=_PROMPT,
)
