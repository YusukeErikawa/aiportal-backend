"""機能プロンプトを同居 .md へ外出しする一回限りの移行スクリプト。

functions/<機能>.py の静的な `_PROMPT = "..."`（文字列リテラル）を <機能>.md に
書き出し、.py 側を `_PROMPT = load_prompt(__file__)` に置換する。これにより
プロンプト本文は Python を触らずテキストファイルだけで微修正できる。

動的構築（`_PROMPT` が文字列リテラルでない＝sales/presentation_story の
proposal_template 参照ビルダー）は .py のまま据え置く（スキップ）。

プロンプト本文はバイト同一を保つ（.md = 本文 + 末尾改行1つ、load_prompt が
末尾改行1つを除去して本文に戻す）。ゴールデンマスターで検証する。

実行（backend/ をカレントディレクトリにして）:
    venv/Scripts/python.exe -m tests.migrate_prompts_externalize
"""
from __future__ import annotations

import ast
from pathlib import Path

DEFINITIONS_DIR = Path(__file__).resolve().parent.parent / "app" / "agents" / "definitions"

_IMPORT_ANCHOR = "from ....agent_def import FunctionDef\n"
_IMPORT_WITH_LOADER = (
    "from ....agent_def import FunctionDef\n"
    "from ....function_loader import load_prompt\n"
)


def _find_prompt_assign(tree: ast.Module) -> ast.Assign | None:
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name) and target.id == "_PROMPT":
                return node
    return None


def externalize(py_path: Path) -> str:
    src = py_path.read_text(encoding="utf-8")
    tree = ast.parse(src)
    assign = _find_prompt_assign(tree)
    if assign is None:
        return "no _PROMPT"
    if not (isinstance(assign.value, ast.Constant) and isinstance(assign.value.value, str)):
        return "skip (dynamic)"

    prompt = assign.value.value

    md_path = py_path.with_suffix(".md")
    with open(md_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(prompt + "\n")

    assign_src = ast.get_source_segment(src, assign)
    assert assign_src and assign_src in src, f"_PROMPT 代入の原文抽出に失敗: {py_path}"
    new_src = src.replace(assign_src, "_PROMPT = load_prompt(__file__)", 1)
    new_src = new_src.replace(_IMPORT_ANCHOR, _IMPORT_WITH_LOADER, 1)

    with open(py_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(new_src)
    return "md+py"


def main() -> None:
    for py_path in sorted(DEFINITIONS_DIR.glob("*/functions/*.py")):
        if py_path.name == "__init__.py":
            continue
        result = externalize(py_path)
        print(f"  {result:14} {py_path.relative_to(DEFINITIONS_DIR.parent.parent)}")
    print("done")


if __name__ == "__main__":
    main()
