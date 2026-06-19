"""製品ライフサイクル評価"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 50

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='rnd_lifecycle',
    name='製品ライフサイクル評価',
    description='企画から廃棄までの各段階におけるチェック項目とリスクポイントを作成します',
    input_placeholder='製品の企画情報（カテゴリ、コンセプト、特記事項など）を入力してください',
    example_prompts=[
        'リサイクルPET素材を使用した新しいタスクチェアを企画中です。年間販売目標5,000脚。環境配慮を訴求ポイントとする製品のライフサイクル全体のチェックリストを作成してください。',
        '電動昇降デスクの新モデルを企画しています。IoTセンサー搭載で利用データを収集する機能付き。電子部品を含む家具のライフサイクルリスクを重点的に評価してほしい。',
        '海外（東南アジア）展開を予定しているミーティングテーブルのライフサイクル評価をお願いします。現地生産の可能性も検討中。高温多湿環境での耐久性が懸念事項です。',
    ],
    recommended_files='製品企画書、仕様書、環境関連の社内基準、過去の類似製品のライフサイクルデータ',
    tips='新素材の使用、電子部品の搭載、海外展開予定など、特記事項を記載すると製品固有のリスクが詳しく評価されます。',
    prompt_template=_PROMPT,
)
