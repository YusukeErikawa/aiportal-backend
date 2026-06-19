"""Web調査サービス - 業界ニュース・IR情報・企業HP取得

- 業界ニュース : Gemini 2.0 Flash + Google Search grounding
- IR情報       : EDINET API（金融庁 / 無料・登録不要 / 上場企業のみ）
- 企業HP       : Webスクレイピング（requests + BeautifulSoup4）→ gpt-4.1 要約
"""

from __future__ import annotations

import re

import requests

from ..core.logging import slog, slog_error
from ..core.settings import get_settings
from ..infra.openai_client import get_azure_responses_client

def _gemini_error_message(label: str, e: Exception) -> str:
    """Gemini APIエラーをユーザー向けのメッセージに変換する。"""
    msg = str(e)
    if "429" in msg or "RESOURCE_EXHAUSTED" in msg or "free_tier" in msg:
        return f"（{label}：Gemini APIの無料プラン上限に達しています。有料プランへの切り替えが必要です）"
    if "API_KEY" in msg or "invalid" in msg.lower():
        return f"（{label}：Gemini APIキーが無効です）"
    return f"（{label}の取得に失敗しました）"


_SCRAPE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; OkamuraResearchBot/1.0; +https://okamura.co.jp)",
    "Accept-Language": "ja,en;q=0.9",
}


def _extract_grounding_sources(response) -> str:
    """Gemini の検索グラウンディングのメタデータから参照元URL一覧を Markdown で返す。

    モデルが本文に書く出典は捏造され得るため、実際に検索でグラウンディングされた
    URL（grounding_chunks）を正として「参照元」セクションを付与する。
    """
    try:
        candidates = getattr(response, "candidates", None) or []
        if not candidates:
            return ""
        meta = getattr(candidates[0], "grounding_metadata", None)
        if not meta:
            return ""
        chunks = getattr(meta, "grounding_chunks", None) or []
        seen: set[str] = set()
        lines: list[str] = []
        for ch in chunks:
            web = getattr(ch, "web", None)
            if not web:
                continue
            uri = getattr(web, "uri", "") or ""
            title = (getattr(web, "title", "") or uri).strip()
            if not uri or uri in seen:
                continue
            seen.add(uri)
            lines.append(f"- [{title}]({uri})")
        if not lines:
            return ""
        return "\n\n## 参照元（Google検索）\n" + "\n".join(lines)
    except Exception as e:
        slog("research:grounding:extract-failed", repr(e))
        return ""


# 出典チップの挿入位置を後ろにずらす対象（文末句読点）。
_TRAILING_PUNCT = "。．.！!？?、，,"


def _advance_past_punct(text_bytes: bytes, end: int) -> int:
    """バイトオフセット end の直後に続く文末句読点をまたいで位置を後ろへ進める。

    grounding の end_index が句点の手前を指すケースで、出典チップが句読点より前に
    入らないようにするための補正。UTF-8 のマルチバイト境界を考慮する。
    """
    while end < len(text_bytes):
        ch = text_bytes[end:end + 4].decode("utf-8", errors="ignore")[:1]
        if ch and ch in _TRAILING_PUNCT:
            end += len(ch.encode("utf-8"))
        else:
            break
    return end


