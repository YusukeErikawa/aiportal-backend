"""チャット API（エージェント機構の共通基盤・職種が増えても不変）

全職種エージェントがこの汎用エンドポイントを通る。機能ごとの差分は
FunctionDef の capability（excel_export 等）で宣言され、ここに職種固有の
分岐は持たない。
"""
from __future__ import annotations

import asyncio
import json
import traceback

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from typing import Optional

from .. import artifact_context
from ..agents import get_agent, get_function_definition
from ..auth import current_user
from ..infra import oracle_db
from ..infra.repositories.chat_history_repository import (
    ChatHistoryError,
    ChatHistoryRepository,
    PermissionDenied,
)
from ..core.logging import slog
from ..core.settings import get_settings
from ..models import ChatMessage, ChatRequest, ChatResponse, ChatResult
from ..services.file_ingestion import ingest_files, split_text_by_tokens, PROPOSAL_CHUNK_TOKENS
from ..services.excel_service import create_excel, extract_tables_from_text
from ..stores import extract_pptx_from_text, put_artifact

router = APIRouter()


def _chat_result_to_response(
    result: ChatResult, agent_type: str, function_type: str
) -> dict:
    """ChatResult を API レスポンス用辞書に変換

    成果物は以下の順で集める:
    1. ChatResult.artifacts（エージェント実装やスキルスクリプトが
       リクエストスコープで回収したもの。混入の心配がない正規経路）
    2. フォールバック: 応答テキスト内の PPTX パス
    3. capability: FunctionDef.excel_export が立っている機能は
       応答テキスト内の表を Excel 化して添付
    """
    response_data = {
        "agent_type": agent_type,
        "function_type": function_type,
        "response": result.text,
        # usage_details が無いときは空 dict。空なら None にして応答から省略する
        # （response_model_exclude_none。0埋めの usage を返さない＝旧挙動に近い）
        "usage": result.usage or None,
    }

    artifacts: list[dict] = list(result.artifacts)

    # フォールバック: スクリプト経由で回収できなかった場合のみ、
    # 応答テキスト内のパスから PPTX を探す
    if not artifacts:
        artifacts.extend(extract_pptx_from_text(result.text))

    # capability: 応答テキスト内の表を Excel 化（finance_report 等が宣言）
    function_def = get_function_definition(function_type)
    if function_def is not None and function_def.excel_export:
        tables = extract_tables_from_text(result.text)
        if tables:
            excel_bytes = create_excel(tables, title="レポート")
            excel_id = put_artifact("excel", excel_bytes, title="レポート")
            artifacts.append({
                "type": "excel",
                "download_id": excel_id,
                "title": "レポート",
                "size": len(excel_bytes),
            })
            slog("chat:excel:generated", {
                "excel_id": excel_id, "tables": len(tables), "size": len(excel_bytes),
            })

    if artifacts:
        response_data["artifacts"] = artifacts

    return response_data


# プレゼンストーリー検討（提案の型）はツール呼び出しで構造化 proposal_diff を返す専用フロー。
# 他機能（汎用チャット基盤）には影響しない。
PROPOSAL_STORY_FUNCTION = "sales_presentation_story"


def _handle_proposal_story_chat(
    message: str, history_raw: list[dict], current_proposal_json: dict | None
) -> dict:
    """プレゼンストーリー検討の1往復。ツール呼び出しで response + proposal_diff を返す。"""
    from ..services.proposal_chat_service import (
        chat_for_proposal_story,
        build_presentation_story_system_prompt,
    )

    history_messages = [
        {"role": m["role"], "content": m.get("content", "")}
        for m in history_raw
        if m.get("role") in ("user", "assistant") and m.get("content")
    ]
    return chat_for_proposal_story(
        system_prompt=build_presentation_story_system_prompt(),
        user_message=message,
        history=history_messages,
        current_proposal_json=current_proposal_json,
    )


