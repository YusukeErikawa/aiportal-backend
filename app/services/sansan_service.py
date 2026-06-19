"""SanSan 名刺検索API クライアント

マイ企業サジェスト用途に限定して、自分の名刺（range=me）から
companyName に部分一致する会社名候補を返す。

参考エンドポイント: https://api.sansan.com/v3.2/bizCards/search
認証: ヘッダー X-Sansan-Api-Key（必要に応じて Authorization: Bearer も併用）
"""

from __future__ import annotations

import logging

import requests

logger = logging.getLogger(__name__)


def search_my_companies(query: str, limit: int = 50) -> list[str]:
    """自分の名刺（range=me）から query に部分一致する会社名候補を返す。

    Parameters
    ----------
    query : str
        会社名の部分一致キーワード（2文字以上）。
    limit : int
        取得する名刺の最大件数（1〜300）。

    Returns
    -------
    list[str]
        重複を除いた会社名のリスト（順序維持）。未設定・失敗時は空リスト。
    """
    from ..core.settings import get_settings

    settings = get_settings()
    if not settings.sansan_api_key:
        logger.info("SanSan API key not configured; returning empty suggestions")
        return []

    q = (query or "").strip()
    if len(q) < 2:
        return []

    headers = {
        "Accept": "application/json",
        "X-Sansan-Api-Key": settings.sansan_api_key,
    }
    if settings.sansan_oauth_token:
        headers["Authorization"] = f"Bearer {settings.sansan_oauth_token}"

    params = {
        "range": "me",          # 自分の名刺のみ
        "limit": max(1, min(limit, 300)),
        "companyName": q,       # 部分一致
    }

    proxies = None
    if settings.sansan_proxy_url:
        proxies = {"http": settings.sansan_proxy_url, "https": settings.sansan_proxy_url}

    try:
        resp = requests.get(
            settings.sansan_api_url,
            headers=headers,
            params=params,
            proxies=proxies,
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        logger.warning("SanSan company search failed: q=%r, error=%s", q, e)
        return []

    # 名刺データから会社名を重複除去（順序維持）して抽出する
    seen: set[str] = set()
    companies: list[str] = []
    for card in data.get("data", []) or []:
        name = (card.get("companyName") or "").strip()
        if name and name not in seen:
            seen.add(name)
            companies.append(name)

    logger.info("SanSan company search: q=%r, companies=%d", q, len(companies))
    return companies
