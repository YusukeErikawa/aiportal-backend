"""リクエストスコープの成果物回収（contextvars）

スキルスクリプト（run_skill_script）が生成した成果物（PPTX等）を、
そのリクエストの ChatResult.artifacts に正確に紐づけるための仕組み。

以前は「直近5分以内にストアへ登録された全PPTX」を時刻ベースで走査していたため
並行リクエスト間で他人の成果物が混入し得た。contextvars によりリクエストごとに
独立した回収リストを持つことで混入を防ぐ。

依存なしのトップレベルモジュール（agents と skills の両方から import される。
skills → agents の import は循環になるため、ここに置く）。
"""
from __future__ import annotations

from contextvars import ContextVar
from typing import Optional

_collected: ContextVar[Optional[list[dict]]] = ContextVar(
    "collected_artifacts", default=None
)


def begin_collection() -> list[dict]:
    """成果物回収を開始し、回収先リストを返す

    呼び出し側（BaseAgent.chat）はこのリストへの参照を保持し、
    エージェント実行後に ChatResult.artifacts へ取り込む。
    スレッド境界を越える場合は contextvars.copy_context() で伝播させる
    （リスト本体は共有オブジェクトなので、別スレッドからの append も見える）。
    """
    collected: list[dict] = []
    _collected.set(collected)
    return collected


def add_artifact(artifact: dict) -> None:
    """現在のリクエストの回収リストに成果物を追加する（回収中でなければ no-op）"""
    collected = _collected.get()
    if collected is not None:
        collected.append(artifact)


def end_collection() -> None:
    """成果物回収を終了する"""
    _collected.set(None)
