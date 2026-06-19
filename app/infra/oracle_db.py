# infra/oracle_db.py
# Oracle DB 接続基盤（D-6）。
# 基盤 aichat-backend の infra/table_storage.py の構造を Oracle に翻案:
# - 接続（プール）管理の一元化＋プロセス内キャッシュ（threading.Lock）
# - 初期化エラーのキャッシュ（毎リクエストで再初期化を試みない）
# - 業務側はこのモジュールの取得関数だけを使う
# - slog のタグ流儀（oracle:init:ok / oracle:init:error 等）
#
# D-9: ORACLE_DSN 未設定時は is_available()=False を返し、呼び出し側は
# 永続化をスキップする（graceful degradation）。
from __future__ import annotations

import threading
from typing import Any, Optional

from ..core.logging import slog
from ..core.settings import get_settings

_pool_lock = threading.Lock()
_cached_pool: Optional[Any] = None
_init_error: Optional[Exception] = None


def is_available() -> bool:
    """Oracle 永続化が利用可能か（DSN 設定済み かつ 初期化エラー未発生）"""
    return get_settings().oracle_enabled() and _init_error is None


def get_pool():
    """ConnectionPool を生成してプロセス内で再利用する。

    - 認証・接続方式の切り替えはここだけで完結させる
    - 初期化に失敗した場合はエラーをキャッシュし、以後は即時に raise する
    """
    global _cached_pool, _init_error

    with _pool_lock:
        if _cached_pool is not None:
            return _cached_pool

        if _init_error is not None:
            slog("oracle:init:reuse_error", repr(_init_error))
            raise _init_error

        settings = get_settings()
        if not settings.oracle_enabled():
            raise RuntimeError("ORACLE_DSN が未設定です（Oracle 永続化は無効）。")

        try:
            import oracledb

            # CLOB/BLOB を LOB ハンドルではなく str/bytes で直接取得する。
            # LOB ハンドルは接続がプールへ返却された後に .read() すると失敗するため
            # （fetchall() 後に with ブロックを抜けてから読むコードが壊れる）、
            # フェッチ時点で実体化させる
            oracledb.defaults.fetch_lobs = False

            _cached_pool = oracledb.create_pool(
                user=settings.oracle_user,
                password=settings.oracle_password,
                dsn=settings.oracle_dsn,
                min=settings.oracle_pool_min,
                max=settings.oracle_pool_max,
            )
            slog("oracle:init:ok", {"dsn": settings.oracle_dsn.split("@")[-1]})
            return _cached_pool
        except Exception as e:
            _init_error = e
            slog("oracle:init:error", repr(e))
            raise


def connection():
    """接続を取得する（with 文で使う。業務側はこの関数だけ使う想定）"""
    return get_pool().acquire()


def reset_for_tests() -> None:
    """テスト用: プールと初期化エラーのキャッシュをクリアする"""
    global _cached_pool, _init_error
    with _pool_lock:
        if _cached_pool is not None:
            try:
                _cached_pool.close()
            except Exception:
                pass
        _cached_pool = None
        _init_error = None