def _handle_proposal_story_multi(
    files: list[tuple[str, str]],
    user_message: str,
    history_raw: list[dict],
    current_proposal_json: dict | None,
) -> dict:
    """複数ファイルを1件ずつ独立に処理し、抽出結果(proposal_diff)を累積マージする。

    各ファイルにモデルが集中できるため、全文連結に比べてコンテキスト希釈を避けられる。
    ファイル本文は履歴に積まず、累積した proposal_json を文脈として引き継ぐ。
    """
    from ..services.proposal_chat_service import (
        chat_for_proposal_story,
        build_presentation_story_system_prompt,
    )

    system_prompt = build_presentation_story_system_prompt()
    history_messages = [
        {"role": m["role"], "content": m.get("content", "")}
        for m in history_raw
        if m.get("role") in ("user", "assistant") and m.get("content")
    ]

    accumulated: dict = current_proposal_json or {"customer": {}, "project": {}}
    accumulated.setdefault("customer", {})
    accumulated.setdefault("project", {})
    combined_diff: dict = {"customer": {}, "project": {}}
    last_response = ""

    for idx, (fname, text) in enumerate(files, 1):
        header = f"【アップロードファイル {idx}/{len(files)}: {fname}】"
        instruction = f"{user_message.strip()}\n\n" if user_message.strip() else ""
        result = chat_for_proposal_story(
            system_prompt=system_prompt,
            user_message=f"{instruction}{header}\n{text}",
            history=history_messages,
            current_proposal_json=accumulated,
        )
        diff = result["proposal_diff"]
        for sheet in ("customer", "project"):
            for fid, fdata in diff.get(sheet, {}).items():
                accumulated[sheet][fid] = fdata
                combined_diff[sheet][fid] = fdata
        last_response = result["response"]

    file_names = "、".join(f for f, _ in files)
    return {
        "response": f"📎 {len(files)}件のファイルを処理しました（{file_names}）\n\n{last_response}",
        "proposal_diff": combined_diff,
    }


@router.post("/api/chat", response_model=ChatResponse, response_model_exclude_none=True)
async def chat(request: ChatRequest, user: dict = Depends(current_user)):
    """チャットエンドポイント

    リクエストボディの検証は FastAPI の自動バリデーションに委ねる
    （不正な形式は main.py の RequestValidationError ハンドラで 422）。
    """
    slog("chat:request:start", {
        "agent_type": request.agent_type,
        "function_type": request.function_type,
    })

    try:
        # ── プレゼンストーリー検討: ツール呼び出しで proposal_diff を返す専用フロー ──
        if request.function_type == PROPOSAL_STORY_FUNCTION:
            room_id = await run_in_threadpool(
                _ensure_room, request.room_id, request.agent_type,
                request.function_type, user, request.message,
            )
            result = await run_in_threadpool(
                _handle_proposal_story_chat,
                request.message,
                [m.model_dump() for m in request.history],
                request.current_proposal_json,
            )
            response_data = {
                "agent_type": request.agent_type,
                "function_type": request.function_type,
                "response": result["response"],
                "proposal_diff": result["proposal_diff"],
            }
            response_data.update(
                await run_in_threadpool(
                    _persist_turn, room_id, user, request.message, result["response"]
                )
            )
            return response_data

        agent = get_agent(request.agent_type)
        # Oracle への同期 I/O（ルーム確保・履歴保存）もイベントループを
        # ブロックするため、agent.chat と同様にスレッドプールへ退避する
        room_id = await run_in_threadpool(
            _ensure_room,
            request.room_id, request.agent_type,
            request.function_type, user, request.message,
        )

        # 同期的な agent.chat はイベントループをブロックするため、
        # スレッドプールに退避して他リクエスト（画面表示・並行生成）の応答を維持する。
        result = await run_in_threadpool(
            agent.chat,
            function_type=request.function_type,
            user_input=request.message,
            context=request.context,
            history=request.history,
        )

        # 成果物回収・Excel 生成（CPU/ファイル I/O）もスレッドプールで実行
        response_data = await run_in_threadpool(
            _chat_result_to_response, result, request.agent_type, request.function_type
        )
        response_data.update(
            await run_in_threadpool(_persist_turn, room_id, user, request.message, result.text)
        )
        return response_data
    except PermissionDenied as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        # get_agent() の未知 agent_type 等（ドメイン層の検証）は 400
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        slog("chat:request:error", repr(e), traceback.format_exc())
        raise HTTPException(status_code=500, detail="内部エラーが発生しました。管理者に連絡してください。")


