"""商品コメント校閲"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 50

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='sales_product_comment',
    name='商品コメント校閲',
    description='商品説明文をブラッシュアップし、顧客に刺さる表現に改善します',
    input_placeholder='改善したい商品説明文を入力してください',
    example_prompts=[
        '以下のチェアの商品説明文をWeb掲載用にブラッシュアップしてください。ターゲットは総務担当者です。\n\n「コーラルは、長時間のデスクワークをサポートするタスクチェアです。メッシュ素材の背もたれとランバーサポート機能を搭載。5段階のリクライニングとアームレスト高さ調整が可能です。」',
        'カタログ掲載用に、このデスクの説明文を改善してください。\n\n「スイフト 電動昇降デスク。天板サイズ1400×700mm。昇降範囲650〜1250mm。メモリー機能付き操作パネル。耐荷重80kg。」',
        'SNS投稿用に、新製品のパーティションの紹介文を作成してください。元の説明文は以下です。\n\n「アドバンスドスクリーン。吸音パネル搭載の自立式パーティション。NRC0.6以上の吸音性能。高さ3種類、幅4種類から選択可能。」',
    ],
    recommended_files='商品説明の原稿（.txt, .docx）、製品カタログ、競合製品の情報',
    tips='掲載媒体（カタログ/Web/SNS）とターゲット顧客を指定すると、媒体特性に合わせた文体で改善されます。',
    prompt_template=_PROMPT,
)
