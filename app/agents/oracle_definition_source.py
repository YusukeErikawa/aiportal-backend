"""エージェント定義の Oracle 読込（DefinitionSource の DB 実装・要件5.3）

3段フォールバック（障害時方針 2.2: DB 障害中も直近定義で稼働継続）:
  1. Oracle 読込成功 → その定義（TTL でプロセス内キャッシュ）
  2. 読込失敗 → 直近キャッシュ
  3. キャッシュも無い（起動直後・DSN未設定）→ definitions/ パッケージ（シード）

テーブル定義（DDL。スキーマ払い出し後に開発会社の管理プロセスへ乗せる）:

  CREATE TABLE PORTAL_AGENT_DEFINITIONS (
      AGENT_TYPE         VARCHAR2(64)   PRIMARY KEY,
      AGENT_NAME         VARCHAR2(128)  NOT NULL,
      AGENT_DESCRIPTION  VARCHAR2(1000) NOT NULL,
      SYSTEM_PROMPT      CLOB           NOT NULL,
      SKILLS             VARCHAR2(400),                -- カンマ区切り（例: slides,email-review）
      IMPLEMENTATION_KEY VARCHAR2(64)   DEFAULT 'generic' NOT NULL,
      SORT_ORDER         NUMBER(5)      DEFAULT 100 NOT NULL,
      IS_ENABLED         NUMBER(1)      DEFAULT 1 NOT NULL
  );

  CREATE TABLE PORTAL_FUNCTION_DEFINITIONS (
      FUNCTION_ID        VARCHAR2(128)  PRIMARY KEY,
      AGENT_TYPE         VARCHAR2(64)   NOT NULL REFERENCES PORTAL_AGENT_DEFINITIONS(AGENT_TYPE),
      NAME               VARCHAR2(256)  NOT NULL,
      DESCRIPTION        VARCHAR2(1000) NOT NULL,
      INPUT_PLACEHOLDER  VARCHAR2(1000),
      EXAMPLE_PROMPTS    CLOB,                          -- JSON 配列
      RECOMMENDED_FILES  VARCHAR2(1000),
      TIPS               VARCHAR2(2000),
      PROMPT_TEMPLATE    CLOB,
      EXCEL_EXPORT       NUMBER(1)      DEFAULT 0 NOT NULL,
      SORT_ORDER         NUMBER(5)      DEFAULT 100 NOT NULL
  );
"""
from __future__ import annotations

import json
import threading
import time
import traceback
from typing import Optional

from ..core.settings import get_settings
from ..core.logging import slog
from ..infra import oracle_db
from .agent_def import AgentDef, FunctionDef
from .definition_source import DefinitionSource, PythonModuleSource

# キャッシュ TTL（秒）。環境変数 AGENT_DEFINITIONS_CACHE_SECONDS で調整可能
_TTL_SECONDS = get_settings().agent_definitions_cache_seconds


def _read(value):
    """CLOB を str に解決する

    oracle_db は fetch_lobs=False を設定しており通常 str で返るが、
    設定が効かない経路（テスト・将来の接続方式変更）への防御として残す。
    LOB ハンドルの場合は接続が生きているうちに読む必要がある点に注意。
    """
    return value.read() if hasattr(value, "read") else value


class OracleDefinitionSource(DefinitionSource):
    """Oracle のエージェント定義テーブルを読む DefinitionSource"""

    def __init__(self, fallback: Optional[DefinitionSource] = None) -> None:
        self._fallback = fallback or PythonModuleSource()
        self._lock = threading.Lock()
        self._cache: Optional[list[AgentDef]] = None
        self._cached_at: float = 0.0

    def get_definitions(self) -> list[AgentDef]:
        if not oracle_db.is_available():
            # DSN 未設定（D-9）はシードで稼働
            return self._fallback.get_definitions()

        with self._lock:
            now = time.time()
            if self._cache is not None and now - self._cached_at < _TTL_SECONDS:
                return self._cache

            try:
                definitions = self._load_from_db()
            except Exception as e:
                slog("agents:definitions:db_error", repr(e), traceback.format_exc())
                definitions = None

            if definitions:
                self._cache = definitions
                self._cached_at = now
                slog("agents:definitions:db_loaded", {"count": len(definitions)})
                return definitions

            if self._cache is not None:
                # 読込失敗・空 → 直近キャッシュで稼働継続（障害時方針 2.2）
                slog("agents:definitions:using_stale_cache", {"count": len(self._cache)})
                return self._cache

            slog("agents:definitions:fallback_to_seed")
            return self._fallback.get_definitions()

    def _load_from_db(self) -> list[AgentDef]:
        with oracle_db.connection() as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT AGENT_TYPE, AGENT_NAME, AGENT_DESCRIPTION, SYSTEM_PROMPT,
                       SKILLS, IMPLEMENTATION_KEY, SORT_ORDER
                  FROM PORTAL_AGENT_DEFINITIONS
                 WHERE IS_ENABLED = 1
                 ORDER BY SORT_ORDER, AGENT_TYPE
                """
            )
            agent_rows = cur.fetchall()

            cur.execute(
                """
                SELECT AGENT_TYPE, FUNCTION_ID, NAME, DESCRIPTION, INPUT_PLACEHOLDER,
                       EXAMPLE_PROMPTS, RECOMMENDED_FILES, TIPS, PROMPT_TEMPLATE,
                       EXCEL_EXPORT
                  FROM PORTAL_FUNCTION_DEFINITIONS
                 ORDER BY SORT_ORDER, FUNCTION_ID
                """
            )
            function_rows = cur.fetchall()

        functions_by_agent: dict[str, list[FunctionDef]] = {}
        for r in function_rows:
            example_prompts = _read(r[5])
            functions_by_agent.setdefault(r[0], []).append(
                FunctionDef(
                    id=r[1],
                    name=r[2],
                    description=r[3],
                    input_placeholder=r[4],
                    example_prompts=json.loads(example_prompts) if example_prompts else None,
                    recommended_files=r[6],
                    tips=r[7],
                    prompt_template=_read(r[8]) or "",
                    excel_export=bool(r[9]),
                )
            )

        return [
            AgentDef(
                agent_type=r[0],
                agent_name=r[1],
                agent_description=r[2],
                system_prompt=_read(r[3]) or "",
                functions=functions_by_agent.get(r[0], []),
                skills=[s.strip() for s in (r[4] or "").split(",") if s.strip()],
                implementation_key=r[5] or "generic",
                sort_order=int(r[6]),
            )
            for r in agent_rows
        ]