def _annotate_with_citations(response) -> tuple[str, int]:
    """grounding_supports を使い、各根拠セグメントの末尾に出典チップ（Markdownリンク）を挿入する。

    Gemini は「どの文をどのソースが裏付けたか」を grounding_supports（バイトオフセット）で
    返すので、それを使って本文中に出典リンクを差し込む。
    返り値: (注釈付きテキスト, 挿入した件数)
    """
    text = response.text or ""
    try:
        meta = response.candidates[0].grounding_metadata
        chunks = list(getattr(meta, "grounding_chunks", None) or [])
        supports = list(getattr(meta, "grounding_supports", None) or [])
    except Exception:
        return text, 0
    if not chunks or not supports:
        return text, 0

    text_bytes = text.encode("utf-8")
    insertions: list[tuple[int, str]] = []
    for sup in supports:
        seg = getattr(sup, "segment", None)
        end = getattr(seg, "end_index", None) if seg is not None else None
        if end is None:
            continue
        # grounding の end_index は文末句読点の手前を指すことがあり、そのまま挿入すると
        # 「本文[出典]。」と句点が出典の後ろに残って不自然になる。句読点をまたいで後ろにずらす。
        end = _advance_past_punct(text_bytes, max(0, min(end, len(text_bytes))))
        idxs = getattr(sup, "grounding_chunk_indices", None) or []
        links: list[str] = []
        seen: set[str] = set()
        for i in idxs[:3]:  # 1セグメントあたり最大3チップ
            if 0 <= i < len(chunks):
                web = getattr(chunks[i], "web", None)
                if not web:
                    continue
                uri = getattr(web, "uri", "") or ""
                title = (getattr(web, "title", "") or uri).strip()
                if uri and uri not in seen:
                    seen.add(uri)
                    safe_title = title.replace("[", "").replace("]", "").replace("\n", " ")
                    links.append(f"[{safe_title}]({uri})")
        if links:
            insertions.append((end, " " + " ".join(links)))

    if not insertions:
        return text, 0

    # 末尾から挿入してバイトオフセットのズレを防ぐ
    insertions.sort(key=lambda x: x[0], reverse=True)
    for end, md in insertions:
        end = max(0, min(end, len(text_bytes)))
        text_bytes = text_bytes[:end] + md.encode("utf-8") + text_bytes[end:]
    return text_bytes.decode("utf-8", errors="ignore"), len(insertions)


# ──────────────────────────────────────────────────────────────────────────────
# 業界ニュース（Gemini + Google Search grounding）
# ──────────────────────────────────────────────────────────────────────────────

def get_industry_news(company: str, period: str = "1y", keywords: str = "", location: str = "", extra_instruction: str = "") -> str:
    """Gemini Google Search grounding で業界ニュースを取得・整理する。"""
    settings = get_settings()

    if not settings.gemini_api_key:
        return "（Gemini APIキーが設定されていません）"

    period_map = {"3m": "直近3か月", "6m": "直近6か月", "1y": "直近1年"}
    # マップにない値（カスタム入力）はそのまま使う
    period_label = period_map.get(period, period) or "直近1年"
    keyword_clause = f"\n特に「{keywords}」に関する情報を優先してください。" if keywords.strip() else ""
    extra_clause = f"\n\n追加の指示：{extra_instruction.strip()}" if extra_instruction.strip() else ""
    company_label = f"{company}（{location}）" if location else company

    prompt = (
        f"以下の企業が属する業界のトップ企業（3〜5社）の{period_label}の主要ニュースを"
        f"Google検索で調べ、営業担当者の商談準備に役立つ形でまとめてください。\n\n"
        f"調査対象企業: {company_label}{keyword_clause}{extra_clause}\n\n"
        "【厳守事項（事実性）】\n"
        "- Google検索で実際に確認できた事実のみを書く。検索で裏付けが取れない情報は推測で補完しない。\n"
        "- 検索で裏付けが取れない情報は書かない。出典リンクは各記述に自動付与されるため、本文に出典表記（〔〕や媒体名・URL）は書かない。\n"
        "- 発表日・数値は検索で確認できたものだけを記載し、曖昧な場合は断定せず「（時期未確認）」とする。\n"
        "- 確認できない項目は「（確認できず）」と明記する。\n\n"
        "手順:\n"
        f"1. {company_label}の業界・セクターを特定する\n"
        "2. その業界のトップ企業を3〜5社特定する\n"
        f"3. 各社の{period_label}の主要ニュース（移転・採用・DX・経営戦略・サステナ等）を調べる\n"
        "4. 商談準備の観点で整理する\n\n"
        "出力形式（マークダウン）:\n"
        "## 業界概要\n"
        "## 業界トップ企業の動向\n"
        "## 業界全体のトレンド（3〜5点）\n"
        "## 商談への示唆"
    )

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.gemini_api_key)
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                tools=[types.Tool(google_search=types.GoogleSearch())],
                temperature=0.1,
            ),
        )
        result, n_cite = _annotate_with_citations(response)
        if n_cite == 0:
            result += _extract_grounding_sources(response)
        slog("research:news:ok", {"company": company, "chars": len(result), "citations": n_cite})
        return result
    except Exception as e:
        slog_error("research:news:error", repr(e))
        return _gemini_error_message("業界ニュース", e)


