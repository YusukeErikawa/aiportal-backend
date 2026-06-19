"""過去事例検索"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 40

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='qa_case_search',
    name='過去事例検索',
    description='過去の品質問題・対応事例の検索・参照を支援します。入力された問題の症状から類似の品質事例パターンを提示します。',
    input_placeholder='発生している品質問題の症状・状況を入力してください',
    example_prompts=[
        'オフィスチェアのガスシリンダーが使用1年で沈んでしまうという報告が3件ありました。類似事例はありますか？',
        'スチールデスクの塗装が納品半年で錆びてきたというクレーム。沿岸部の事務所で使用。類似事例を教えてください。',
        '組立式パーティションの連結部が緩んで倒れそうになった事例が報告されました。同様の問題パターンを検索してください。',
    ],
    recommended_files='不具合報告書、クレーム情報、製品仕様書',
    tips='問題の症状だけでなく、使用環境（温湿度、使用頻度）や発生時期も添えると、より適切な事例が提示されます。',
    prompt_template=_PROMPT,
)
