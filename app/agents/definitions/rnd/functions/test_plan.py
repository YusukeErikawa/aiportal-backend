"""試作品テスト計画作成"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 20

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='rnd_test_plan',
    name='試作品テスト計画作成',
    description='製品の仕様・目的から、テスト項目、評価基準、スケジュール、必要設備を含むテスト計画書を策定します',
    input_placeholder='製品の仕様、目的、開発段階などを入力してください',
    example_prompts=[
        '電動昇降デスクの量産試作が完了しました。昇降機構の耐久性、安全性、操作性を中心にテスト計画を作成してください。JIS S 1032準拠。昇降範囲650〜1250mm、耐荷重100kg。',
        '新開発のメッシュ素材を使用したタスクチェアの機能試作品があります。座面のメッシュ耐久性と座り心地の評価計画を作成してください。BIFMA X5.1準拠。',
        '吸音パネル搭載の自立式パーティションのコンセプト検証段階です。吸音性能（NRC）、安定性、移動性のテスト項目を洗い出してください。',
    ],
    recommended_files='製品仕様書、設計図面、準拠規格の資料、過去のテスト報告書',
    tips='準拠すべき規格（JIS/BIFMA/EN等）と開発段階（コンセプト検証/機能試作/量産試作）を明記すると、適切な試験項目と基準が設定されます。',
    prompt_template=_PROMPT,
)
