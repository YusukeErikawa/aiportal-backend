"""映像制作の構想"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 70

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='pr_video_concept',
    name='映像制作の構想',
    description='プロモーション映像の構成・企画案を作成します',
    input_placeholder='映像のテーマや目的を入力してください',
    example_prompts=[
        '新製品のプロモーション映像（90秒）を制作したいです。SNSとWebサイトで配信予定です。',
        '企業ブランディング映像を作りたいです。「働く人の可能性を広げる」をテーマに、3分程度の映像を想定しています。',
        '展示会ブース用のループ再生映像（60秒）を企画してください。製品の製造工程のこだわりを伝えたいです。',
    ],
    recommended_files='製品写真・動画素材、ブランドガイドライン、参考映像のURL',
    tips='配信チャネル（SNS/Web/展示会等）、ターゲット、予算感を伝えると具体的な企画になります。',
    prompt_template=_PROMPT,
)
