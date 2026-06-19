"""職種パッケージを「1機能=1ファイル」構造へ分割する一回限りの移行スクリプト。

旧構造:
    definitions/<職種>/
    ├── __init__.py   … _FUNCTIONS（メタデータの巨大インラインリスト）＋ DEFINITION
    └── prompts.py    … SYSTEM_PROMPT ＋ 各プロンプト ＋ FUNCTION_PROMPTS 辞書

新構造（複数社共同開発の単位＝機能。1機能=1ファイルで自己完結）:
    definitions/<職種>/
    ├── __init__.py   … DEFINITION（職種メタ＋functions 自動収集）
    ├── system.py     … SYSTEM_PROMPT（職種共通）
    └── functions/
        ├── __init__.py        … functions/*.py を自動収集（function_loader）
        └── <機能スラグ>.py     … FunctionDef（メタ＋プロンプト＋capability）＋ SORT_ORDER

プロンプト本文は ast.get_source_segment で原文（三連引用符の中身）を厳密に
取り出すため、内容はバイト単位で保たれる（ゴールデンマスターで検証）。

動的にプロンプトを構築する機能（sales_presentation_story）は import 深度の
調整が要るため自動生成から除外し、手書きする（_SKIP 参照）。

実行（backend/ をカレントディレクトリにして）:
    venv/Scripts/python.exe -m tests.migrate_functions_split [agent_type ...]
    （引数なしで全職種）
"""
from __future__ import annotations

import ast
import importlib
import pprint
import sys
from pathlib import Path

DEFINITIONS_DIR = Path(__file__).resolve().parent.parent / "app" / "agents" / "definitions"

# 自動生成から除外する機能（手書きで対応）。キーは (agent_type, slug)。
_SKIP: set[tuple[str, str]] = {("sales", "presentation_story")}


def _slug(agent_type: str, function_id: str) -> str:
    prefix = f"{agent_type}_"
    return function_id[len(prefix):] if function_id.startswith(prefix) else function_id


def _prompt_sources(prompts_src: str) -> dict[str, str]:
    """prompts.py の FUNCTION_PROMPTS を解析し function_id → プロンプト原文 を返す

    値が Name 参照（SUMMARIZE_PROMPT 等）の場合はその代入の右辺原文に解決する。
    値が文字列リテラルの場合はその原文をそのまま使う。
    Call（動的構築）は解決せず空文字を返す（呼び出し側で _SKIP 対象のはず）。
    """
    tree = ast.parse(prompts_src)

    # モジュール直下の代入: Name -> 右辺ノード（注釈付き AnnAssign にも対応）
    name_to_rhs: dict[str, ast.expr] = {}
    function_prompts_node: ast.Dict | None = None
    for node in tree.body:
        target = None
        value = None
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target, value = node.targets[0], node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            target, value = node.target, node.value
        if isinstance(target, ast.Name) and value is not None:
            name_to_rhs[target.id] = value
            if target.id == "FUNCTION_PROMPTS" and isinstance(value, ast.Dict):
                function_prompts_node = value

    if function_prompts_node is None:
        raise RuntimeError("FUNCTION_PROMPTS が見つかりません")

    result: dict[str, str] = {}
    for key_node, value_node in zip(function_prompts_node.keys, function_prompts_node.values):
        if not isinstance(key_node, ast.Constant) or not isinstance(key_node.value, str):
            continue
        function_id = key_node.value

        # 値が Name なら代入右辺へ解決
        resolved = value_node
        if isinstance(value_node, ast.Name) and value_node.id in name_to_rhs:
            resolved = name_to_rhs[value_node.id]

        if isinstance(resolved, ast.Call):
            result[function_id] = ""  # 動的構築（_SKIP で手当て）
            continue

        segment = ast.get_source_segment(prompts_src, resolved)
        result[function_id] = segment or ""

    return result


