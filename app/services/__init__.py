"""サービスモジュール（業務ロジック）

外部サービス接続（LLM・画像生成等）は infra/ に配置する。
PPTX 生成（pptxgen_service / template_pptx_service）は mcp-skills-server/lib/ へ
移設した（D-10: slides スキル専用のため）。
"""
from .excel_service import extract_tables_from_text, create_excel

__all__ = [
    "extract_tables_from_text",
    "create_excel",
]
