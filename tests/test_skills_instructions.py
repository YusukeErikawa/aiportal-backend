"""スキル指示文・スキル実体（mcp-skills-server/skills_lib）の回帰テスト

D-10 でスキル実体と指示文連結は mcp-skills-server へ分離した。
連結結果のゴールデンマスター（fixtures/skills_extra_instructions.txt との
バイト一致）は分離後も維持されることを skills_lib に対して検証する。
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

FIXTURES = Path(__file__).resolve().parent / "fixtures"

# mcp-skills-server は backend パッケージ外のため、パスを通して import する
_MCP_SERVER_DIR = Path(__file__).resolve().parents[2] / "mcp-skills-server"
if str(_MCP_SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(_MCP_SERVER_DIR))

import skills_lib  # noqa: E402
from mcp.server.fastmcp.exceptions import ToolError  # noqa: E402


def test_full_instructions_match_baseline():
    expected = (FIXTURES / "skills_extra_instructions.txt").read_text(encoding="utf-8")
    assert skills_lib.get_instructions_for(["slides", "email-review"]) == expected


def test_empty_skill_list_returns_empty():
    assert skills_lib.get_instructions_for([]) == ""


def test_single_skill_excludes_other_blocks():
    slides_only = skills_lib.get_instructions_for(["slides"])
    assert "generate_template_pptx.py" in slides_only
    assert "メール添削タスク" not in slides_only

    email_only = skills_lib.get_instructions_for(["email-review"])
    assert "メール添削タスク" in email_only
    assert "generate_template_pptx.py" not in email_only


def test_unknown_skill_is_ignored():
    with_unknown = skills_lib.get_instructions_for(["slides", "no-such-skill"])
    assert with_unknown == skills_lib.get_instructions_for(["slides"])


def test_skill_paths_filtering():
    paths = skills_lib.resolve_skill_paths(["slides"])
    assert [p.name for p in paths] == ["slides"]
    assert all(p.is_dir() for p in paths)


def test_skill_paths_all():
    names = {p.name for p in skills_lib.resolve_skill_paths(None)}
    assert names == {"slides", "email-review"}


def test_list_skills_reads_frontmatter():
    skills = {s["name"]: s["description"] for s in skills_lib.list_skills()}
    assert set(skills) == {"slides", "email-review"}
    assert skills["slides"]  # description が空でない


def test_load_skill_returns_skill_md():
    text = skills_lib.load_skill("slides")
    assert text.startswith("---")
    # エラーは "Error:" 文字列 return ではなく ToolError 送出（MCP の isError 応答）
    with pytest.raises(ToolError, match="unknown skill"):
        skills_lib.load_skill("no-such-skill")


def test_read_skill_resource_and_traversal_guard():
    text = skills_lib.read_skill_resource("slides", "references/diagram-patterns.md")
    assert text  # 正常系は中身が返る

    # スキルディレクトリ外への脱出は拒否する
    with pytest.raises(ToolError, match="outside"):
        skills_lib.read_skill_resource("slides", "../email-review/SKILL.md")


def test_run_skill_script_traversal_and_unknown_guard():
    with pytest.raises(ToolError, match="unknown skill"):
        skills_lib.run_skill_script("no-such-skill", "scripts/x.py")
    with pytest.raises(ToolError, match="scripts/"):
        skills_lib.run_skill_script("slides", "../../server.py")
    with pytest.raises(ToolError, match="not found"):
        skills_lib.run_skill_script("slides", "scripts/no-such-script.py")
    # 実行を許可するのは scripts/ 配下の .py のみ（ホワイトリスト）
    with pytest.raises(ToolError, match="scripts/"):
        skills_lib.run_skill_script("slides", "SKILL.md")
    with pytest.raises(ToolError, match=".py"):
        skills_lib.run_skill_script("slides", "scripts/__init__.txt")
