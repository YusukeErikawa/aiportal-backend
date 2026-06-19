"""データ駆動エージェント定義の回帰テスト

リファクタ前の実装から生成したベースライン fixture（tests/fixtures/）と
新実装（AgentDef / DefinitionSource / GenericAgent）の出力が完全一致する
ことを検証する。

実行方法（backend/ をカレントディレクトリにして）:
    venv/Scripts/python.exe -m pytest tests/ -v
"""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

import pytest

from tests.generate_baseline import SAMPLE_CONTEXT, SAMPLE_INPUT

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _load(name: str):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def definitions():
    """PythonModuleSource が発見した全 AgentDef（表示順ソート済み）"""
    from app.agents.definition_source import PythonModuleSource

    return PythonModuleSource().get_definitions()


@pytest.fixture(scope="module")
def definitions_by_id(definitions):
    return {d.agent_type: d for d in definitions}


class TestDefinitionDiscovery:
    def test_discovers_all_nine_agents(self, definitions):
        ids = [d.agent_type for d in definitions]
        expected = [a["id"] for a in _load("agents_info.json")]
        assert ids == expected, "発見されたエージェントIDと表示順がベースラインと一致すること"

    def test_agent_types_are_unique(self, definitions):
        ids = [d.agent_type for d in definitions]
        assert len(ids) == len(set(ids))


class TestAgentsInfoCompatibility:
    """/api/agents 互換性: 定義から生成した info がベースラインと完全一致"""

    def test_agents_info_matches_baseline(self, definitions):
        actual = [d.to_info() for d in definitions]
        expected = _load("agents_info.json")
        assert actual == expected

    def test_agents_info_json_roundtrip_identical(self, definitions):
        # JSON 化した文字列レベルでも差分がないこと（キー順含む）
        actual = json.dumps(
            [d.to_info() for d in definitions], ensure_ascii=False, indent=2
        )
        expected = (FIXTURES / "agents_info.json").read_text(encoding="utf-8")
        assert actual == expected


class TestPromptCompatibility:
    """system_prompt / build_prompt の出力がベースラインと完全一致"""

    def test_system_prompts_match_baseline(self, definitions_by_id):
        from app.agents.generic_agent import GenericAgent

        baseline = _load("prompts_baseline.json")
        for agent_id, entry in baseline.items():
            agent = GenericAgent(definitions_by_id[agent_id])
            assert agent.system_prompt == entry["system_prompt"], agent_id

    def test_build_prompts_match_baseline(self, definitions_by_id):
        from app.agents.generic_agent import GenericAgent

        baseline = _load("prompts_baseline.json")
        for agent_id, entry in baseline.items():
            agent = GenericAgent(definitions_by_id[agent_id])
            for fid, expected in entry["functions"].items():
                assert agent.build_prompt(fid, SAMPLE_INPUT, SAMPLE_CONTEXT) == (
                    expected["with_context"]
                ), f"{agent_id}/{fid} (with_context)"
                assert agent.build_prompt(fid, SAMPLE_INPUT, None) == (
                    expected["no_context"]
                ), f"{agent_id}/{fid} (no_context)"

    def test_agent_metadata_matches_definition(self, definitions_by_id):
        from app.agents.generic_agent import GenericAgent

        for agent_id, d in definitions_by_id.items():
            agent = GenericAgent(d)
            assert agent.agent_type == d.agent_type
            assert agent.agent_name == d.agent_name
            assert agent.agent_description == d.agent_description
            assert agent.available_functions == [f.to_info() for f in d.functions]


class TestCapabilities:
    def test_excel_export_flags(self, definitions):
        flagged = {
            f.id for d in definitions for f in d.functions if f.excel_export
        }
        assert flagged == {"finance_report", "mfg_report"}

    def test_all_agents_have_current_equivalent_skills(self, definitions):
        # Phase 1 は挙動維持のため全エージェントに現行同等の全スキルを明示割当
        for d in definitions:
            assert d.skills == ["slides", "email-review"], d.agent_type

    def test_implementation_keys(self, definitions_by_id):
        assert definitions_by_id["common"].implementation_key == "common"
        for agent_id, d in definitions_by_id.items():
            if agent_id != "common":
                assert d.implementation_key == "generic", agent_id


class TestPlainData:
    """AgentDef はシリアライズ可能なプレーンデータであること（DB外部化の前提）"""

    def test_definitions_are_json_serializable(self, definitions):
        for d in definitions:
            json.dumps(asdict(d), ensure_ascii=False)

    def test_function_def_to_info_omits_unset_fields(self):
        from app.agents.agent_def import FunctionDef

        f = FunctionDef(id="x", name="X", description="desc")
        info = f.to_info()
        assert info == {"id": "x", "name": "X", "description": "desc"}
        assert "recommended_files" not in info
        assert "prompt_template" not in info
        assert "excel_export" not in info
