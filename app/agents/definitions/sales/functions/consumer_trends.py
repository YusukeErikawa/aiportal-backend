"""消費者動向・トレンド提案"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 60

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='sales_consumer_trends',
    name='消費者動向・トレンド提案',
    description='消費者ニーズや市場トレンドを分析し、商談で使える提案の切り口を整理します',
    input_placeholder='調査・提案に使いたいトレンドや気になる変化を入力してください',
    example_prompts=[
        'ハイブリッドワーク定着後のオフィス回帰トレンドを分析し、提案ネタをまとめてください。製造業のお客様向けです。',
        '健康経営・ウェルビーイングのトレンドを、オフィス家具の提案にどう活かせるか整理してください。',
        '採用競争が激化している中で、オフィス環境を採用ブランディングに活用するトレンドを調べてください。IT企業向けの提案を想定しています。',
    ],
    tips='顧客の業界・規模・課題感を添えると、より刺さる提案切り口が得られます。「提案条件」で業界やトレンドの切り口を指定することもできます。',
    prompt_template=_PROMPT,
)