# ──────────────────────────────────────────────────────────────────────────────
# IR情報（Gemini Google Search grounding）
# ※ EDINET API は 2025年以降 APIキー必須となったため Gemini Search に統一
# ──────────────────────────────────────────────────────────────────────────────

def get_ir_info(company: str, location: str = "", extra_instruction: str = "") -> str:
    """Gemini Google Search grounding でIR情報（決算・開示情報）を取得する。"""
    settings = get_settings()

    if not settings.gemini_api_key:
        return "（Gemini APIキーが設定されていません）"

    company_label = f"{company}（{location}）" if location else company
    prompt = (
        f"{company_label}のIR情報をGoogle検索で調べてください。\n\n"
        "【厳守事項（事実性）】\n"
        "- Google検索で実際に確認できた事実のみを書く。推測や一般論で数値・日付を補完しない。\n"
        "- 検索で裏付けが取れない情報は書かない。出典リンクは各記述に自動付与されるため、本文に出典表記（〔〕や媒体名・URL）は書かない。\n"
        "- 確認できない項目・数値・日付は「（確認できず）」と明記し、断定しない。\n"
        "- 非上場・情報非公開の場合はその旨を明記する。\n\n"
        "以下の3項目に絞って、それぞれ具体的な数値・内容を含めてまとめてください：\n\n"
        "## 直近の決算\n"
        "・最新の決算期・売上高・営業利益・純利益\n"
        "・前年比の増減（%）\n"
        "・セグメント別の状況（主要なもの）\n\n"
        "## 中期経営計画\n"
        "・計画の期間と名称\n"
        "・売上・利益の数値目標\n"
        "・重点施策・方向性（3点以内で簡潔に）\n\n"
        "## 役員人事\n"
        "・直近の代表取締役・社長の氏名と就任時期\n"
        "・最近1〜2年以内の主な役員変更（あれば）\n\n"
        "本文に出典表記（〔〕や媒体名・URL）は書かないでください（出典リンクは自動付与されます）。見つからない項目は「（確認できず）」と明記してください。"
        + (f"\n\n追加の指示：{extra_instruction.strip()}" if extra_instruction.strip() else "")
    )

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=settings.gemini_api_key)
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
            config=types.GenerateContentConfig(
                tools=[types.Tool(google_search=types.GoogleSearch())],
                temperature=0.1,
            ),
        )
        result, n_cite = _annotate_with_citations(response)
        if n_cite == 0:
            result += _extract_grounding_sources(response)
        slog("research:ir:ok", {"company": company, "chars": len(result), "citations": n_cite})
        return result
    except Exception as e:
        slog_error("research:ir:error", repr(e))
        return _gemini_error_message("IR情報", e)


# ──────────────────────────────────────────────────────────────────────────────
# 企業HP（スクレイピング → gpt-4.1 要約）
# ──────────────────────────────────────────────────────────────────────────────

def _find_company_urls(company: str, gemini_api_key: str, limit: int = 3) -> list[str]:
    """Gemini Search で企業の公式サイトURL候補を可能性が高い順に取得する。

    LLM は誤ったドメインを推測することがあるため、単一に絞らず候補を複数返す。
    呼び出し側で到達確認を行い、取得できたものを採用する。
    """
    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=gemini_api_key)
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=(
                f"{company}の公式WebサイトのURLを、可能性が高い順に最大{limit}個、"
                "URLだけを改行区切りで出力してください。説明は不要です。"
            ),
            config=types.GenerateContentConfig(
                tools=[types.Tool(google_search=types.GoogleSearch())]
            ),
        )
        text = response.text or ""
        urls: list[str] = []
        seen_hosts: set[str] = set()
        for raw in re.findall(r"https?://[^\s\"'<>]+", text):
            url = raw.rstrip(",.。、)）")
            host = re.sub(r"^https?://", "", url).split("/")[0].lower()
            if host in seen_hosts:
                continue
            seen_hosts.add(host)
            urls.append(url)
            if len(urls) >= limit:
                break
        return urls
    except Exception as e:
        slog_error("research:url-search:error", repr(e))
        return []


