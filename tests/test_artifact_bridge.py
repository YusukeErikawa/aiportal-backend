"""スキル成果物ブリッジ（contextvars 回収＋capability フラグ）のテスト

- リクエストスコープの成果物回収（並行リクエスト間で混入しないこと）
- _run_async のスレッド境界を越えて contextvars が伝播すること
- Excel 化が FunctionDef.excel_export フラグ駆動であること
"""
from __future__ import annotations

import threading

from app.models.api_models import ChatResult


class TestArtifactContext:
    def test_collection_lifecycle(self):
        from app import artifact_context as ac

        collected = ac.begin_collection()
        ac.add_artifact({"type": "pptx", "download_id": "abc"})
        assert collected == [{"type": "pptx", "download_id": "abc"}]
        ac.end_collection()

        # 回収終了後の add は no-op
        ac.add_artifact({"type": "pptx", "download_id": "xyz"})
        assert collected == [{"type": "pptx", "download_id": "abc"}]

    def test_add_without_begin_is_noop(self):
        from app import artifact_context as ac

        ac.add_artifact({"type": "pptx", "download_id": "orphan"})  # 例外にならない

    def test_isolation_between_concurrent_requests(self):
        """並行リクエスト（別スレッド・別コンテキスト）間で成果物が混入しないこと"""
        import contextvars

        from app import artifact_context as ac

        results: dict[str, list] = {}
        barrier = threading.Barrier(2)

        def request(name: str):
            collected = ac.begin_collection()
            barrier.wait()  # 2つのリクエストを同時進行させる
            ac.add_artifact({"download_id": name})
            barrier.wait()
            ac.end_collection()
            results[name] = collected

        threads = [
            threading.Thread(target=lambda n=n: contextvars.copy_context().run(request, n))
            for n in ("req1", "req2")
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert results["req1"] == [{"download_id": "req1"}]
        assert results["req2"] == [{"download_id": "req2"}]

    def test_propagation_across_run_async_thread_boundary(self):
        """_run_async が新スレッドで実行しても add_artifact が回収されること"""
        import asyncio

        from app import artifact_context as ac
        from app.agents.base import _run_async

        async def fake_agent_run():
            ac.add_artifact({"download_id": "from-thread"})
            return "ok"

        async def outer():
            # FastAPI 同様「実行中のイベントループがある」状況を再現し、
            # _run_async のスレッドプール経路を通す
            collected = ac.begin_collection()
            try:
                assert _run_async(fake_agent_run()) == "ok"
            finally:
                ac.end_collection()
            return collected

        collected = asyncio.run(outer())
        assert collected == [{"download_id": "from-thread"}]


class TestExcelExportFlag:
    def _result(self, text: str = "応答テキスト") -> ChatResult:
        return ChatResult(text=text, usage={})

    def test_excel_generated_for_flagged_function(self, monkeypatch):
        from app.routers import chat as chat_router

        monkeypatch.setattr(
            chat_router, "extract_tables_from_text", lambda text: [["dummy-table"]]
        )
        monkeypatch.setattr(
            chat_router, "create_excel", lambda tables, title: b"excel-bytes"
        )

        response = chat_router._chat_result_to_response(
            self._result(), "finance", "finance_report"
        )
        artifacts = response.get("artifacts", [])
        assert [a["type"] for a in artifacts] == ["excel"]

    def test_no_excel_for_unflagged_function(self, monkeypatch):
        from app.routers import chat as chat_router

        monkeypatch.setattr(
            chat_router, "extract_tables_from_text", lambda text: [["dummy-table"]]
        )

        response = chat_router._chat_result_to_response(
            self._result(), "finance", "finance_translation"
        )
        assert "artifacts" not in response

    def test_agent_artifacts_take_priority(self):
        from app.routers import chat as chat_router

        result = ChatResult(
            text="t", usage={}, artifacts=[{"type": "image", "download_id": "img1"}]
        )
        response = chat_router._chat_result_to_response(result, "common", "common_meeting_diagram")
        assert response["artifacts"] == [{"type": "image", "download_id": "img1"}]

    def test_time_based_pptx_scan_is_removed(self):
        """時刻ベースのストア走査（並行リクエスト混入の原因）が存在しないこと"""
        from app.routers import chat as chat_router

        assert not hasattr(chat_router, "_find_stored_pptx_artifacts")
