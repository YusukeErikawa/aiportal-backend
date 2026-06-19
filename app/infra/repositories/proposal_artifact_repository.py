# ============================================================
# infra/repositories/proposal_artifact_repository.py
# ============================================================
# 提案の型の構造化アーティファクト（facts / sheet_output / review の JSON）。
# バイナリ成果物（stores.py）とは性質が異なるため別リポジトリで扱う（C-2a）。
#
# 現実装はプロセス内 dict（シングルワーカー前提）。保存先決定後
# （C-1 追加確認事項）に Oracle（CLOB に JSON 保存）等へ差し替える。
# ワーカーは1つでも run_in_threadpool 等で複数スレッドからアクセスされるため、
# threading.Lock で dict 操作を保護する。
from __future__ import annotations

import threading
import time
from typing import Optional

_TTL_SECONDS = 3600  # 1時間
_MAX_ENTRIES = 50

_artifacts: dict[str, dict] = {}
_artifacts_lock = threading.Lock()


class ProposalArtifactRepository:

    @staticmethod
    def save(excel_id: str, payload: dict) -> None:
        """抽出パイプラインの成果物一式を保存する"""
        with _artifacts_lock:
            _artifacts[excel_id] = {**payload, "created_at": time.time()}
            ProposalArtifactRepository._cleanup_locked()

    @staticmethod
    def find(excel_id: str) -> Optional[dict]:
        with _artifacts_lock:
            return _artifacts.get(excel_id)

    @staticmethod
    def _cleanup_locked() -> None:
        """期限切れ＋上限超過のエントリを削除（古い順）。_artifacts_lock 取得中に呼ぶこと"""
        cutoff = time.time() - _TTL_SECONDS
        for k in [k for k, v in list(_artifacts.items()) if v["created_at"] < cutoff]:
            del _artifacts[k]
        if len(_artifacts) > _MAX_ENTRIES:
            sorted_keys = sorted(_artifacts, key=lambda k: _artifacts[k]["created_at"])
            for k in sorted_keys[: len(_artifacts) - _MAX_ENTRIES]:
                del _artifacts[k]

    @staticmethod
    def cleanup() -> None:
        """期限切れ＋上限超過のエントリを削除（古い順）"""
        with _artifacts_lock:
            ProposalArtifactRepository._cleanup_locked()