def _is_safe_url(url: str) -> bool:
    """SSRF対策：DNS解決後のIPアドレスを検証し内部リソースへのアクセスを拒否する。

    文字列チェックだけでは DNS リバインディングで回避できるため、
    socket.getaddrinfo で実際に解決されるIPをすべて検証する。
    Azure メタデータサービス（169.254.169.254）や RFC1918 プライベートIPも遮断。
    """
    import ipaddress
    import socket
    from urllib.parse import urlparse

    try:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return False

        hostname = parsed.hostname
        if not hostname:
            return False

        # DNS解決して解決先IPをすべて検証（DNSリバインディング対策）
        try:
            addr_infos = socket.getaddrinfo(hostname, None)
        except socket.gaierror as e:
            slog("research:ssrf:dns-failed", {"hostname": hostname}, repr(e))
            return False

        for info in addr_infos:
            ip_str = info[4][0]
            try:
                addr = ipaddress.ip_address(ip_str)
                if (addr.is_private or addr.is_loopback or
                        addr.is_link_local or addr.is_multicast or
                        addr.is_reserved or addr.is_unspecified):
                    slog("research:ssrf:blocked", {"hostname": hostname, "ip": str(addr)})
                    return False
            except ValueError:
                slog("research:ssrf:parse-failed", {"ip": ip_str})
                return False

        return True
    except Exception as e:
        slog("research:ssrf:error", repr(e))
        return False


def _scrape_text(url: str) -> str:
    """URLのHTMLからテキストを抽出する。SSRF対策済み。"""
    if not _is_safe_url(url):
        slog("research:scrape:blocked", {"url": url})
        return ""
    try:
        from bs4 import BeautifulSoup

        # allow_redirects=False でリダイレクト先を個別検証する
        resp = requests.get(url, headers=_SCRAPE_HEADERS, timeout=15, allow_redirects=False)

        # リダイレクトの場合は転送先URLも検証
        if resp.is_redirect:
            redirect_url = resp.headers.get("Location", "")
            if not redirect_url or not _is_safe_url(redirect_url):
                slog("research:scrape:redirect-blocked", {"url": url, "redirect_url": redirect_url})
                return ""
            resp = requests.get(redirect_url, headers=_SCRAPE_HEADERS, timeout=15, allow_redirects=False)

        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or "utf-8"

        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "header", "aside", "form", "noscript"]):
            tag.decompose()

        text = soup.get_text(separator="\n")
        lines = [ln.strip() for ln in text.splitlines() if len(ln.strip()) > 10]
        return "\n".join(lines[:400])
    except Exception as e:
        slog_error("research:scrape:error", {"url": url}, repr(e))
        return ""


def get_company_hp(company: str, location: str = "", extra_instruction: str = "") -> str:
    """企業HPをスクレイピングしてgpt-4.1で要約する。"""

    settings = get_settings()

    company_label = f"{company}（{location}）" if location else company
    candidates: list[str] = []
    if settings.gemini_api_key:
        candidates = _find_company_urls(company_label, settings.gemini_api_key)

    if not candidates:
        return f"（{company}の公式サイトURLを特定できませんでした）"

    # 候補を順に到達確認し、最初に取得できたURLを採用する
    url, raw = "", ""
    for candidate in candidates:
        text = _scrape_text(candidate)
        if text:
            url, raw = candidate, text
            break

    if not raw:
        # どれも自動取得できなかった → 候補リンクを提示してユーザーに委ねる
        links = "\n".join(f"- {u}" for u in candidates)
        return (
            f"## {company} 公式サイト候補\n\n"
            f"公式サイトの自動取得ができませんでした。以下の候補から確認してください。\n\n{links}"
        )

    client = get_azure_responses_client()

    prompt = (
        f"以下は {company} の公式Webサイト（{url}）から取得したテキストです。\n"
        "以下の3項目に絞って、それぞれ具体的な内容を抽出してください。\n\n"
        "## 企業理念のサマリ\n"
        "・経営理念・ミッション・ビジョン・バリューを簡潔にまとめる（3〜5文程度）\n"
        "・抽象的な言葉だけでなく、具体的なキーワードや特徴的な表現を含める\n\n"
        "## 直近のニュース\n"
        "・Webサイト上のプレスリリース・お知らせ・新着情報から最新3〜5件を列挙\n"
        "・各ニュースは「日付（あれば）＋タイトル＋1行概要」の形式で\n\n"
        "## 主要取引先\n"
        "・取引先・パートナー・導入企業として記載されている企業名を列挙\n"
        "・記載がない場合は「（記載なし）」と明記\n\n"
        "情報が見つからない項目は「（情報なし）」と明記してください。\n\n"
        + (f"追加の指示：{extra_instruction.strip()}\n\n" if extra_instruction.strip() else "")
        + f"テキスト:\n{raw[:8000]}"
    )

    try:
        # この環境は Responses API のみ対応（chat.completions は 404）
        response = client.responses.create(
            model=settings.azure_openai_deployment_name,
            input=prompt,
            max_output_tokens=4000,
        )
        summary = response.output_text or ""
        slog("research:hp:ok", {"url": url, "chars": len(summary)})
        return f"## {company} 公式サイト情報（{url}）\n\n{summary}"
    except Exception as e:
        slog_error("research:hp:error", repr(e))
        return _gemini_error_message("企業HP", e)


