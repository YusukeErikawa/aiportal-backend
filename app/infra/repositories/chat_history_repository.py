# ============================================================
# infra/repositories/chat_history_repository.py
# ============================================================
# チャット履歴の Oracle 永続化（D-6/D-7: 基盤 ChatRooms/Messages を仕様の参考に
# した当システム専用テーブル）。
#
# テーブル定義（DDL。スキーマ払い出し後に開発会社の管理プロセスへ乗せる）:
#
#   CREATE TABLE PORTAL_CHAT_ROOMS (
#       ROOM_ID          VARCHAR2(36)  PRIMARY KEY,   -- UUID
#       CATEGORY_ID      VARCHAR2(128) NOT NULL,      -- "{agent_type}:{function_type}"
#       CREATOR_OID      VARCHAR2(64)  NOT NULL,      -- 認証ユーザーの oid
#       ROOM_NAME        VARCHAR2(400) NOT NULL,      -- 表示タイトル
#       PINNED           NUMBER(1)     DEFAULT 0 NOT NULL,
#       IS_DELETED       NUMBER(1)     DEFAULT 0 NOT NULL,  -- 論理削除
#       CREATED_AT       TIMESTAMP     DEFAULT SYSTIMESTAMP NOT NULL,
#       LAST_MESSAGE_AT  TIMESTAMP
#   );
#   CREATE INDEX IX_PORTAL_CHAT_ROOMS_OWNER ON PORTAL_CHAT_ROOMS (CREATOR_OID, IS_DELETED);
#
#   CREATE TABLE PORTAL_CHAT_MESSAGES (
#       ROOM_ID     VARCHAR2(36)  NOT NULL,
#       TURN_NO     NUMBER(10)    NOT NULL,            -- ルーム内の連番
#       ROLE        VARCHAR2(16)  NOT NULL,            -- user / assistant
#       CONTENT     CLOB          NOT NULL,
#       CREATED_AT  TIMESTAMP     DEFAULT SYSTIMESTAMP NOT NULL,
#       CONSTRAINT PK_PORTAL_CHAT_MESSAGES PRIMARY KEY (ROOM_ID, TURN_NO)
#   );
from __future__ import annotations

import traceback
from typing import Optional
from uuid import uuid4

from ...core.logging import slog
from .. import oracle_db


# ルーム更新の固定 SQL（f-string での SET 句組み立ては行わない）
_SQL_UPDATE_TITLE = (
    "UPDATE PORTAL_CHAT_ROOMS SET ROOM_NAME = :room_name "
    "WHERE ROOM_ID = :room_id AND CREATOR_OID = :oid"
)
_SQL_UPDATE_PIN = (
    "UPDATE PORTAL_CHAT_ROOMS SET PINNED = :pinned "
    "WHERE ROOM_ID = :room_id AND CREATOR_OID = :oid"
)
_SQL_UPDATE_DELETE = (
    "UPDATE PORTAL_CHAT_ROOMS SET IS_DELETED = 1 "
    "WHERE ROOM_ID = :room_id AND CREATOR_OID = :oid"
)


class ChatHistoryError(RuntimeError):
    """チャット履歴の永続化エラー"""


class PermissionDenied(ChatHistoryError):
    """ルームの所有者でないユーザーによる操作"""


