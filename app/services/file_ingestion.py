"""ファイル取り込み共通モジュール。

複数ファイル＋履歴ファイルを受け取り、重複排除・テキスト化・トークン予算内への
調整を行って、LLM に渡す結合コンテキストを返す。

責務:
- ファイル内容の sha256 による重複排除（履歴ファイル含む）
- file_extraction によるテキスト化
- トークン量の見積り（tiktoken。無ければ日本語混在を考慮した粗い見積り）
- トークン予算超過時の戦略（overflow_policy）: truncate（切り詰め）/ summarize（要約）
- 欠落NGの用途（提案の型）向けに split_text_by_tokens でチャンク全処理を支援

将来（未実装）: 抽出済みテキストの永続キャッシュ、RAG。
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass, replace

from ..file_extract import extract_full_content

logger = logging.getLogger(__name__)

# 既定のトークン予算（ファイル文脈の上限）。安全弁であり、通常はこれを下回る。
DEFAULT_TOKEN_BUDGET = 100_000

# 要約時の1チャンク入力サイズ（トークン）。長文はこの単位で分割して要約する。
SUMMARIZE_INPUT_CHUNK_TOKENS = 8_000

# 提案の型などで「欠落なく全処理」する際の1チャンクサイズ（トークン）。
PROPOSAL_CHUNK_TOKENS = 12_000


def split_text_by_tokens(text: str, max_tokens: int) -> list[str]:
    """テキストを概算トークン数で分割する（段落境界を優先）。

    欠落なく全処理（チャンク処理）するための分割に使う。
    """
    max_chars = max(1000, int(max_tokens * 1.8))
    if len(text) <= max_chars:
        return [text]
    chunks: list[str] = []
    cur = ""
    for para in text.split("\n"):
        if len(para) > max_chars:
            # 長すぎる段落は強制分割
            if cur:
                chunks.append(cur)
                cur = ""
            for i in range(0, len(para), max_chars):
                chunks.append(para[i:i + max_chars])
            continue
        if cur and len(cur) + len(para) + 1 > max_chars:
            chunks.append(cur)
            cur = ""
        cur = f"{cur}\n{para}" if cur else para
    if cur:
        chunks.append(cur)
    return chunks


def summarize_to_fit(text: str, target_tokens: int) -> str:
    """長文を target_tokens 以内に収まるよう要約する（map-reduce）。

    各チャンクを LLM で要約し連結。なお収まらなければ最終パスで切り詰める。
    要約は情報を圧縮するため、欠落を許容できる用途（チャット等）で使う。
    """
    if estimate_tokens(text) <= target_tokens:
        return text
    from ..infra.openai_client import get_llm_client

    client = get_llm_client("extract")
    chunks = split_text_by_tokens(text, SUMMARIZE_INPUT_CHUNK_TOKENS)
    per = max(500, target_tokens // max(1, len(chunks)))
    summaries: list[str] = []
    for i, ch in enumerate(chunks, 1):
        try:
            s = client.complete(
                prompt=(
                    f"次の文書（部分 {i}/{len(chunks)}）を、後工程のAIが要点を漏れなく使えるよう"
                    f"日本語で要約してください。数値・固有名詞・日付・金額は保持し、約{per}トークン以内で。\n\n{ch}"
                ),
                system_prompt="あなたは文書要約の専門家です。事実を歪めず、要点を保持して圧縮します。",
                temperature=0.1,
                max_tokens=min(4096, per + 256),
            )
            summaries.append(s)
        except Exception as e:
            logger.warning("summarize chunk %d failed: %s", i, e)
            summaries.append(ch[: int(per * 1.8)])  # 失敗時は素の切り詰めで代替
    combined = "\n\n".join(summaries)
    if estimate_tokens(combined) > target_tokens:
        combined = combined[: int(target_tokens * 1.8)]
    return combined


@dataclass(frozen=True)
class IngestedFile:
    filename: str
    sha256: str
    size_bytes: int
    text: str
    est_tokens: int
    status: str  # ok | summarized | truncated | duplicate | failed | skipped


@dataclass(frozen=True)
class IngestResult:
    context: str
    files: tuple[IngestedFile, ...]
    est_tokens: int
    notes: tuple[str, ...]


def estimate_tokens(text: str) -> int:
    """テキストのトークン数を見積もる。tiktoken があれば使用、無ければ文字数ベース。"""
    if not text:
        return 0
    try:
        import tiktoken

        enc = tiktoken.get_encoding("o200k_base")
        return len(enc.encode(text))
    except Exception:
        # フォールバック: 日本語混在を考慮した粗い見積り（1トークン ≒ 1.8 文字）
        return int(len(text) / 1.8) + 1


def _sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def ingest_files(
    new_files: list[tuple[str, bytes, str]],
    history_files: list[IngestedFile] | None = None,
    *,
    token_budget: int = DEFAULT_TOKEN_BUDGET,
    overflow_policy: str = "truncate",
) -> IngestResult:
    """ファイル群を取り込み、トークン予算内の結合コンテキストを返す。

    Args:
        new_files: (filename, content, mime_type) のリスト。
        history_files: 既出ファイル（重複排除に使用）。
        token_budget: 文脈全体のトークン上限（安全弁）。
        overflow_policy: 超過時の戦略。"truncate"（切り詰め）or "summarize"（要約）。
            欠落NGの用途（提案の型）は ingest 側ではなく呼び出し側でチャンク全処理する。

    Returns:
        IngestResult（結合コンテキスト・各ファイル情報・トークン見積り・notes）。
    """
    notes: list[str] = []
    seen: set[str] = {hf.sha256 for hf in (history_files or [])}

    # 1) 重複排除 + テキスト化
    ingested: list[IngestedFile] = []
    for filename, content, mime_type in new_files:
        h = _sha256(content)
        if h in seen:
            notes.append(f"重複のためスキップ: {filename}")
            ingested.append(IngestedFile(filename, h, len(content), "", 0, "duplicate"))
            continue
        seen.add(h)
        try:
            text = extract_full_content(filename, content, mime_type)
        except Exception as e:
            logger.warning("ingest extract failed for %r: %s", filename, e)
            notes.append(f"抽出失敗: {filename}（{e}）")
            ingested.append(IngestedFile(filename, h, len(content), "", 0, "failed"))
            continue
        ingested.append(
            IngestedFile(filename, h, len(content), text, estimate_tokens(text), "ok")
        )

    # 2) トークン予算内へ調整（安全弁: 超過分は後ろから truncate）
    parts: list[str] = []
    used = 0
    final_files: list[IngestedFile] = []
    for f in ingested:
        if f.status != "ok":
            final_files.append(f)
            continue
        header = f"【アップロードファイル: {f.filename}】\n"
        remaining = token_budget - used
        if remaining <= 0:
            notes.append(f"トークン上限のため未使用: {f.filename}")
            final_files.append(replace(f, status="skipped"))
            continue
        if f.est_tokens <= remaining:
            parts.append(header + f.text)
            used += f.est_tokens
            final_files.append(f)
        elif overflow_policy == "summarize":
            # 長文を残予算内に要約して取り込む（欠落許容の用途向け）
            summarized = summarize_to_fit(f.text, remaining)
            stoks = estimate_tokens(summarized)
            parts.append(header + summarized + "\n（※トークン上限のため要約して取り込み）")
            used += stoks
            notes.append(f"要約して取り込み: {f.filename}")
            final_files.append(replace(f, text=summarized, est_tokens=stoks, status="summarized"))
        else:
            # 文字数比で切り詰め
            ratio = remaining / f.est_tokens if f.est_tokens else 0
            cut = max(0, int(len(f.text) * ratio))
            truncated = f.text[:cut]
            parts.append(header + truncated + "\n（※トークン上限のため一部省略）")
            used += remaining
            notes.append(f"トークン上限のため一部省略: {f.filename}")
            final_files.append(replace(f, text=truncated, est_tokens=remaining, status="truncated"))

    context = "\n\n".join(parts)
    return IngestResult(
        context=context,
        files=tuple(final_files),
        est_tokens=used,
        notes=tuple(notes),
    )