def _ensure_room(
    room_id: Optional[str], agent_type: str, function_type: str, user: dict, message: str
) -> Optional[str]:
    """永続化が有効なら room を確保して room_id を返す（無効なら None）

    指定 room_id が他ユーザー所有の場合は PermissionDenied が伝播する
    （エンドポイント側で 403 に変換）。
    """
    if not oracle_db.is_available():
        return None
    try:
        return ChatHistoryRepository.ensure_room(
            room_id=room_id,
            category_id=f"{agent_type}:{function_type}",
            user_oid=user["oid"],
            room_name=(message or "新しい会話")[:40],
        )
    except PermissionDenied:
        raise
    except ChatHistoryError:
        # ルーム確保失敗は応答を止めない（保存系はベストエフォート）
        return None


def _persist_turn(
    room_id: Optional[str], user: dict, user_message: str, assistant_text: str
) -> dict:
    """ユーザー発話とAI応答のペアを保存し、room_id/message_order を返す

    保存失敗時は slog に記録して空 dict を返す（応答の成功を優先。C-3a 方針）。
    """
    if not room_id:
        return {}
    try:
        order = ChatHistoryRepository.save_turn(
            room_id=room_id,
            user_oid=user["oid"],
            user_content=user_message,
            assistant_content=assistant_text,
        )
        return {"room_id": room_id, "message_order": order}
    except ChatHistoryError:
        # 詳細は repository 側で slog 済み
        return {"room_id": room_id}


def _sse_event(event: str, data: dict) -> str:
    """Server-Sent Events の1イベントを組み立てる"""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/api/chat/stream")
async def chat_stream(request: ChatRequest, user: dict = Depends(current_user)):
    """チャットのストリーミングエンドポイント（SSE）

    イベント:
    - delta: {"text": 増分テキスト}
    - done : 既存 /api/chat と同形のレスポンス（response/usage/artifacts）
    - error: {"detail": メッセージ}

    リクエストボディの検証は FastAPI の自動バリデーション（不正な形式は 422）。
    既存 /api/chat は互換のため残す（フロントはストリーム失敗時にフォールバック）。
    """
    slog("chat:stream:start", {
        "agent_type": request.agent_type,
        "function_type": request.function_type,
    })

    # ドメイン検証・ルーム確保はストリーム開始前に行い、通常の HTTP エラーで返す
    try:
        agent = get_agent(request.agent_type)
        room_id = await run_in_threadpool(
            _ensure_room,
            request.room_id, request.agent_type,
            request.function_type, user, request.message,
        )
    except PermissionDenied as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        # get_agent() の未知 agent_type 等（ドメイン層の検証）は 400
        raise HTTPException(status_code=400, detail=str(e))

    async def event_generator():
        # async 経路のため contextvars がそのまま流れる（スレッドブリッジ不要）
        collected = artifact_context.begin_collection()
        try:
            stream = agent.chat_stream(
                function_type=request.function_type,
                user_input=request.message,
                context=request.context,
                history=request.history,
            )
            async for kind, payload in stream:
                if kind == "delta":
                    yield _sse_event("delta", {"text": payload})
                elif kind == "done":
                    if collected:
                        payload.artifacts.extend(collected)
                    response_data = await run_in_threadpool(
                        _chat_result_to_response,
                        payload, request.agent_type, request.function_type,
                    )
                    response_data.update(
                        await run_in_threadpool(
                            _persist_turn, room_id, user, request.message, payload.text
                        )
                    )
                    yield _sse_event("done", response_data)
        except asyncio.CancelledError:
            # クライアント切断等のキャンセルは飲み込まず上位へ伝える
            raise
        except Exception as e:
            slog("chat:stream:error", repr(e), traceback.format_exc())
            yield _sse_event(
                "error", {"detail": "内部エラーが発生しました。管理者に連絡してください。"}
            )
        finally:
            artifact_context.end_collection()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/api/chat/with-file", response_model=ChatResponse, response_model_exclude_none=True)
