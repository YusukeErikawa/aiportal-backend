"""Excelから報告書作成"""
from ....agent_def import FunctionDef
from ....function_loader import load_prompt

SORT_ORDER = 30

_PROMPT = load_prompt(__file__)

FUNCTION = FunctionDef(
    id='finance_report',
    name='Excelから報告書作成',
    description='ExcelデータをもとにAIが傾向や異常値を分析し、読みやすい報告書を作成します',
    input_placeholder='Excelデータの内容や分析してほしいポイントを入力してください',
    example_prompts=[
        '添付の月次売上データ（4月〜9月）から上期の業績報告書を作成してください。製品カテゴリ別の売上構成比と前年同期比の分析を含めてください。',
        '経費精算の月次集計データから、部門別の経費分析レポートを作成してください。予算比での差異分析と異常値の指摘をお願いします。',
        '四半期の受注・売上・利益のデータから経営会議向けの報告書を作成してください。前期比と通期見通しへの影響も言及してください。',
    ],
    recommended_files='分析対象のExcelファイル（.xlsx, .csv）、予算データ、前期データ',
    tips='報告書の宛先（経営層/部門長/担当者）を指定すると適切な粒度で作成されます。予算データや前期データがあると比較分析が充実します。',
    prompt_template=_PROMPT,
    excel_export=True,
)