# ──────────────────────────────────────────────────────────────────────────────
# 収集データの総合分析（gpt-4.1）
# ──────────────────────────────────────────────────────────────────────────────

_SOURCE_LABELS = {
    "industry_news": "業界ニュース",
    "ir": "IR情報",
    "company_hp": "企業HP情報",
}


def analyze_research(company: str, results: dict[str, str], extra_instruction: str = "") -> dict | None:
    """収集した調査データを gpt-4.1 で分析し、商談準備コンテンツを生成する。

    Returns
    -------
    dict | None
        summary, insights, talk_examples, proposal_angles, risks を含む辞書。
        有効なデータがない場合は None を返す。
    """
    import json

    # エラーメッセージのみの場合は分析しない
    valid_parts = []
    for source, text in results.items():
        if text and not text.startswith("（"):
            label = _SOURCE_LABELS.get(source, source)
            valid_parts.append(f"【{label}】\n{text}")

    if not valid_parts:
        return None

    context = "\n\n".join(valid_parts)
    settings = get_settings()
    client = get_azure_responses_client()

    extra_clause = f"\n\n【ユーザーからの追加指示】\n{extra_instruction.strip()}" if extra_instruction.strip() else ""

    prompt = f"""あなたはオフィス家具メーカー「オカムラ」の営業支援AIです。
以下の調査データをもとに、{company}との商談準備に役立つ分析を生成してください。{extra_clause}

【厳守】下記の調査データに書かれている事実のみを根拠にする。データに無い数値・日付・出来事を創作・推測で補完しない。提案の切り口や示唆（仮説）は事実と区別できる表現にする。

【調査データ】
{context[:12000]}

以下のJSON形式のみで出力してください（コードブロック・マークダウン不要）:
{{
  "summary": "調査サマリー（150〜200字、オフィス家具提案の観点で重要なポイントを中心に）",
  "insights": [
    "商談機会・トレンドの示唆1",
    "商談機会・トレンドの示唆2",
    "商談機会・トレンドの示唆3",
    "商談機会・トレンドの示唆4",
    "商談機会・トレンドの示唆5"
  ],
  "talk_examples": [
    {{"trigger": "会話のきっかけ（短く）", "talk": "具体的なトーク例（1〜2文）"}},
    {{"trigger": "会話のきっかけ（短く）", "talk": "具体的なトーク例（1〜2文）"}},
    {{"trigger": "会話のきっかけ（短く）", "talk": "具体的なトーク例（1〜2文）"}}
  ],
  "proposal_angles": [
    {{"title": "提案タイトル1", "detail": "提案内容の説明（1〜2文）"}},
    {{"title": "提案タイトル2", "detail": "提案内容の説明（1〜2文）"}},
    {{"title": "提案タイトル3", "detail": "提案内容の説明（1〜2文）"}}
  ],
  "risks": [
    "注意点・リスク1",
    "注意点・リスク2",
    "注意点・リスク3"
  ]
}}"""

    try:
        # この環境は Responses API のみ対応（chat.completions は 404）
        response = client.responses.create(
            model=settings.azure_openai_deployment_name,
            input=prompt,
            max_output_tokens=8000,
        )
        raw = (response.output_text or "").strip()
        # コードブロックが含まれる場合は除去
        raw = re.sub(r"^```[a-z]*\n?", "", raw).rstrip("`").strip()
        analysis = json.loads(raw)
        slog("research:analyze:ok", {"company": company})
        return analysis
    except Exception as e:
        slog_error("research:analyze:error", repr(e))
        return None
