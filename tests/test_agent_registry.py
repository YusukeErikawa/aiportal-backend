"""エージェントレジストリ（切替後）の回帰テスト

agents/__init__.py が DefinitionSource 経由でレジストリを構築し、
implementation factory で実行クラスを解決することを検証する。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def test_get_all_agents_info_matches_baseline():
    from app.agents import get_all_agents_info

    expected = json.loads((FIXTURES / "agents_info.json").read_text(encoding="utf-8"))
    assert get_all_agents_info() == expected


def test_get_agent_returns_generic_for_standard_agents():
    from app.agents import get_agent
    from app.agents.generic_agent import GenericAgent

    agent = get_agent("legal")
    assert type(agent) is GenericAgent
    assert agent.agent_type == "legal"


def test_get_agent_returns_common_agent_for_common():
    from app.agents import get_agent
    from app.agents.common_agent import CommonAgent

    agent = get_agent("common")
    assert isinstance(agent, CommonAgent)
    assert agent.agent_type == "common"


def test_get_agent_accepts_enum_like_values():
    """移行期間中は AgentType enum（.value を持つ値）も受け付ける"""
    from app.agents import get_agent

    class _EnumLike:
        value = "sales"

    agent = get_agent(_EnumLike())
    assert agent.agent_type == "sales"


def test_get_agent_raises_for_unknown_type():
    from app.agents import get_agent

    with pytest.raises(ValueError):
        get_agent("no-such-agent")


def test_common_agent_build_prompt_is_definition_driven():
    """CommonAgent も GenericAgent の汎用 build_prompt を使うこと"""
    from app.agents import get_agent

    baseline = json.loads(
        (FIXTURES / "prompts_baseline.json").read_text(encoding="utf-8")
    )
    from tests.generate_baseline import SAMPLE_CONTEXT, SAMPLE_INPUT

    agent = get_agent("common")
    expected = baseline["common"]["functions"]["common_meeting_diagram"]
    assert (
        agent.build_prompt("common_meeting_diagram", SAMPLE_INPUT, SAMPLE_CONTEXT)
        == expected["with_context"]
    )
