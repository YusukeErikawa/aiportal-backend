"""function_loader.collect_functions の自動発見・防御の単体テスト

複数社が functions/ に独立してファイルを足す運用の安全装置を固定する:
- FUNCTION を公開しないモジュールはスキップ（無言で消えない）
- 機能IDの重複は fail-fast（ValueError）
- 並び順は (SORT_ORDER, モジュール名)
"""
from __future__ import annotations

import sys
import textwrap
from pathlib import Path

import pytest

from app.agents.function_loader import collect_functions, load_prompt

# 各機能モジュールは絶対 import で FunctionDef を使う（合成パッケージのため相対不可）
_FUNC_TEMPLATE = """\
from app.agents.agent_def import FunctionDef
SORT_ORDER = {sort_order}
FUNCTION = FunctionDef(id={id!r}, name={name!r}, description="d", prompt_template="p")
"""


def _make_functions_pkg(tmp_path: Path, pkg_name: str, modules: dict[str, str]) -> tuple[str, list]:
    pkg_dir = tmp_path / pkg_name
    pkg_dir.mkdir()
    (pkg_dir / "__init__.py").write_text("", encoding="utf-8")
    for fname, content in modules.items():
        (pkg_dir / fname).write_text(textwrap.dedent(content), encoding="utf-8")
    sys.path.insert(0, str(tmp_path))
    import importlib

    pkg = importlib.import_module(pkg_name)
    return pkg.__name__, pkg.__path__


@pytest.fixture
def cleanup_modules():
    modules_before = set(sys.modules)
    path_before = list(sys.path)
    yield
    for name in set(sys.modules) - modules_before:
        del sys.modules[name]
    sys.path[:] = path_before


def test_collects_in_sort_order(tmp_path, cleanup_modules):
    name, path = _make_functions_pkg(
        tmp_path, "fl_order",
        {
            "b.py": _FUNC_TEMPLATE.format(sort_order=20, id="x_b", name="B"),
            "a.py": _FUNC_TEMPLATE.format(sort_order=10, id="x_a", name="A"),
        },
    )
    funcs = collect_functions(name, path)
    assert [f.id for f in funcs] == ["x_a", "x_b"]


def test_tie_break_by_module_name(tmp_path, cleanup_modules):
    name, path = _make_functions_pkg(
        tmp_path, "fl_tie",
        {
            "zebra.py": _FUNC_TEMPLATE.format(sort_order=10, id="x_z", name="Z"),
            "alpha.py": _FUNC_TEMPLATE.format(sort_order=10, id="x_a", name="A"),
        },
    )
    funcs = collect_functions(name, path)
    # 同一 SORT_ORDER はモジュール名昇順（alpha → zebra）
    assert [f.id for f in funcs] == ["x_a", "x_z"]


def test_skips_module_without_function(tmp_path, cleanup_modules):
    name, path = _make_functions_pkg(
        tmp_path, "fl_skip",
        {
            "good.py": _FUNC_TEMPLATE.format(sort_order=10, id="x_good", name="G"),
            "typo.py": "FUNCITON = None  # 綴り間違いを模す\n",
            "_helper.py": "SHARED = 1  # _始まりは元から走査対象外\n",
        },
    )
    funcs = collect_functions(name, path)
    assert [f.id for f in funcs] == ["x_good"]


def test_duplicate_id_fails_fast(tmp_path, cleanup_modules):
    name, path = _make_functions_pkg(
        tmp_path, "fl_dup",
        {
            "one.py": _FUNC_TEMPLATE.format(sort_order=10, id="x_dup", name="One"),
            "two.py": _FUNC_TEMPLATE.format(sort_order=20, id="x_dup", name="Two"),
        },
    )
    with pytest.raises(ValueError, match="x_dup"):
        collect_functions(name, path)


# ------------------------------------------------------------
# load_prompt（同居 .md からプロンプト本文を読む）
# ------------------------------------------------------------


def test_load_prompt_strips_one_trailing_newline(tmp_path):
    (tmp_path / "x.md").write_text("line1\nline2\n", encoding="utf-8")
    # 末尾改行ありで保存しても、本文には末尾改行を含めない
    assert load_prompt(str(tmp_path / "x.py")) == "line1\nline2"


def test_load_prompt_without_trailing_newline(tmp_path):
    # エディタが末尾改行を消しても本文は不変（removesuffix は無ければ何もしない）
    (tmp_path / "y.md").write_text("body", encoding="utf-8")
    assert load_prompt(str(tmp_path / "y.py")) == "body"


def test_load_prompt_preserves_internal_blank_lines(tmp_path):
    (tmp_path / "z.md").write_text("a\n\nb\n", encoding="utf-8")
    assert load_prompt(str(tmp_path / "z.py")) == "a\n\nb"


def test_load_prompt_normalizes_crlf(tmp_path):
    # core.autocrlf 環境で checkout された .md は CRLF になりうる。
    # 行末 \r がプロンプト本文に混入してはいけない（LLM入力のバイト同一性）。
    (tmp_path / "c.md").write_bytes(b"line1\r\nline2\r\n")
    assert load_prompt(str(tmp_path / "c.py")) == "line1\nline2"


def test_load_prompt_strips_bom(tmp_path):
    # 非エンジニアがメモ帳等で保存すると UTF-8 BOM が付くことがある。
    (tmp_path / "b.md").write_bytes("﻿本文\n".encode("utf-8"))
    assert load_prompt(str(tmp_path / "b.py")) == "本文"


def test_load_prompt_body_ending_with_newline(tmp_path):
    # 本文を改行で終えたい場合は末尾に空行を1つ余分に置く（= 末尾 \n\n）。
    (tmp_path / "n.md").write_text("body\n\n", encoding="utf-8")
    assert load_prompt(str(tmp_path / "n.py")) == "body\n"


def test_load_prompt_missing_file_raises_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="プロンプト本文ファイルが見つかりません"):
        load_prompt(str(tmp_path / "nope.py"))
