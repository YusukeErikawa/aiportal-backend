"""core/settings.py（pydantic-settings 一本化後）のテスト

設定は Settings(BaseSettings) の単一クラス＋ get_settings()（lru_cache）。
環境変数を差し替えるテストでは Settings(_env_file=None) を直接生成して
.env の影響を切り離す（get_settings() のキャッシュにも触れない）。
"""
from __future__ import annotations

import pytest

from app.core.settings import Settings, get_settings

_ENV_KEYS = (
    "AZURE_OPENAI_ENDPOINT",
    "AZURE_OPENAI_API_KEY",
    "AZURE_OPENAI_DEPLOYMENT_NAME",
    "AZURE_OPENAI_API_VERSION",
    "AZURE_IMAGE_DEPLOYMENT_NAME",
    "GEMINI_API_KEY",
    "HOJIN_API_KEY",
    "CORS_ORIGINS",
    "AUTH_MODE",
    "LLM_PROVIDER",
    "AZURE_OPENAI_DEPLOYMENT_EXTRACT",
    "GEMINI_MODEL_EXTRACT",
    "GEMINI_MODEL_REVIEW",
    # フィーチャートグル系。実行環境の .env / 環境変数に設定されていると
    # oracle_enabled() / mcp_skills_enabled() のテストが汚染されるため必ず消す
    "ORACLE_DSN",
    "ORACLE_USER",
    "ORACLE_PASSWORD",
    "MCP_SKILLS_URL",
)


@pytest.fixture
def make_settings(monkeypatch):
    """環境変数を制御して Settings を生成するヘルパー（.env は読まない）"""

    def _make(**env):
        for key in _ENV_KEYS:
            monkeypatch.delenv(key, raising=False)
        for key, value in env.items():
            monkeypatch.setenv(key, value)
        return Settings(_env_file=None)

    return _make


class TestDefaults:
    """環境変数未設定時のデフォルト値（旧 config.py / core.settings と同値）"""

    def test_defaults(self, make_settings):
        s = make_settings()
        assert s.azure_openai_deployment_name == "gpt-4o"
        assert s.azure_openai_api_version == "preview"
        assert s.azure_image_deployment_name == "gpt-image-2"
        assert s.gemini_api_key == ""
        assert s.hojin_api_key == ""
        assert s.cors_origins == "http://localhost:5173,http://localhost:3002"
        assert s.llm_provider == "azure"
        assert s.azure_openai_deployment_extract == ""
        assert s.gemini_model_extract == "gemini-2.5-flash"
        assert s.gemini_model_review == "gemini-2.5-pro"
        # 認証モードの既定は none（VM デプロイ＝現行運用互換）
        assert s.auth_mode == "none"

    def test_empty_env_falls_back_to_default(self, make_settings):
        """空文字の環境変数はデフォルトへフォールバック（env_ignore_empty）"""
        s = make_settings(AZURE_OPENAI_DEPLOYMENT_NAME="")
        assert s.azure_openai_deployment_name == "gpt-4o"

    def test_env_overrides(self, make_settings):
        s = make_settings(
            AZURE_OPENAI_DEPLOYMENT_NAME="gpt-5",
            CORS_ORIGINS="https://a.example , https://b.example",
            AUTH_MODE="easyauth",
        )
        assert s.azure_openai_deployment_name == "gpt-5"
        assert s.cors_origins_list == ["https://a.example", "https://b.example"]
        assert s.auth_mode == "easyauth"


class TestRoleDeploymentFallback:
    """ロール別デプロイメントのフォールバック（infra/openai_client.py が依存する挙動）"""

    def test_fallback_to_default_deployment(self, make_settings):
        s = make_settings(AZURE_OPENAI_DEPLOYMENT_NAME="gpt-4o")
        assert s.resolve_deployment("") == "gpt-4o"
        assert s.resolve_deployment("gpt-4.1-mini") == "gpt-4.1-mini"


class TestFeatureToggles:
    """設定値による機能の自動オン/オフ（graceful degradation）"""

    def test_oracle_disabled_without_dsn(self, make_settings):
        assert make_settings().oracle_enabled() is False

    def test_oracle_enabled_with_dsn(self, make_settings):
        s = make_settings(ORACLE_DSN="host:1521/service")
        assert s.oracle_enabled() is True

    def test_mcp_skills_disabled_without_url(self, make_settings):
        assert make_settings().mcp_skills_enabled() is False

    def test_mcp_skills_enabled_with_url(self, make_settings):
        s = make_settings(MCP_SKILLS_URL="http://127.0.0.1:8100")
        assert s.mcp_skills_enabled() is True


class TestGetSettings:
    """get_settings()（lru_cache 単一インスタンス）と .env 読み込み"""

    def test_singleton(self):
        assert get_settings() is get_settings()

    def test_dotenv_values_are_loaded(self):
        # 実環境（backend/.env あり）の get_settings() は .env の値を持つ
        s = get_settings()
        assert s.azure_openai_endpoint != ""  # .env から読めている
