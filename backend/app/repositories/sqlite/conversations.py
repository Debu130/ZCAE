"""SQLite repository for per-user in-app AI conversations and chat messages."""

from __future__ import annotations

from typing import Any

from app.db.connection import DatabaseManager
from app.repositories.sqlite._utils import dumps_json, loads_json, new_id, utc_now_iso


def _row_to_conversation(row: Any) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "user_id": str(row["user_id"]),
        "title": str(row["title"]),
        "provider": row["provider"],
        "model": row["model"],
        "system_prompt": row["system_prompt"],
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
    }


def _row_to_message(row: Any) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "conversation_id": str(row["conversation_id"]),
        "user_id": str(row["user_id"]),
        "role": str(row["role"]),
        "content": str(row["content"]),
        "provider": row["provider"],
        "model": row["model"],
        "status": str(row["status"]),
        "error_message": row["error_message"],
        "latency_ms": row["latency_ms"],
        "metadata": loads_json(row["metadata_json"], {}),
        "created_at": str(row["created_at"]),
    }


class SQLiteConversationRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    async def create_conversation(self, data: dict[str, Any]) -> dict[str, Any]:
        conv_id = str(data.get("id") or new_id())
        now = utc_now_iso()
        user_id = str(data["user_id"])
        title = (str(data.get("title") or "New chat")).strip()[:160] or "New chat"
        async with self._db.write() as conn:
            await conn.execute(
                """
                INSERT INTO conversations (
                    id, user_id, title, provider, model, system_prompt, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    conv_id,
                    user_id,
                    title,
                    data.get("provider"),
                    data.get("model"),
                    data.get("system_prompt"),
                    now,
                    now,
                ),
            )
        conv = await self.get_conversation(user_id, conv_id)
        assert conv is not None
        return conv

    async def get_conversation(
        self, user_id: str, conversation_id: str
    ) -> dict[str, Any] | None:
        async with self._db.read() as conn:
            cursor = await conn.execute(
                "SELECT * FROM conversations WHERE id = ? AND user_id = ?;",
                (conversation_id, user_id),
            )
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_conversation(row) if row else None

    async def list_conversations(
        self, user_id: str, *, limit: int = 50, offset: int = 0
    ) -> tuple[list[dict[str, Any]], int]:
        async with self._db.read() as conn:
            count_cur = await conn.execute(
                "SELECT COUNT(*) AS cnt FROM conversations WHERE user_id = ?;",
                (user_id,),
            )
            count_row = await count_cur.fetchone()
            await count_cur.close()
            total = int(count_row["cnt"]) if count_row else 0

            cursor = await conn.execute(
                """
                SELECT * FROM conversations
                WHERE user_id = ?
                ORDER BY updated_at DESC
                LIMIT ? OFFSET ?;
                """,
                (user_id, limit, offset),
            )
            rows = await cursor.fetchall()
            await cursor.close()
        return [_row_to_conversation(r) for r in rows], total

    async def update_conversation(
        self, user_id: str, conversation_id: str, patch: dict[str, Any]
    ) -> dict[str, Any] | None:
        allowed = {"title", "provider", "model", "system_prompt"}
        updates: list[str] = []
        params: list[Any] = []
        for key, value in patch.items():
            if key not in allowed:
                continue
            if key == "title" and value is not None:
                value = str(value).strip()[:160] or "New chat"
            updates.append(f"{key} = ?")
            params.append(value)

        updates.append("updated_at = ?")
        params.append(utc_now_iso())
        params.extend([conversation_id, user_id])

        async with self._db.write() as conn:
            await conn.execute(
                f"UPDATE conversations SET {', '.join(updates)} WHERE id = ? AND user_id = ?;",
                tuple(params),
            )
        return await self.get_conversation(user_id, conversation_id)

    async def delete_conversation(self, user_id: str, conversation_id: str) -> bool:
        async with self._db.write() as conn:
            cursor = await conn.execute(
                "DELETE FROM conversations WHERE id = ? AND user_id = ?;",
                (conversation_id, user_id),
            )
            return int(cursor.rowcount or 0) > 0

    async def add_message(self, data: dict[str, Any]) -> dict[str, Any]:
        msg_id = str(data.get("id") or new_id())
        now = utc_now_iso()
        user_id = str(data["user_id"])
        conversation_id = str(data["conversation_id"])
        async with self._db.write() as conn:
            await conn.execute(
                """
                INSERT INTO chat_messages (
                    id, conversation_id, user_id, role, content, provider, model,
                    status, error_message, latency_ms, metadata_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    msg_id,
                    conversation_id,
                    user_id,
                    str(data["role"]),
                    str(data.get("content") or ""),
                    data.get("provider"),
                    data.get("model"),
                    str(data.get("status") or "completed"),
                    data.get("error_message"),
                    data.get("latency_ms"),
                    dumps_json(data.get("metadata"), {}),
                    now,
                ),
            )
            await conn.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ? AND user_id = ?;",
                (now, conversation_id, user_id),
            )
        msg = await self.get_message(user_id, msg_id)
        assert msg is not None
        return msg

    async def get_message(self, user_id: str, message_id: str) -> dict[str, Any] | None:
        async with self._db.read() as conn:
            cursor = await conn.execute(
                "SELECT * FROM chat_messages WHERE id = ? AND user_id = ?;",
                (message_id, user_id),
            )
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_message(row) if row else None

    async def list_messages(
        self, user_id: str, conversation_id: str, *, limit: int = 200
    ) -> list[dict[str, Any]]:
        async with self._db.read() as conn:
            cursor = await conn.execute(
                """
                SELECT * FROM chat_messages
                WHERE conversation_id = ? AND user_id = ?
                ORDER BY created_at ASC, rowid ASC
                LIMIT ?;
                """,
                (conversation_id, user_id, limit),
            )
            rows = await cursor.fetchall()
            await cursor.close()
        return [_row_to_message(r) for r in rows]

    async def update_message(
        self, user_id: str, message_id: str, patch: dict[str, Any]
    ) -> dict[str, Any] | None:
        allowed = {"content", "provider", "model", "status", "error_message", "latency_ms", "metadata"}
        updates: list[str] = []
        params: list[Any] = []
        for key, value in patch.items():
            if key not in allowed:
                continue
            if key == "metadata":
                updates.append("metadata_json = ?")
                params.append(dumps_json(value, {}))
            else:
                updates.append(f"{key} = ?")
                params.append(value)

        if not updates:
            return await self.get_message(user_id, message_id)

        params.extend([message_id, user_id])
        async with self._db.write() as conn:
            await conn.execute(
                f"UPDATE chat_messages SET {', '.join(updates)} WHERE id = ? AND user_id = ?;",
                tuple(params),
            )
        return await self.get_message(user_id, message_id)