class ChatHistoryRepository:

    # ------------------------------------------------------------
    # ルーム
    # ------------------------------------------------------------

    @staticmethod
    def ensure_room(
        *,
        room_id: Optional[str],
        category_id: str,
        user_oid: str,
        room_name: str,
    ) -> str:
        """ルームを取得し、無ければ作成して room_id を返す（基盤 ensure_chat_room_* 相当）"""
        rid = room_id or str(uuid4())
        try:
            with oracle_db.connection() as conn:
                cur = conn.cursor()
                cur.execute(
                    "SELECT CREATOR_OID FROM PORTAL_CHAT_ROOMS WHERE ROOM_ID = :room_id",
                    room_id=rid,
                )
                row = cur.fetchone()
                if row is None:
                    cur.execute(
                        """
                        INSERT INTO PORTAL_CHAT_ROOMS
                            (ROOM_ID, CATEGORY_ID, CREATOR_OID, ROOM_NAME, LAST_MESSAGE_AT)
                        VALUES (:room_id, :category_id, :creator_oid, :room_name, SYSTIMESTAMP)
                        """,
                        room_id=rid,
                        category_id=category_id,
                        creator_oid=user_oid,
                        room_name=room_name[:400],
                    )
                elif row[0] != user_oid:
                    raise PermissionDenied("他ユーザーのルームです。")
                conn.commit()
            return rid
        except PermissionDenied:
            raise
        except Exception as e:
            slog("chat_history:ensure_room:error", repr(e), traceback.format_exc())
            raise ChatHistoryError("ルームの作成に失敗しました") from e

    @staticmethod
    def list_rooms(user_oid: str) -> list[dict]:
        """ユーザーのルーム一覧（論理削除を除外、ピン→最終メッセージ降順）"""
        try:
            with oracle_db.connection() as conn:
                cur = conn.cursor()
                cur.execute(
                    """
                    SELECT ROOM_ID, CATEGORY_ID, ROOM_NAME, PINNED, CREATED_AT, LAST_MESSAGE_AT
                      FROM PORTAL_CHAT_ROOMS
                     WHERE CREATOR_OID = :oid AND IS_DELETED = 0
                     ORDER BY PINNED DESC, LAST_MESSAGE_AT DESC NULLS LAST
                    """,
                    oid=user_oid,
                )
                return [
                    {
                        "room_id": r[0],
                        "category_id": r[1],
                        "room_name": r[2],
                        "pinned": bool(r[3]),
                        "created_at": r[4].isoformat() if r[4] else None,
                        "last_message_at": r[5].isoformat() if r[5] else None,
                    }
                    for r in cur.fetchall()
                ]
        except Exception as e:
            slog("chat_history:list_rooms:error", repr(e), traceback.format_exc())
            raise ChatHistoryError("ルーム一覧の取得に失敗しました") from e

    @staticmethod
    def _execute_room_update(sql: str, **binds) -> None:
        """所有者チェック付きルーム更新の共通実行処理

        sql には下の固定 SQL 定数（_SQL_UPDATE_*）のみを渡す。
        動的な SET 句の組み立ては行わない（SQL インジェクションを構造で防ぐ）。
        """
        try:
            with oracle_db.connection() as conn:
                cur = conn.cursor()
                cur.execute(sql, **binds)
                updated = cur.rowcount
                conn.commit()
            if updated == 0:
                raise PermissionDenied("ルームが存在しないか、所有者ではありません。")
        except PermissionDenied:
            raise
        except Exception as e:
            slog("chat_history:update_room:error", repr(e), traceback.format_exc())
            raise ChatHistoryError("ルームの更新に失敗しました") from e

    @staticmethod
    def update_title(room_id: str, user_oid: str, new_title: str) -> None:
        ChatHistoryRepository._execute_room_update(
            _SQL_UPDATE_TITLE, room_id=room_id, oid=user_oid, room_name=new_title[:400]
        )

    @staticmethod
    def update_pin(room_id: str, user_oid: str, pinned: bool) -> None:
        ChatHistoryRepository._execute_room_update(
            _SQL_UPDATE_PIN, room_id=room_id, oid=user_oid, pinned=1 if pinned else 0
        )

    @staticmethod
    def update_delete(room_id: str, user_oid: str) -> None:
        """論理削除（基盤と同じくレコードは消さない）"""
        ChatHistoryRepository._execute_room_update(
            _SQL_UPDATE_DELETE, room_id=room_id, oid=user_oid
        )

    # ------------------------------------------------------------
    # メッセージ
    # ------------------------------------------------------------

    @staticmethod
    def save_turn(
        *, room_id: str, user_oid: str, user_content: str, assistant_content: str
    ) -> int:
        """ユーザー発話とAI応答をペアで保存し、AI応答のターン番号を返す

        基盤 get_next_turn_no ＋ save_message 相当。ペア保存により
        「ユーザー発話だけ保存されて応答が無い」状態を作らない（C-3a 方針）。
        """
        try:
            with oracle_db.connection() as conn:
                cur = conn.cursor()
                # MAX+1 の採番（同一ルームの並行書き込みは想定外＝1ユーザー1ルーム逐次）
                cur.execute(
                    "SELECT NVL(MAX(TURN_NO), 0) FROM PORTAL_CHAT_MESSAGES WHERE ROOM_ID = :room_id",
                    room_id=room_id,
                )
                next_no = int(cur.fetchone()[0]) + 1
                cur.execute(
                    """
                    INSERT INTO PORTAL_CHAT_MESSAGES (ROOM_ID, TURN_NO, ROLE, CONTENT)
                    VALUES (:room_id, :turn_no, 'user', :content)
                    """,
                    room_id=room_id, turn_no=next_no, content=user_content,
                )
                cur.execute(
                    """
                    INSERT INTO PORTAL_CHAT_MESSAGES (ROOM_ID, TURN_NO, ROLE, CONTENT)
                    VALUES (:room_id, :turn_no, 'assistant', :content)
                    """,
                    room_id=room_id, turn_no=next_no + 1, content=assistant_content,
                )
                cur.execute(
                    "UPDATE PORTAL_CHAT_ROOMS SET LAST_MESSAGE_AT = SYSTIMESTAMP "
                    "WHERE ROOM_ID = :room_id AND CREATOR_OID = :oid",
                    room_id=room_id, oid=user_oid,
                )
                conn.commit()
            return next_no + 1
        except Exception as e:
            slog("chat_history:save_turn:error", repr(e), traceback.format_exc())
            raise ChatHistoryError("メッセージの保存に失敗しました") from e

    @staticmethod
    def list_messages(room_id: str, user_oid: str) -> list[dict]:
        """ルームのメッセージ一覧（所有者チェック付き・ターン番号順）"""
        try:
            with oracle_db.connection() as conn:
                cur = conn.cursor()
                cur.execute(
                    "SELECT CREATOR_OID FROM PORTAL_CHAT_ROOMS "
                    "WHERE ROOM_ID = :room_id AND IS_DELETED = 0",
                    room_id=room_id,
                )
                row = cur.fetchone()
                if row is None or row[0] != user_oid:
                    raise PermissionDenied("ルームが存在しないか、所有者ではありません。")

                cur.execute(
                    """
                    SELECT TURN_NO, ROLE, CONTENT, CREATED_AT
                      FROM PORTAL_CHAT_MESSAGES
                     WHERE ROOM_ID = :room_id
                     ORDER BY TURN_NO
                    """,
                    room_id=room_id,
                )
                return [
                    {
                        "turn_no": int(r[0]),
                        "role": r[1],
                        "content": r[2].read() if hasattr(r[2], "read") else r[2],
                        "created_at": r[3].isoformat() if r[3] else None,
                    }
                    for r in cur.fetchall()
                ]
        except PermissionDenied:
            raise
        except Exception as e:
            slog("chat_history:list_messages:error", repr(e), traceback.format_exc())
            raise ChatHistoryError("メッセージの取得に失敗しました") from e
