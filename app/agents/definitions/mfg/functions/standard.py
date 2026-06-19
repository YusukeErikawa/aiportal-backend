"""作業標準書作成"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 30

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='mfg_standard',
    name='作業標準書作成',
    description='製造作業の標準書・マニュアルを作成します。手順の明確化に加え、安全注意事項と品質チェックポイントを含みます。',
    input_placeholder='標準書を作成したい作業・工程の内容を入力してください',
    example_prompts=[
        'オフィスチェアの座面組立工程の作業標準書を作成してください。ウレタン取付、ファブリック張り、ベース組付けの手順です。',
        'スチールデスクの粉体塗装工程の作業標準書を作成してください。前処理から塗装、乾燥までを含みます。',
        '製品梱包工程の作業標準書を作成してください。緩衝材の配置、段ボール組立、ラベル貼付の手順です。',
    ],
    recommended_files='工程フロー図、製品図面、既存の作業手順書、品質基準書',
    tips='作業の流れ、使用する工具・設備、品質基準を添えると、より実用的な標準書が作成されます。写真挿入ポイントも提案します。',
    prompt_template=_PROMPT,
)
