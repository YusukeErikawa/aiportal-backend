"""アプリケーション設定（pydantic-settings に一本化）

旧構成（config.py シム＋モジュールレベル定数）を廃止し、
BaseSettings の単一クラスへ統合した。利用側は必ず get_settings() 経由で
参照する（lru_cache の単一インスタンス。テストでは属性を monkeypatch できる）。

- 環境変数名はフィールド名の大文字化と一致（例: azure_openai_endpoint → AZURE_OPENAI_ENDPOINT）
- .env はカレントディレクトリ（backend/）から読む（旧 load_dotenv 挙動と同じ）
- env_ignore_empty=True: 空文字の環境変数はデフォルト値へフォールバック（旧 _get_str_env 互換）
"""
from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )

    # ============================================================
    # Azure OpenAI 関連の設定
    # ============================================================
    # Responses API (agent-framework) は次世代 v1 エンドポイント /openai/v1/responses を使う。
    # この API は api-version に日付形式ではなく文字列 "preview" のみを受け付ける。
    # （クラシック型 *.openai.azure.com リソースは日付形式を 400 BadRequest で拒否する）
    azure_openai_endpoint: str = ""
    azure_openai_api_key: str = ""
    azure_openai_deployment_name: str = "gpt-4o"
    azure_openai_api_version: str = "preview"

    # Azure gpt-image 設定（CGパース色変更など画像編集用）
    azure_image_deployment_name: str = "gpt-image-2"

    # Google Gemini API 関連の設定（画像生成用）
    gemini_api_key: str = ""

    # 法人番号公開API（国税庁・無料登録制）
    # 登録: https://www.houjin-bangou.nta.go.jp/seisakusha/index.html
    hojin_api_key: str = ""

    # SanSan 名刺検索API（マイ企業サジェスト用）
    # キーは環境変数 SANSAN_API_KEY で渡す（ソースに直書きしない）
    sansan_api_key: str = ""
    sansan_api_url: str = "https://api.sansan.com/v3.2/bizCards/search"
    sansan_proxy_url: str = ""
    sansan_oauth_token: str = ""

    # アプリケーション設定
    cors_origins: str = "http://localhost:5173,http://localhost:3002"

    # ファイルアップロード上限
    # max_upload_mb: 1ファイルあたりの上限（MB）
    # max_files: 複数添付時の最大件数 / max_total_upload_mb: 合計サイズ上限（MB）
    max_upload_mb: int = 100
    max_files: int = 10
    max_total_upload_mb: int = 200

    # ============================================================
    # 認証関連の設定
    # ============================================================
    # AUTH_MODE:
    #   - "none"     : 認証なし（既定。VM デプロイ＝タスクスケジューラ実行の現行運用互換）
    #   - "easyauth" : App Service EasyAuth（X-MS-CLIENT-PRINCIPAL ヘッダ）必須
    auth_mode: str = "none"

    # ============================================================
    # Oracle DB 関連の設定（要件5.3: 設定・履歴の永続化先）
    # ============================================================
    # 接続情報は仮置き（D-9）。ORACLE_DSN 未設定時は履歴永続化・定義の DB 読込を
    # 自動オフにして現行動作（プロセス内のみ）で稼働する。
    # DSN は EZConnect 形式（例: "host:1521/service"）または tnsnames エイリアス。
    # python-oracledb の Thin モード（Oracle Client 不要）で接続する。
    oracle_dsn: str = ""
    oracle_user: str = ""
    oracle_password: str = ""

    # 接続プールのサイズ
    oracle_pool_min: int = 1
    oracle_pool_max: int = 4

    # ============================================================
    # MCP スキルサーバ関連の設定（D-10: スキル実体の分離）
    # ============================================================
    # サーバのベース URL（例: "http://127.0.0.1:8100"）。MCP エンドポイントは
    # {URL}/mcp、指示文配布は {URL}/skills/instructions として解決する。
    # 未設定時はスキル機能のみ自動オフ（graceful degradation。チャット本体は稼働継続）。
    mcp_skills_url: str = ""

    # キャッシュ TTL（秒）
    skills_instructions_cache_seconds: int = 300
    agent_definitions_cache_seconds: int = 300

    # ============================================================
    # LLM プロバイダー設定（提案の型 抽出パイプライン）
    # ============================================================
    # "azure" または "gemini" で切り替え。デフォルトは Azure OpenAI。
    llm_provider: str = "azure"

    # Azure デプロイメント名（ロール別）
    # 未設定の場合は azure_openai_deployment_name にフォールバック（resolve_deployment 参照）
    azure_openai_deployment_extract: str = ""
    azure_openai_deployment_map: str = ""
    azure_openai_deployment_review: str = ""

    # Gemini モデル名（フォールバック）
    gemini_model_extract: str = "gemini-2.5-flash"
    gemini_model_map: str = "gemini-2.5-flash"
    gemini_model_review: str = "gemini-2.5-pro"

    # ------------------------------------------------------------
    # 派生値・判定ヘルパー
    # ------------------------------------------------------------

    @property
    def cors_origins_list(self) -> list[str]:
        """cors_origins をカンマ区切りでリスト化して返す"""
        return [origin.strip() for origin in self.cors_origins.split(",")]

    def resolve_deployment(self, role_specific: str) -> str:
        """ロール別デプロイメント名を返す。未設定の場合はデフォルトにフォールバック。"""
        return role_specific if role_specific else self.azure_openai_deployment_name

    def oracle_enabled(self) -> bool:
        """Oracle 永続化が有効か（DSN 未設定なら graceful degradation で無効）"""
        return bool(self.oracle_dsn)

    def mcp_skills_enabled(self) -> bool:
        """スキル機能が有効か（MCP_SKILLS_URL 未設定なら graceful degradation で無効）"""
        return bool(self.mcp_skills_url)


@lru_cache
def get_settings() -> Settings:
    """設定の単一インスタンスを返す（プロセス内キャッシュ）"""
    return Settings()
