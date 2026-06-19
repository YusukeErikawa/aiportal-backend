"""LLM クライアント抽象層

LLM_PROVIDER=azure または LLM_PROVIDER=gemini で切り替え可能。
まずは Azure OpenAI で動くことを優先する。

使用例:
    client = get_llm_client("extract")
    result = client.complete(prompt="...", system_prompt="...")
"""

from __future__ import annotations

from functools import lru_cache
from typing import TYPE_CHECKING, Literal, Optional

from ..core.logging import slog
from ..core.settings import get_settings

if TYPE_CHECKING:
    from openai import AzureOpenAI

Role = Literal["extract", "map", "review"]


@lru_cache
def _build_azure_client(api_key: str, azure_endpoint: str, api_version: str) -> "AzureOpenAI":
    """接続3点セットをキャッシュキーにした AzureOpenAI 生成（プロセス内キャッシュ）"""
    from openai import AzureOpenAI

    return AzureOpenAI(api_key=api_key, azure_endpoint=azure_endpoint, api_version=api_version)


def get_azure_openai_client(api_version: Optional[str] = None) -> "AzureOpenAI":
    """AzureOpenAI クライアントの共通ファクトリ

    接続3点セット（api_key / azure_endpoint / api_version）の組み立てを
    ここに集約する。api_version 省略時は設定値を使う
    （gpt-image-2 等、特定 API バージョンが必要な呼び出しのみ明示指定）。
    実効値（api_version 省略時は設定値）をキャッシュキーにするため、設定変更や
    テストでの差し替えが反映される。クライアントは httpx ベースでスレッドセーフ。
    """
    settings = get_settings()
    return _build_azure_client(
        settings.azure_openai_api_key,
        settings.azure_openai_endpoint,
        api_version or settings.azure_openai_api_version,
    )


@lru_cache
def _build_azure_v1_client(api_key: str, base_url: str, api_version: str) -> "AzureOpenAI":
    """v1 エンドポイント（base_url=/openai/v1/）で AzureOpenAI を生成（プロセス内キャッシュ）"""
    from openai import AzureOpenAI

    return AzureOpenAI(api_key=api_key, base_url=base_url, api_version=api_version)


def get_azure_responses_client() -> "AzureOpenAI":
    """Responses API 用 AzureOpenAI クライアント（v1 エンドポイント /openai/v1/）

    この Azure リソースは Responses API を /openai/v1/responses で公開している。
    クラシックな azure_endpoint 構成では client.responses が /openai/responses を叩いて
    404 Resource Not Found になるため、base_url を /openai/v1/ にして agent-framework の
    AzureOpenAIResponsesClient と同じ v1 エンドポイントへ向ける。
    画像生成（images.edit, gpt-image-2）はクラシック経路のため get_azure_openai_client を使う。
    """
    settings = get_settings()
    base_url = settings.azure_openai_endpoint.rstrip("/") + "/openai/v1/"
    return _build_azure_v1_client(
        settings.azure_openai_api_key,
        base_url,
        settings.azure_openai_api_version,
    )


class LLMClient:
    """プロバイダー非依存の LLM クライアント。"""

    def __init__(self, provider: str, deployment_or_model: str) -> None:
        self._provider = provider
        self._deployment_or_model = deployment_or_model

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def complete(
        self,
        prompt: str,
        system_prompt: str = "",
        temperature: float = 0.0,
        max_tokens: int = 4096,
    ) -> str:
        """LLM に問い合わせてテキストを返す。

        Args:
            prompt: ユーザーターンのプロンプト。
            system_prompt: システムプロンプト（省略可）。
            temperature: サンプリング温度（0.0 = 決定論的）。
            max_tokens: 最大出力トークン数。

        Returns:
            LLM の応答テキスト。エラー時は例外を上げる。
        """
        if self._provider == "gemini":
            return self._complete_gemini(prompt, system_prompt, temperature, max_tokens)
        return self._complete_azure(prompt, system_prompt, temperature, max_tokens)

    # ------------------------------------------------------------------
    # Azure OpenAI
    # ------------------------------------------------------------------

    def _complete_azure(
        self,
        prompt: str,
        system_prompt: str,
        temperature: float,
        max_tokens: int,
    ) -> str:
        client = get_azure_responses_client()

        # この環境（gpt-5系 + api-version=preview）は Responses API 専用で、
        # chat.completions は 404 Resource Not Found になる。system は instructions、
        # ユーザー入力は input で渡す。gpt-5系はカスタム temperature を拒否することが
        # あるため temperature は渡さない（既定値。決定論性は max_output_tokens と
        # プロンプト側で担保する）。
        # リクエスト/レスポンスの詳細ログは出さない（旧 logger.debug 相当）。
        response = client.responses.create(
            model=self._deployment_or_model,
            instructions=system_prompt or None,
            input=prompt,
            max_output_tokens=max_tokens,
        )
        return (response.output_text or "").strip()

    # ------------------------------------------------------------------
    # Google Gemini (lazy import)
    # ------------------------------------------------------------------

    def _complete_gemini(
        self,
        prompt: str,
        system_prompt: str,
        temperature: float,
        max_tokens: int,
    ) -> str:
        import google.genai as genai  # type: ignore

        settings = get_settings()
        client = genai.Client(api_key=settings.gemini_api_key)

        full_prompt = f"{system_prompt}\n\n{prompt}" if system_prompt else prompt

        # リクエスト/レスポンスの詳細ログは出さない（旧 logger.debug 相当）
        response = client.models.generate_content(
            model=self._deployment_or_model,
            contents=full_prompt,
            config=genai.types.GenerateContentConfig(
                temperature=temperature,
                max_output_tokens=max_tokens,
            ),
        )
        content = (response.text or "").strip()
        return content


# ------------------------------------------------------------------
# Factory
# ------------------------------------------------------------------

def get_llm_client(role: Role) -> LLMClient:
    """ロール別の LLM クライアントを生成する。

    Args:
        role: "extract" | "map" | "review"

    Returns:
        LLMClient インスタンス。
    """
    settings = get_settings()
    provider = settings.llm_provider.lower()

    if provider == "gemini":
        model_map: dict[str, str] = {
            "extract": settings.gemini_model_extract,
            "map": settings.gemini_model_map,
            "review": settings.gemini_model_review,
        }
        model = model_map.get(role, settings.gemini_model_extract)
        slog("llm:client:create", {"provider": "gemini", "model": model, "role": role})
        return LLMClient(provider="gemini", deployment_or_model=model)

    # Azure OpenAI（デフォルト）
    # ロール別デプロイメント名が未設定（空文字列）の場合は azure_openai_deployment_name にフォールバック
    fallback = settings.azure_openai_deployment_name
    raw_deployment_map: dict[str, str] = {
        "extract": settings.azure_openai_deployment_extract,
        "map": settings.azure_openai_deployment_map,
        "review": settings.azure_openai_deployment_review,
    }
    raw = raw_deployment_map.get(role, "")
    deployment = raw if raw else fallback
    slog("llm:client:create", {"provider": "azure", "deployment": deployment, "role": role})
    return LLMClient(provider="azure", deployment_or_model=deployment)