async def chat_with_file(
    agent_type: str = Form(...),
    function_type: str = Form(...),
    message: str = Form(""),
    history: Optional[str] = Form(None),
    file: UploadFile = File(...),
    room_id: Optional[str] = Form(None),
    user: dict = Depends(current_user),
):
    """ファイルアップロード付きチャットエンドポイント（画像・埋め込み画像対応）"""
    try:
        content = await file.read()
        max_mb = get_settings().max_upload_mb
        if len(content) > max_mb * 1024 * 1024:
            raise HTTPException(status_code=413, detail=f"ファイルが大きすぎます（上限{max_mb}MB）")
        mime_type = file.content_type or ""
        filename = file.filename or "unknown"

        # 抽出＋トークン調整（長文はトークン上限内に要約して取り込み）。
        # PDF/docx 等のパースは CPU/ファイル I/O を伴うためスレッドプールで実行
        ingest = await run_in_threadpool(
            ingest_files, [(filename, content, mime_type)], overflow_policy="summarize"
        )
        if not ingest.context.strip():
            detail = ingest.notes[0] if ingest.notes else "ファイルからコンテンツを抽出できませんでした"
            raise HTTPException(status_code=400, detail=detail)

        chat_history = []
        if history:
            history_data = json.loads(history)
            chat_history = [ChatMessage(**msg) for msg in history_data]

        agent = get_agent(agent_type)
        # ファイル付きチャットも同一ルームの履歴に保存する（C-3a 契約）
        ensured_room_id = await run_in_threadpool(
            _ensure_room, room_id, agent_type, function_type, user, message or filename
        )

        result = await run_in_threadpool(
            agent.chat,
            function_type=function_type,
            user_input=message,
            context=ingest.context,
            history=chat_history,
        )

        response_data = await run_in_threadpool(
            _chat_result_to_response, result, agent_type, function_type
        )
        user_record = message or f"（ファイル添付: {filename}）"
        response_data.update(
            await run_in_threadpool(
                _persist_turn, ensured_room_id, user, user_record, result.text
            )
        )
        return response_data
    except PermissionDenied as e:
        raise HTTPException(status_code=403, detail=str(e))
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        slog("chat:with_file:error", repr(e), traceback.format_exc())
        raise HTTPException(status_code=500, detail="内部エラーが発生しました。管理者に連絡してください。")


