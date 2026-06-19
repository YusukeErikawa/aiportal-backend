"""社内問い合わせ対応"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 10

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='finance_inquiry',
    name='社内問い合わせ対応',
    description='経費精算、勘定科目、支払い条件、予算管理などの経理関連の質問に回答します',
    input_placeholder='経理に関する質問を入力してください',
    example_prompts=[
        '展示会で使用したサンプル家具を取引先に無償提供しました。この場合の仕訳と勘定科目を教えてください。',
        '出張時にタクシーを利用しましたが、領収書をもらい忘れました。経費精算はできますか？必要な手続きを教えてください。',
        '新しくリース契約したショールームの什器について、IFRS16号に基づくリース会計処理の基本的な流れを教えてください。',
    ],
    recommended_files='関連する伝票、請求書、契約書',
    tips='質問の背景（取引の具体的な内容、金額、相手先等）を詳しく記載すると、より正確な回答が得られます。会社固有の規程に関する事項は一般論として回答します。',
    prompt_template=_PROMPT,
)
