"""市場動向調査 API（専用機能: MarketResearchPage 用）"""
from __future__ import annotations

import asyncio
import traceback

import requests
from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from ..auth import current_user
from ..core.settings import get_settings
from ..core.logging import slog
from ..services.research_service import (
    analyze_research,
    get_company_hp,
    get_industry_news,
    get_ir_info,
)
from ..services.sansan_service import search_my_companies

router = APIRouter()


class ResearchGatherRequest(BaseModel):
    company: str
    sources: list[str] = []
    period: str = "1y"
    keywords: str = ""
    extra_instruction: str = ""
    corporate_number: str = ""
    prefecture: str = ""
    city: str = ""
    skip_analysis: bool = False


class ResearchAnalyzeRequest(BaseModel):
    company: str
    results: dict[str, str]
    extra_instruction: str = ""


@router.get("/api/research/companies")
async def search_companies(name: str = "", user: dict = Depends(current_user)):
    if len(name.strip()) < 2:
        return {"corporations": [], "configured": False}
    settings = get_settings()
    if not settings.hojin_api_key:
        return {"corporations": [], "configured": False}
    try:
        # 同期 requests はイベントループをブロックするためスレッドプールへ退避
        resp = await run_in_threadpool(
            requests.get,
            "https://api.houjin-bangou.nta.go.jp/4/name",
            params={"applicationId": settings.hojin_api_key, "name": name.strip(),
                    "type": 12, "kind": "01", "unitType": "1", "mode": "2"},
            timeout=5,
        )
        if resp.status_code == 200:
            return {"corporations": (resp.json().get("corporations") or [])[:10], "configured": True}
        return {"corporations": [], "configured": True}
    except (requests.RequestException, ValueError) as e:
        # 接続失敗・JSON 不正は空リストで継続（graceful degradation）
        slog("research:company_search:error", repr(e), traceback.format_exc())
        return {"corporations": [], "configured": True}


@router.get("/api/sansan/my-companies")
async def sansan_my_companies(q: str = "", user: dict = Depends(current_user)):
    """SanSan 名刺（range=me）から会社名候補を返す（マイ企業サジェスト）。

    SANSAN_API_KEY 未設定時は configured=False で空リストを返す（graceful degradation）。
    同期 requests はイベントループをブロックするためスレッドプールへ退避する。
    """
    if not get_settings().sansan_api_key:
        return {"companies": [], "configured": False}
    companies = await run_in_threadpool(search_my_companies, q)
    return {"companies": companies, "configured": True}


@router.post("/api/research/gather")
async def research_gather(request: ResearchGatherRequest, user: dict = Depends(current_user)):
    if not request.company.strip():
        raise HTTPException(status_code=400, detail="company は必須です")
    location_parts = []
    if request.prefecture or request.city:
        location_parts.append(f"{request.prefecture}{request.city}")
    if request.corporate_number:
        location_parts.append(f"法人番号: {request.corporate_number}")
    location = "、".join(location_parts)

    # 各ソースの取得は同期 SDK（Gemini / Azure OpenAI / requests）のため
    # スレッドプールへ退避し、asyncio.gather で並列実行する
    tasks: dict[str, object] = {}
    if "industry_news" in request.sources:
        tasks["industry_news"] = run_in_threadpool(
            get_industry_news, request.company, request.period, request.keywords,
            location, extra_instruction=request.extra_instruction)
    if "ir" in request.sources:
        tasks["ir"] = run_in_threadpool(
            get_ir_info, request.company, location, extra_instruction=request.extra_instruction)
    if "company_hp" in request.sources:
        tasks["company_hp"] = run_in_threadpool(
            get_company_hp, request.company, location, extra_instruction=request.extra_instruction)

    results: dict[str, str] = {}
    if tasks:
        values = await asyncio.gather(*tasks.values())
        results = dict(zip(tasks.keys(), values))

    analysis = None
    if not request.skip_analysis:
        analysis = await run_in_threadpool(
            analyze_research, request.company, results,
            extra_instruction=request.extra_instruction)
    return {"company": request.company, "results": results, "analysis": analysis}


@router.post("/api/research/analyze")
async def research_analyze_only(request: ResearchAnalyzeRequest, user: dict = Depends(current_user)):
    if not request.results:
        return {"analysis": None}
    analysis = await run_in_threadpool(
        analyze_research, request.company, request.results,
        extra_instruction=request.extra_instruction)
    return {"analysis": analysis}
