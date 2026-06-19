"""改善・再発防止策"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 50

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='qa_prevention',
    name='改善・再発防止策',
    description='不具合の再発防止策・是正措置を立案します。なぜなぜ分析で真因を掘り下げ、暫定対策と恒久対策を分離して提案します。',
    input_placeholder='発生した不具合の内容と状況を入力してください',
    example_prompts=[
        '出荷後にオフィスチェアの肘掛けが脱落する不具合が5件発生。組立工程でのネジ締め忘れが原因と推定。再発防止策を立案してください。',
        'デスクの引き出しレールが異音を発する不具合。特定ロットのグリス塗布量が不足していた。恒久対策と水平展開を検討してください。',
        '塗装剥がれのクレームが特定の色（ホワイト）に集中。前処理工程の脱脂不良が疑われます。なぜなぜ分析を実施してください。',
    ],
    recommended_files='不具合報告書、工程フロー図、作業標準書、検査記録',
    tips='不具合の発生状況（いつ・どこで・何が・どのように）を詳しく記載すると、より深い原因分析が可能です。',
    prompt_template=_PROMPT,
)
