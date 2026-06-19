"""スキル統合 — MCP スキルサーバのクライアント（D-10）

スキル実体（SKILL.md / INSTRUCTIONS.md / scripts/）と実行系は mcp-skills-server/ に
分離した。backend は MCP_SKILLS_URL で指すサーバへ Streamable HTTP で接続する:

- create_skills_tool():       MCP 接続ツール（list_skills / load_skill /
                              read_skill_resource / run_skill_script を LLM に公開）
- get_instructions_for():     スキルの使い方指示（INSTRUCTIONS.md 連結）を HTTP で
                              取得してシステムプロンプトへ合成（TTL キャッシュ＋縮退）
- create_skills_middleware(): AgentDef.skills による least-privilege 検証と、
                              run_skill_script 結果からの PPTX 成果物回収

MCP_SKILLS_URL 未設定時はスキル機能のみ自動オフ（チャット本体は稼働継続）。
指示文の取得に失敗した場合は直近キャッシュ → 空文字（スキルなし）へ縮退する
（障害時方針 2.2 と同じ考え方）。
"""

from __future__ import annotations

import json
import threading
import time
import traceback
from pathlib import Path
from typing import Any

from agent_framework import FunctionInvocationContext, function_middleware

from ..core.settings import get_settings
from ..core.logging import slog

# 指示文キャッシュの TTL（秒）。環境変数 SKILLS_INSTRUCTIONS_CACHE_SECONDS で調整可能
_TTL_SECONDS = get_settings().skills_instructions_cache_seconds

_cache_lock = threading.Lock()
# キー: スキル名タプル（None=全スキルは ("*",)） → (指示文, 取得時刻)
_instructions_cache: dict[tuple[str, ...], tuple[str, float]] = {}

# skill 引数を取る（＝許可検証の対象になる）MCP ツール名
_SKILL_ARG_TOOLS = {"load_skill", "read_skill_resource", "run_skill_script"}


def _instructions_url() -> str:
    return get_settings().mcp_skills_url.rstrip("/") + "/skills/instructions"


def _mcp_endpoint_url() -> str:
    return get_settings().mcp_skills_url.rstrip("/") + "/mcp"


def _fetch_instructions(skill_names: list[str] | None) -> str | None:
    """MCP スキルサーバから指示文を取得する。失敗時は None"""
    import httpx

    params = {} if skill_names is None else {"names": ",".join(skill_names)}
    try:
        resp = httpx.get(_instructions_url(), params=params, timeout=5.0)
        resp.raise_for_status()
        return resp.text
    except Exception as e:
        slog("skills:instructions:fetch_error", repr(e))
        return None


def get_instructions_for(skill_names: list[str] | None) -> str:
    """許可スキルの使い方指示を MCP スキルサーバから取得して返す

    skill_names=None は全スキル。空リストおよび MCP_SKILLS_URL 未設定時は
    HTTP を呼ばず空文字（スキルなし）を返す。
    """
    if not get_settings().mcp_skills_enabled():
        return ""
    if skill_names is not None and not skill_names:
        return ""

    key = ("*",) if skill_names is None else tuple(sorted(skill_names))
    now = time.time()

    with _cache_lock:
        cached = _instructions_cache.get(key)
    if cached is not None and now - cached[1] < _TTL_SECONDS:
        return cached[0]

    text = _fetch_instructions(skill_names)
    if text is None:
        if cached is not None:
            # 取得失敗 → 直近キャッシュで稼働継続
            slog("skills:instructions:using_stale_cache", {"skills": key})
            return cached[0]
        # キャッシュも無い → スキルなしへ縮退（指示が無ければ LLM はスキルに言及しない）
        slog("skills:instructions:degraded_to_empty", {"skills": key})
        return ""

    with _cache_lock:
        _instructions_cache[key] = (text, now)
    return text


def create_skills_tool():
    """MCP スキルサーバへの接続ツールを生成する

    URL 未設定時は None（スキル機能オフ）。接続の確立・クローズは
    agent-framework が実行時に管理する。
    """
    if not get_settings().mcp_skills_enabled():
        return None
    from agent_framework import MCPStreamableHTTPTool

    return MCPStreamableHTTPTool(name="skills", url=_mcp_endpoint_url())


