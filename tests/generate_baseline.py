"""リファクタ前の実装からベースライン fixture を生成した履歴スクリプト。

【注意】旧実装（*_agent.py / prompts/ / KNOWLEDGE_MAP / _EXTRA_INSTRUCTIONS）が
削除済みのため、main() の再実行はできない。fixtures/ は2026-06-11のリファクタ
時点の正解データとして固定されており、テストは SAMPLE_INPUT/SAMPLE_CONTEXT
定数のみをこのモジュールから参照する。

当時の実行方法（backend/ をカレントディレクトリにして）:
    venv/Scripts/python.exe -m tests.generate_baseline
"""
from __future__ import annotations

import json
from pathlib import Path

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"

# 置換ロジックの回帰を固定するため、波括弧・プレースホルダ文字列を含む入力を使う
SAMPLE_INPUT = "サンプル入力です。{context} や {user_input} のような波括弧 {x} も含む。"
SAMPLE_CONTEXT = "添付資料の内容（サンプル）。こちらにも {user_input} を含める。"


def main() -> None:
    from app.agents import AGENT_REGISTRY, get_all_agents_info
    from app.services.knowledge_service import KNOWLEDGE_MAP

    FIXTURES_DIR.mkdir(parents=True, exist_ok=True)

    # 1. /api/agents 相当（get_all_agents_info の出力）
    agents_info = get_all_agents_info()
    _dump("agents_info.json", agents_info)

    # 2. システムプロンプトと build_prompt の出力（context あり/なし）
    prompts: dict[str, dict] = {}
    for agent_type, agent_class in AGENT_REGISTRY.items():
        agent = agent_class()
        entry: dict = {"system_prompt": agent.system_prompt, "functions": {}}
        for func in agent.available_functions:
            fid = func["id"]
            entry["functions"][fid] = {
                "with_context": agent.build_prompt(fid, SAMPLE_INPUT, SAMPLE_CONTEXT),
                "no_context": agent.build_prompt(fid, SAMPLE_INPUT, None),
            }
        # 未知の function_type のフォールバック挙動も固定する
        entry["functions"]["__unknown__"] = {
            "with_context": agent.build_prompt("__unknown__", SAMPLE_INPUT, SAMPLE_CONTEXT),
            "no_context": agent.build_prompt("__unknown__", SAMPLE_INPUT, None),
        }
        prompts[agent_type.value] = entry
    _dump("prompts_baseline.json", prompts)

    # 3. ナレッジマッピング（function_type → knowledge サブディレクトリ）
    _dump("knowledge_map.json", KNOWLEDGE_MAP)

    # 4. スキル追加指示文（全スキル分の連結文字列。INSTRUCTIONS.md 分割後の
    #    連結結果がこれと一致することを検証する）
    from app.skills import get_extra_instructions

    (FIXTURES_DIR / "skills_extra_instructions.txt").write_text(
        get_extra_instructions(), encoding="utf-8"
    )
    print("  - skills_extra_instructions.txt")

    print(f"Baseline fixtures written to {FIXTURES_DIR}")


def _dump(name: str, data) -> None:
    path = FIXTURES_DIR / name
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=False),
        encoding="utf-8",
    )
    print(f"  - {name}: {path.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
