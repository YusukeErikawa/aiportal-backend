"""機能定義の自動収集（1機能=1ファイル・sort_order順）

このパッケージにファイルを1枚足すだけで機能が増える（ここへの追記は不要）。
各機能ファイルは ``FUNCTION``（FunctionDef）と ``SORT_ORDER``（int）を公開する。
"""
from ....function_loader import collect_functions

FUNCTIONS = collect_functions(__name__, __path__)