def _render_function_file(func, sort_order: int, prompt_source: str) -> str:
    """FunctionDef 1件分のモジュールソースを生成する"""
    lines: list[str] = []
    lines.append(f'"""{func.name}"""')
    lines.append("from ....agent_def import FunctionDef")
    lines.append("")
    lines.append(f"SORT_ORDER = {sort_order}")
    lines.append("")
    lines.append(f"_PROMPT = {prompt_source}")
    lines.append("")
    lines.append("FUNCTION = FunctionDef(")
    lines.append(f"    id={func.id!r},")
    lines.append(f"    name={func.name!r},")
    lines.append(f"    description={func.description!r},")
    if func.input_placeholder is not None:
        lines.append(f"    input_placeholder={func.input_placeholder!r},")
    if func.example_prompts is not None:
        lines.append("    example_prompts=[")
        for ex in func.example_prompts:
            lines.append(f"        {ex!r},")
        lines.append("    ],")
    if func.recommended_files is not None:
        lines.append(f"    recommended_files={func.recommended_files!r},")
    if func.tips is not None:
        lines.append(f"    tips={func.tips!r},")
    lines.append("    prompt_template=_PROMPT,")
    if func.excel_export:
        lines.append("    excel_export=True,")
    lines.append(")")
    lines.append("")
    return "\n".join(lines)


_FUNCTIONS_INIT = '''"""機能定義の自動収集（1機能=1ファイル・sort_order順）

このパッケージにファイルを1枚足すだけで機能が増える（ここへの追記は不要）。
各機能ファイルは ``FUNCTION``（FunctionDef）と ``SORT_ORDER``（int）を公開する。
"""
from ....function_loader import collect_functions

FUNCTIONS = collect_functions(__name__, __path__)
'''


def _render_agent_init(d) -> str:
    return f'''"""{d.agent_name}エージェント定義（1機能=1ファイル）

機能の追加・変更は functions/ にファイルを1枚置く（編集する）だけで完結する。
システムプロンプトは system.py、各機能は functions/<機能>.py にある。
"""
from ...agent_def import AgentDef
from .functions import FUNCTIONS
from .system import SYSTEM_PROMPT

DEFINITION = AgentDef(
    agent_type={d.agent_type!r},
    agent_name={d.agent_name!r},
    agent_description={d.agent_description!r},
    system_prompt=SYSTEM_PROMPT,
    functions=FUNCTIONS,
    skills={d.skills!r},
    implementation_key={d.implementation_key!r},
    sort_order={d.sort_order},
)
'''


def _write(path: Path, content: str) -> None:
    # BOM を付けず LF 改行で書く（fixture 比較の安定のため）
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)
    print(f"  write: {path.relative_to(DEFINITIONS_DIR.parent.parent)}")


def migrate_agent(agent_type: str) -> None:
    pkg_dir = DEFINITIONS_DIR / agent_type
    prompts_path = pkg_dir / "prompts.py"
    prompts_src = prompts_path.read_text(encoding="utf-8")

    module = importlib.import_module(f"app.agents.definitions.{agent_type}")
    definition = module.DEFINITION
    system_prompt = module.SYSTEM_PROMPT

    prompt_sources = _prompt_sources(prompts_src)

    functions_dir = pkg_dir / "functions"
    functions_dir.mkdir(exist_ok=True)
    _write(functions_dir / "__init__.py", _FUNCTIONS_INIT)

    # system.py
    _write(pkg_dir / "system.py", f'"""{definition.agent_name}エージェントのシステムプロンプト（職種共通）"""\nSYSTEM_PROMPT = {system_prompt!r}\n')

    # 各機能ファイル（DEFINITION.functions の順序で SORT_ORDER=(i+1)*10）
    for i, func in enumerate(definition.functions):
        slug = _slug(agent_type, func.id)
        if (agent_type, slug) in _SKIP:
            print(f"  skip (manual): {agent_type}/{slug}")
            continue
        prompt_source = prompt_sources.get(func.id, "")
        if not prompt_source:
            raise RuntimeError(f"{func.id} のプロンプト原文を解決できません（_SKIP 検討）")
        content = _render_function_file(func, (i + 1) * 10, prompt_source)
        _write(functions_dir / f"{slug}.py", content)

    # 職種 __init__.py を新形式へ・prompts.py 削除
    _write(pkg_dir / "__init__.py", _render_agent_init(definition))
    prompts_path.unlink()
    print(f"  delete: {prompts_path.relative_to(DEFINITIONS_DIR.parent.parent)}")


def main() -> None:
    agents = sys.argv[1:]
    if not agents:
        agents = sorted(
            p.name for p in DEFINITIONS_DIR.iterdir()
            if p.is_dir() and p.name != "__pycache__" and (p / "prompts.py").exists()
        )
    for agent_type in agents:
        print(f"[{agent_type}]")
        migrate_agent(agent_type)
    print("done")


if __name__ == "__main__":
    main()
