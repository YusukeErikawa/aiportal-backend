"""バイナリ成果物ストア（BinaryArtifactStore・C-2a）

PPTX/Excel/画像の生成物をダウンロードIDで保持する。現実装はプロセス内 dict
（シングルワーカー前提・本番は uvicorn --workers 1）で、保存先決定後に
Oracle BLOB / Azure Blob 実装へ差し替える（C-2b）。
ワーカーは1つでも run_in_threadpool 等で複数スレッドからアクセスされるため、
threading.Lock で dict 操作を保護する。

store dict は非公開とし、業務側は put_artifact / get_artifact だけを使う
（直接 dict 操作を禁止することで保存先差し替えを可能にする）。
構造化アーティファクト（提案の型の JSON）は
infra/repositories/proposal_artifact_repository.py が担当（bytes 前提の
この API には載せない）。
"""
from __future__ import annotations

import io
import re
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Optional

from .core.logging import slog

_DOWNLOAD_ID_PATTERN = re.compile(r"[a-f0-9]{12}")

_TTL_SECONDS = 3600  # 1時間
_MAX_ENTRIES = 50

# kind（"pptx" / "excel" / "image"）ごとのプロセス内ストア
_STORES: dict[str, dict[str, dict]] = {
    "pptx": {},
    "excel": {},
    "image": {},
}

_store_lock = threading.Lock()


def is_valid_download_id(download_id: str) -> bool:
    """ダウンロードIDの形式（12桁hex）を検証する"""
    return bool(_DOWNLOAD_ID_PATTERN.fullmatch(download_id))


def new_download_id() -> str:
    """ストア登録用のダウンロードIDを発行する"""
    return uuid.uuid4().hex[:12]


def put_artifact(
    kind: str, data: bytes, *, title: str, mime_type: Optional[str] = None
) -> str:
    """成果物を保存してダウンロードIDを返す（BinaryArtifactStore の書き込みAPI）"""
    store = _STORES[kind]
    download_id = new_download_id()
    entry: dict = {"bytes": data, "title": title, "created_at": time.time()}
    if mime_type:
        entry["mime_type"] = mime_type
    with _store_lock:
        store[download_id] = entry
        _cleanup_locked(kind)
    return download_id


def get_artifact(kind: str, download_id: str) -> Optional[dict]:
    """成果物を取得する（存在しない・期限切れは None）"""
    with _store_lock:
        return _STORES[kind].get(download_id)


def _cleanup_locked(kind: str) -> None:
    """期限切れ＋上限超過のエントリを削除（古い順）。_store_lock 取得中に呼ぶこと"""
    store = _STORES[kind]
    cutoff = time.time() - _TTL_SECONDS
    expired = [k for k, v in list(store.items()) if v["created_at"] < cutoff]
    for k in expired:
        del store[k]
    if len(store) > _MAX_ENTRIES:
        sorted_keys = sorted(store, key=lambda k: store[k]["created_at"])
        for k in sorted_keys[: len(store) - _MAX_ENTRIES]:
            del store[k]


def cleanup(kind: str) -> None:
    """期限切れ＋上限超過のエントリを削除（古い順）"""
    with _store_lock:
        _cleanup_locked(kind)


def cleanup_all() -> None:
    """全 kind のクリーンアップ（lifespan の定期実行用）"""
    for kind in _STORES:
        cleanup(kind)


def count_slides(pptx_bytes: bytes) -> int:
    """PPTX 内のスライド数をカウント"""
    try:
        from pptx import Presentation as PptxPresentation

        prs = PptxPresentation(io.BytesIO(pptx_bytes))
        return len(prs.slides)
    except Exception as e:
        # スライド数は表示用メタデータのため 0 で継続（読み取り失敗は記録する）
        slog("stores:count_slides:error", repr(e))
        return 0


def store_pptx(pptx_bytes: bytes, title: str) -> dict:
    """PPTX をストアに登録し、artifact dict を返す"""
    presentation_id = put_artifact("pptx", pptx_bytes, title=title)
    return {
        "type": "pptx",
        "download_id": presentation_id,
        "title": title,
        "size": len(pptx_bytes),
        "slide_count": count_slides(pptx_bytes),
    }


def _is_allowed_artifact_path(pptx_path: Path) -> bool:
    """LLM 応答から抽出したパスが許可ディレクトリ配下かを検証する

    スキルスクリプト（generate_pptx 等）の成果物は一時ディレクトリ配下に
    書かれるため、tempfile.gettempdir() 配下のみ読み取りを許可する。
    LLM 出力由来のパスをそのまま read_bytes すると任意ファイル読み出しに
    なるため、resolve() 後に relative_to で構造的に検証する。
    """
    allowed_root = Path(tempfile.gettempdir()).resolve()
    try:
        pptx_path.resolve().relative_to(allowed_root)
        return True
    except (ValueError, OSError):
        return False


def extract_pptx_from_text(text: str) -> list[dict]:
    """LLM 応答テキストから PPTX ファイルパスを抽出し、一時ストアに登録する。

    SDK の agent.run() では、LLM が generate_pptx.py スクリプトを実行した結果として
    JSON（{"success": true, "path": "...", "size": N}）がテキスト内に含まれる場合がある。
    そのパスから PPTX を読み取り、ダウンロード可能な形にする。
    一時ディレクトリ配下以外のパスは読み取らない（任意ファイル読み出し対策）。
    """
    artifacts = []

    # テキスト内の PPTX ファイルパスを探す（generate_pptx.py の出力JSON or 直接パス）
    # パターン1: JSON 出力 {"success": true, "path": "..."}
    json_pattern = re.findall(r'\{[^{}]*"path"\s*:\s*"([^"]+\.pptx)"[^{}]*\}', text)
    # パターン2: 直接的なファイルパス
    path_pattern = re.findall(r'(?:^|[\s"])(/[^\s"]+\.pptx|[A-Za-z]:\\[^\s"]+\.pptx)', text)

    pptx_paths = list(set(json_pattern + path_pattern))

    for path_str in pptx_paths:
        pptx_path = Path(path_str)
        if not _is_allowed_artifact_path(pptx_path):
            slog("stores:pptx_from_text:path_blocked", {"path": path_str})
            continue
        if not pptx_path.exists():
            continue

        pptx_bytes = pptx_path.read_bytes()
        if not pptx_bytes:
            continue

        title = pptx_path.stem or "プレゼンテーション"
        artifact = store_pptx(pptx_bytes, title)
        artifacts.append(artifact)

        # 回収済みの一時ファイルを削除（skills/_maybe_store_pptx と同じ責務）。
        # 対象は _is_allowed_artifact_path 通過済み＝一時ディレクトリ配下に限られる
        try:
            pptx_path.unlink(missing_ok=True)
        except OSError as e:
            slog("stores:pptx_from_text:cleanup_failed", {"path": path_str}, repr(e))

        slog("stores:pptx_from_text:stored", {
            "id": artifact["download_id"], "path": path_str, "size": len(pptx_bytes),
        })

    return artifacts
