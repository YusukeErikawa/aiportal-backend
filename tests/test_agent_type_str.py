"""AgentType str化（選択肢B）の回帰テスト

- ChatRequest/AgentInfo が未知の agent_type を Pydantic 層で弾かないこと
  （存在検証は router/service 層の get_agent() に寄せる＝循環import回避）
- 新しい職種が definitions パッケージの追加だけで発見されること
  （本番要件4.1「Agent=設定追加・Backend全面修正不要」の受け入れ基準）
"""
from __future__ import annotations

import sys
import textwrap

import pytest


def test_chat_request_accepts_arbitrary_agent_type_string():
    from app.models.api_models import ChatRequest

    req = ChatRequest(agent_type="hr", function_type="hr_x", message="hello")
    assert req.agent_type == "hr"


def test_function_type_enum_is_removed():
    import app.models.api_models as api_models

    assert not hasattr(api_models, "FunctionType")
    assert not hasattr(api_models, "AgentType")


def test_unknown_agent_type_raises_value_error_in_service_layer():
    from app.agents import get_agent

    with pytest.raises(ValueError):
        get_agent("hr-not-registered")


def test_new_agent_discovered_by_adding_definition_package(tmp_path):
    """definitions パッケージを1つ置くだけで新職種が発見されること"""
    pkg_root = tmp_path / "fake_definitions"
    hr_dir = pkg_root / "hr"
    hr_dir.mkdir(parents=True)
    (pkg_root / "__init__.py").write_text("", encoding="utf-8")
    (hr_dir / "__init__.py").write_text(
        textwrap.dedent(
            """
            from app.agents.agent_def import AgentDef, FunctionDef

            DEFINITION = AgentDef(
                agent_type="hr",
                agent_name="人事",
                agent_description="人事業務を支援します",
                system_prompt="あなたは人事アシスタントです。",
                functions=[
                    FunctionDef(
                        id="hr_recruit_plan",
                        name="採用計画",
                        description="採用計画の立案を支援します",
                        prompt_template="{user_input}{context}",
                    )
                ],
                skills=["slides"],
                sort_order=100,
            )
            """
        ),
        encoding="utf-8",
    )

    sys.path.insert(0, str(tmp_path))
    try:
        from app.agents.definition_source import PythonModuleSource

        definitions = PythonModuleSource(package="fake_definitions").get_definitions()
        assert [d.agent_type for d in definitions] == ["hr"]
        assert definitions[0].get_function("hr_recruit_plan") is not None
    finally:
        sys.path.remove(str(tmp_path))
        sys.modules.pop("fake_definitions", None)
        sys.modules.pop("fake_definitions.hr", None)
