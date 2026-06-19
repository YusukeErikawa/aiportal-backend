"""ソーシャルメディアの投稿編集"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 20

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='pr_sns_post',
    name='ソーシャルメディアの投稿編集',
    description='各SNSプラットフォーム向けに投稿内容を最適化します',
    input_placeholder='投稿したい内容やテーマを入力してください',
    example_prompts=[
        '新製品のスタンディングデスクの告知をSNSに投稿したいです。在宅ワーカーがターゲットです。',
        'ショールームのリニューアルオープンを各SNSで告知したいです。来場予約促進がゴールです。',
        '「働く環境と健康」をテーマにしたコラム記事のシェア投稿を作成してください。',
    ],
    recommended_files='投稿に使用する画像・動画素材、製品情報',
    tips='投稿の目的（認知拡大/来場促進/エンゲージメント向上）とターゲット層を伝えると、プラットフォームごとの最適化精度が上がります。',
    prompt_template=_PROMPT,
)
