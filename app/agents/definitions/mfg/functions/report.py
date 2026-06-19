"""評価レポート"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 50

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='mfg_report',
    name='評価レポート',
    description='製造評価・品質レポートを作成します。データに基づく客観的評価、前期比較、異常値の指摘を含み、グラフ・表の構成も提案します。',
    input_placeholder='レポート対象の期間・製品・データを入力してください',
    example_prompts=[
        '3月の製造実績レポートを作成してください。生産台数: 計画5,000台/実績4,800台、不良率: 2.1%、設備稼働率: 85%。',
        'Q4の品質レポートを作成。主要不良: 塗装不良(35件)、組立不良(22件)、部品不良(15件)。前期比と改善提案を含めてください。',
        '新製品立ち上げ1ヶ月の評価レポートを作成してください。目標と実績の乖離分析、初期不良の傾向分析を含めてください。',
    ],
    recommended_files='生産実績データ、品質データ（不良率、クレーム件数）、設備稼働データ',
    tips='数値データをできるだけ多く提供してください。前期データも添えると比較分析が充実します。グラフの構成も提案します。',
    prompt_template=_PROMPT,
    excel_export=True,
)
