"""省エネプロジェクト支援"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 40

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='sus_energy',
    name='省エネプロジェクト支援',
    description='工場・オフィスの省エネ施策を検討し、投資回収試算を支援します',
    input_placeholder='省エネ対象の施設情報や課題を入力してください',
    example_prompts=[
        '本社オフィスの電力コストを20%削減したいです。現在の年間電力使用量は約50万kWhです。',
        '工場の塗装工程で省エネ施策を検討しています。現状の乾燥炉は築15年で更新時期です。',
        '全拠点に太陽光パネルを導入する場合の投資回収シミュレーションをお願いします。',
    ],
    recommended_files='電力使用量データ、ガス使用量データ、設備台帳、過去の省エネ施策実績',
    tips='施設の種別（工場/オフィス）、所在地、現在のエネルギー使用量、投資予算の目安を記載すると具体的な提案が得られます。',
    prompt_template=_PROMPT,
)