@router.post("/api/chat/with-files", response_model=ChatResponse, response_model_exclude_none=True)
async def chat_with_files(
    agent_type: str = Form(...),
    function_type: str = Form(...),
    message: str = Form(""),
    history: Optional[str] = Form(None),
    files: list[UploadFile] = File(...),
    room_id: Optional[str] = Form(None),
    current_proposal_json: Optional[str] = Form(None),
    user: dict = Depends(current_user),
):
    """複数ファイル対応チャット。

    全ファイルを重複排除のうえ1つの文脈に結合し（長文はトークン上限内に要約）、
    通常チャットと同じ経路でエージェントに渡す。単一ファイルは /api/chat/with-file。
    上限: 件数（max_files）・1ファイル（max_upload_mb）・合計（max_total_upload_mb）。
    """
    if not files:
        raise HTTPException(status_code=400, detail="ファイルが添付されていません。")

    settings = get_settings()
    if len(files) > settings.max_files:
        raise HTTPException(
            status_code=400, detail=f"ファイル数が多すぎます（上限{settings.max_files}件）"
        )

    try:
        max_bytes = settings.max_upload_mb * 1024 * 1024
        total_limit = settings.max_total_upload_mb * 1024 * 1024
        new_files: list[tuple[str, bytes, str]] = []
        total = 0
        for uf in files:
            content = await uf.read()
            if len(content) > max_bytes:
                raise HTTPException(
                    status_code=413,
                    detail=f"ファイルが大きすぎます（上限{settings.max_upload_mb}MB）: {uf.filename}",
                )
            total += len(content)
            if total > total_limit:
                raise HTTPException(
                    status_code=413,
                    detail=f"合計サイズが大きすぎます（上限{settings.max_total_upload_mb}MB）",
                )
            new_files.append((uf.filename or "unknown", content, uf.content_type or ""))

        history_data = json.loads(history) if history else []
        file_names = "、".join(uf.filename or "unknown" for uf in files)

        # ── プレゼンストーリー検討: 欠落NG → 各ファイルを全文取り込み、チャンク単位で
        #    逐次マージ（要約しない）。proposal_diff を返す ──
        if function_type == PROPOSAL_STORY_FUNCTION:
            ingest = await run_in_threadpool(
                ingest_files, new_files, token_budget=10_000_000
            )
            extracted: list[tuple[str, str]] = []
            for f in ingest.files:
                if f.status not in ("ok", "truncated") or not f.text.strip():
                    continue
                chunks = split_text_by_tokens(f.text, PROPOSAL_CHUNK_TOKENS)
                if len(chunks) == 1:
                    extracted.append((f.filename, f.text))
                else:
                    extracted.extend(
                        (f"{f.filename}（{i}/{len(chunks)}）", ch)
                        for i, ch in enumerate(chunks, 1)
                    )
            if not extracted:
                detail = ingest.notes[0] if ingest.notes else "ファイルからコンテンツを抽出できませんでした"
                raise HTTPException(status_code=400, detail=detail)

            proposal_json = json.loads(current_proposal_json) if current_proposal_json else None
            ensured_room_id = await run_in_threadpool(
                _ensure_room, room_id, agent_type, function_type, user,
                message or "（ファイル添付）",
            )
            result = await run_in_threadpool(
                _handle_proposal_story_multi, extracted, message, history_data, proposal_json
            )
            response_data = {
                "agent_type": agent_type,
                "function_type": function_type,
                "response": result["response"],
                "proposal_diff": result["proposal_diff"],
            }
            response_data.update(
                await run_in_threadpool(
                    _persist_turn, ensured_room_id, user,
                    message or f"（ファイル添付: {file_names}）", result["response"],
                )
            )
            return response_data

        # ── その他の機能: 全ファイルを結合（長文は要約）して通常の agent.chat ──
        chat_history = [ChatMessage(**msg) for msg in history_data]
        ingest = await run_in_threadpool(
            ingest_files, new_files, overflow_policy="summarize"
        )
        if not ingest.context.strip():
            detail = ingest.notes[0] if ingest.notes else "ファイルからコンテンツを抽出できませんでした"
            raise HTTPException(status_code=400, detail=detail)

        agent = get_agent(agent_type)
        ensured_room_id = await run_in_threadpool(
            _ensure_room, room_id, agent_type, function_type, user,
            message or "（ファイル添付）",
        )

        result = await run_in_threadpool(
            agent.chat,
            function_type=function_type,
            user_input=message,
            context=ingest.context,
            history=chat_history,
        )

        response_data = await run_in_threadpool(
            _chat_result_to_response, result, agent_type, function_type
        )
        user_record = message or f"（ファイル添付: {file_names}）"
        response_data.update(
            await run_in_threadpool(
                _persist_turn, ensured_room_id, user, user_record, result.text
            )
        )
        return response_data
    except PermissionDenied as e:
        raise HTTPException(status_code=403, detail=str(e))
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        slog("chat:with_files:error", repr(e), traceback.format_exc())
        raise HTTPException(status_code=500, detail="内部エラーが発生しました。管理者に連絡してください。")
