"""改善提案"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 40

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='mfg_kaizen',
    name='改善提案',
    description='製造現場の改善提案を支援します。トヨタ生産方式の7つのムダやリーン生産の観点で分析し、実践的な改善案を提示します。',
    input_placeholder='改善したい現場の課題・状況を入力してください',
    example_prompts=[
        '組立工程で部品の取り出しに時間がかかっています。部品棚の配置改善を検討したい。現在は棚が作業台から3m離れています。',
        '多品種少量生産で段取り替えが頻発し、稼働率が低下しています。生産順序の最適化と段取り改善を提案してください。',
        '仕掛品在庫が増加傾向です。塗装工程前に3日分の仕掛品が滞留しています。かんばん方式の導入を検討したい。',
    ],
    recommended_files='現場レイアウト図、生産実績データ、在庫推移データ、作業観察メモ',
    tips='現場の写真やレイアウト図を添付すると、より具体的な改善案を提案できます。現状の数値データも効果的です。',
    prompt_template=_PROMPT,
)
