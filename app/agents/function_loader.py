"""機能定義の自動収集（1機能=1ファイル・自動発見）

definitions/<職種>/functions/ 配下の各 .py が ``FUNCTION``（FunctionDef）を
公開する。並び順は各モジュールの ``SORT_ORDER``（同値はモジュール名）で決まる。

職種内の機能追加は functions/ にファイルを1枚置くだけで完結する
（functions/__init__.py や職種 __init__.py への追記は不要）。複数社が
別々の機能を同時に足してもファイルが衝突しない設計（definition_source.py の
職種パッケージ自動発見と同じ思想を機能レベルに広げたもの）。

注意: models 層に依存しない（依存方向 routers → agents → models を維持）。
"""
from __future__ import annotations

import importlib
import pkgutil
from pathlib import Path

from ..core.logging import slog
from .agent_def import FunctionDef

# SORT_ORDER 未指定モジュールの既定（末尾寄せ）
_DEFAULT_SORT_ORDER = 100


def load_prompt(module_file: str) -> str:
    """機能モジュールに同居するプロンプトファイル（<機能>.md）を読む

    使い方: functions/<機能>.py の中で ``_PROMPT = load_prompt(__file__)``。
    同名の .md（summarize.py → summarize.md）を読む。``__file__`` 相対で読むため、
    リポジトリから直接起動する運用（VM のタスクスケジューラ＋uvicorn）が前提。
    将来 zip import / PyInstaller 等でパッケージ化する場合は importlib.resources
    ベースへ移行が必要（.md は package_data として同梱されること）。

    プロンプト本文（コード／非エンジニアが直接チューニングする対象）を Python
    から切り離し、コードを触らずテキストだけ微修正できるようにするためのもの。

    バイト同一性のための正規化（プロンプトは LLM 入力に直結するため厳密に扱う）:
    - BOM を除去（utf-8-sig。Windows のメモ帳/Excel 保存対策）
    - CRLF/CR を LF へ正規化（core.autocrlf 環境で checkout すると .md が CRLF に
      なりうる。.gitattributes で eol=lf も指定しているが二重に防ぐ）
    - 末尾の改行1つは本文に含めない（= エディタの自動末尾改行に左右されない）。
      本文末尾に改行を含めたい場合は .md の末尾に空行を1つ余分に置く。
    """
    path = Path(module_file).with_suffix(".md")
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError as e:
        raise FileNotFoundError(
            f"プロンプト本文ファイルが見つかりません: {path}"
            f"（{Path(module_file).name} の同居 .md。配置漏れ / 配布時の同梱漏れを確認）"
        ) from e
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text.removesuffix("\n")


def collect_functions(package_name: str, package_path) -> list[FunctionDef]:
    """functions パッケージ配下のモジュールを走査して FunctionDef を順序付きで返す

    Args:
        package_name: functions パッケージの __name__
        package_path: functions パッケージの __path__

    アンダースコア始まりのモジュール（_共有ヘルパー等）は走査対象外。
    ``FUNCTION``（FunctionDef）を公開しないモジュールは slog 警告の上でスキップ
    する（export 漏れ・``FUNCTION`` の綴り間違いが無言で機能を消すのを防ぐ）。
    機能IDが重複した場合は fail-fast（複数社が同じ id を付けると一方が静かに
    効かなくなるため、起動時に明示エラーで気づけるようにする）。
    """
    collected: list[tuple[int, str, FunctionDef]] = []
    for module_info in pkgutil.iter_modules(package_path):
        if module_info.name.startswith("_"):
            continue
        module = importlib.import_module(f"{package_name}.{module_info.name}")
        function = getattr(module, "FUNCTION", None)
        if not isinstance(function, FunctionDef):
            slog(
                "agents:functions:skip",
                f"{package_name}.{module_info.name} に FunctionDef の FUNCTION が"
                "ありません（export 漏れ・綴り間違いの可能性。スキップ）",
            )
            continue
        sort_order = getattr(module, "SORT_ORDER", _DEFAULT_SORT_ORDER)
        collected.append((sort_order, module_info.name, function))

    collected.sort(key=lambda item: (item[0], item[1]))

    seen: dict[str, str] = {}
    for _, module_name, function in collected:
        if function.id in seen:
            raise ValueError(
                f"機能IDが重複しています: {function.id!r}"
                f"（{seen[function.id]} と {module_name}）。"
                f"{package_name} 内で機能IDを一意にしてください。"
            )
        seen[function.id] = module_name

    return [function for _, _, function in collected]