def create_skills_middleware(allowed_skills: list[str]):
    """スキルツール呼び出しを検証・後処理する function middleware を生成する

    - least-privilege: AgentDef.skills に無いスキルの呼び出しを拒否
      （MCP サーバは全スキルを公開しているため、エージェントごとの絞り込みは
      backend 側で行う）
    - run_skill_script の結果が PPTX 生成 JSON ならストア登録＋成果物回収
    """
    allowed = set(allowed_skills)

    @function_middleware
    async def skills_middleware(context: FunctionInvocationContext, call_next):
        fname = getattr(context.function, "name", "")
        if fname in _SKILL_ARG_TOOLS:
            skill = str(_extract_arguments(context).get("skill") or "")
            if skill not in allowed:
                slog(
                    "skills:guard:denied",
                    {"function": fname, "skill": skill, "allowed": sorted(allowed)},
                )
                context.result = (
                    f"Error: skill '{skill}' is not available for this agent. "
                    f"Available skills: {', '.join(sorted(allowed))}"
                )
                return  # call_next を呼ばない＝MCP サーバへ到達させない

        await call_next()

        if fname == "run_skill_script":
            context.result = _collect_pptx_artifacts(context.result)

    return skills_middleware


def _extract_arguments(context: FunctionInvocationContext) -> dict[str, Any]:
    """FunctionInvocationContext.arguments（BaseModel | Mapping）を dict に正規化する"""
    args = getattr(context, "arguments", None)
    if args is None:
        return {}
    if hasattr(args, "model_dump"):
        args = args.model_dump()
    try:
        return dict(args)
    except (TypeError, ValueError):
        return {}


def _collect_pptx_artifacts(result: Any) -> Any:
    """run_skill_script の結果から PPTX 成果物を回収する

    MCP ツールの結果は str またはコンテンツ（.text を持つ要素）のリストで返るため、
    両形に対応する。それ以外の型は素通しする。
    """
    if isinstance(result, str):
        return _maybe_store_pptx(result)
    if isinstance(result, list):
        for item in result:
            text = getattr(item, "text", None)
            if not isinstance(text, str):
                continue
            new_text = _maybe_store_pptx(text)
            if new_text != text:
                try:
                    item.text = new_text
                except (AttributeError, TypeError) as e:
                    # Content 型が将来 frozen になった場合のみ想定（現行 SDK は可変を実機確認済み）
                    slog("skills:pptx:result_rewrite_failed", type(item).__name__, repr(e))
        return result
    return result


def _maybe_store_pptx(output: str) -> str:
    """スクリプト出力が PPTX 生成結果の場合、ファイルをストアに登録する

    スクリプトは VM ローカルにファイルを書き JSON（path）を返すだけなので、
    ここで読み取ってストア登録し、リクエストスコープの成果物として回収する。
    MCP サーバと backend が同一ホストで動くこと（パス共有）が前提。

    スクリプト出力の path は LLM 生成コードの実行結果に由来するため、
    一時ディレクトリ配下のみ読み取りを許可する（任意ファイル読み出し対策）。
    回収（ストア登録）後の一時ファイルは backend の責務としてここで削除する。
    """
    from ..stores import _is_allowed_artifact_path, store_pptx

    try:
        data = json.loads(output)
    except (ValueError, TypeError):
        return output

    if not isinstance(data, dict) or not data.get("success"):
        return output

    pptx_path_str = data.get("path", "")
    if not pptx_path_str or not pptx_path_str.endswith(".pptx"):
        return output

    pptx_path = Path(pptx_path_str)
    if not _is_allowed_artifact_path(pptx_path):
        slog("skills:pptx:path_blocked", {"path": pptx_path_str})
        return output
    if not pptx_path.exists():
        return output

    try:
        pptx_bytes = pptx_path.read_bytes()
    except OSError as e:
        slog("skills:pptx:read_error", {"path": pptx_path_str}, repr(e), traceback.format_exc())
        return output

    title = data.get("title") or pptx_path.stem or "プレゼンテーション"
    artifact = store_pptx(pptx_bytes, title)

    # 回収済みの一時ファイルを削除（残すとテンポラリ領域に溜まり続ける）。
    # 上の _is_allowed_artifact_path 検証により対象は一時ディレクトリ配下に限られる
    try:
        pptx_path.unlink(missing_ok=True)
    except OSError as e:
        slog("skills:pptx:cleanup_failed", {"path": pptx_path_str}, repr(e))

    # このリクエストの ChatResult.artifacts へ回収させる（リクエストスコープ）
    from ..artifact_context import add_artifact
    add_artifact(artifact)

    slog(
        "skills:pptx:stored",
        {
            "id": artifact["download_id"],
            "path": pptx_path_str,
            "size": len(pptx_bytes),
        },
    )

    # スクリプト出力に download_id を追加して返す
    data["download_id"] = artifact["download_id"]
    return json.dumps(data, ensure_ascii=False)


def reset_instructions_cache_for_tests() -> None:
    """テスト用: 指示文キャッシュをクリアする"""
    with _cache_lock:
        _instructions_cache.clear()


__all__ = [
    "create_skills_middleware",
    "create_skills_tool",
    "get_instructions_for",
]
