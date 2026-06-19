"""AIエージェントシステム - FastAPI バックエンド（アプリ初期化）

エンドポイントの実体は routers/ 配下にドメイン別で配置している。
ここはログ設定・lifespan・CORS・例外ハンドラ・ルーター登録のみを持つ。
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .core.settings import get_settings
from .core.logging import slog
from .infra.repositories.proposal_artifact_repository import ProposalArtifactRepository
from .routers import ALL_ROUTERS
from .stores import cleanup_all


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    """定期的な一時ストアのクリーンアップ

    pptxgen(node) の依存導入は mcp-skills-server の起動時処理へ移設（D-10）。
    """
    async def _periodic_cleanup():
        while True:
            await asyncio.sleep(600)  # 10分ごと
            cleanup_all()
            ProposalArtifactRepository.cleanup()
    task = asyncio.create_task(_periodic_cleanup())
    yield
    task.cancel()


def _get_git_hash() -> str:
    """現在のコミットハッシュを取得

    環境変数 GIT_SHA があれば優先する（デプロイ環境では git が無い・
    .git を含めない場合があるため）。subprocess はフォールバック。
    """
    import os

    env_sha = os.getenv("GIT_SHA", "").strip()
    if env_sha:
        return env_sha
    try:
        import subprocess
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            text=True, timeout=5,
        ).strip()
    except Exception:
        return "unknown"


_GIT_HASH = _get_git_hash()

# アプリケーション初期化
app = FastAPI(
    title="オフィス家具メーカー AIエージェントシステム",
    description="職種別エージェントと専用機能（画像編集・市場調査等）のAPI",
    version="0.2.0",
    lifespan=_lifespan,
)

# CORS設定
settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# バリデーションエラーハンドラー
@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    slog("api:validation:error", exc.errors())
    return JSONResponse(
        status_code=422, content={"detail": exc.errors(), "body": exc.body}
    )


@app.get("/")
async def health_check():
    """ヘルスチェック"""
    return {"status": "healthy", "version": "0.2.0", "git_hash": _GIT_HASH}


for router in ALL_ROUTERS:
    app.include_router(router)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
