"""SQLite implementation of MessageRepository."""

from __future__ import annotations

from typing import Any

from app.db.connection import DatabaseManager
from app.repositories.sqlite._utils import dumps_json, loads_json, new_id, utc_now_iso

_ALLOWED_UPDATE_FIELDS = {
    "deal_id",
    "channel",
    "status",
    "subject",
    "body",
    "language",
    "external_message_id",
    "thread_id",
    "in_reply_to",
    "intent",
    "is_autonomous",
    "metadata",
    "error_message",
    "sent_at",
}


def _row_to_message(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "lead_id": row["lead_id"],
        "deal_id": row["deal_id"],
        "channel": row["channel"],
        "direction": row["direction"],
        "status": row["status"],
        "subject": row["subject"],
        "body": row["body"],
        "language": row["language"],
        "external_message_id": row["external_message_id"],
        "thread_id": row["thread_id"],
        "in_reply_to": row["in_reply_to"],
        "intent": row["intent"],
        "is_autonomous": bool(row["is_autonomous"]),
        "metadata": loads_json(row["metadata_json"], {}),
        "error_message": row["error_message"],
        "sent_at": row["sent_at"],
        "created_at": row["created_at"],
    }


class SQLiteMessageRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    async def create(self, data: dict[str, Any]) -> dict[str, Any]:
        message_id = data.get("id") or new_id()
        now = utc_now_iso()
        async with self._db.write() as conn:
            await conn.execute(
                """
                INSERT INTO messages (
                    id, lead_id, deal_id, channel, direction, status, subject, body,
                    language, external_message_id, thread_id, in_reply_to, intent,
                    is_autonomous, metadata_json, error_message, sent_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    message_id,
                    data["lead_id"],
                    data.get("deal_id"),
                    data["channel"],
                    data["direction"],
                    data.get("status") or "draft",
                    data.get("subject"),
                    data["body"],
                    data.get("language") or "en",
                    data.get("external_message_id"),
                    data.get("thread_id"),
                    data.get("in_reply_to"),
                    data.get("intent"),
                    1 if data.get("is_autonomous") else 0,
                    dumps_json(data.get("metadata"), {}),
                    data.get("error_message"),
                    data.get("sent_at"),
                    now,
                ),
            )
            cursor = await conn.execute("SELECT * FROM messages WHERE id = ?;", (message_id,))
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_message(row)

    async def get(self, message_id: str) -> dict[str, Any] | None:
        async with self._db.read() as conn:
            cursor = await conn.execute("SELECT * FROM messages WHERE id = ?;", (message_id,))
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_message(row) if row else None

    async def get_by_external_id(self, external_message_id: str) -> dict[str, Any] | None:
        if not external_message_id:
            return None
        async with self._db.read() as conn:
            cursor = await conn.execute(
                "SELECT * FROM messages WHERE external_message_id = ? LIMIT 1;",
                (external_message_id,),
            )
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_message(row) if row else None

    async def list(
        self,
        *,
        lead_id: str | None = None,
        deal_id: str | None = None,
        channel: str | None = None,
        status: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        clauses: list[str] = []
        params: list[Any] = []
        if lead_id:
            clauses.append("lead_id = ?")
            params.append(lead_id)
        if deal_id:
            clauses.append("deal_id = ?")
            params.append(deal_id)
        if channel:
            clauses.append("channel = ?")
            params.append(channel)
        if status:
            clauses.append("status = ?")
            params.append(status)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        async with self._db.read() as conn:
            cnt_cur = await conn.execute(f"SELECT COUNT(*) AS cnt FROM messages {where_sql};", params)
            total = int((await cnt_cur.fetchone())["cnt"])
            await cnt_cur.close()

            cur = await conn.execute(
                f"SELECT * FROM messages {where_sql} ORDER BY created_at DESC LIMIT ? OFFSET ?;",
                [*params, limit, offset],
            )
            rows = await cur.fetchall()
            await cur.close()
        return [_row_to_message(row) for row in rows], total

    async def update(self, message_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        sets: list[str] = []
        params: list[Any] = []
        for key, value in patch.items():
            if key not in _ALLOWED_UPDATE_FIELDS:
                continue
            if key == "metadata":
                sets.append("metadata_json = ?")
                params.append(dumps_json(value, {}))
            elif key == "is_autonomous":
                sets.append("is_autonomous = ?")
                params.append(1 if value else 0)
            else:
                sets.append(f"{key} = ?")
                params.append(value)

        if not sets:
            return await self.get(message_id)

        params.append(message_id)
        async with self._db.write() as conn:
            await conn.execute(f"UPDATE messages SET {', '.join(sets)} WHERE id = ?;", params)
            cursor = await conn.execute("SELECT * FROM messages WHERE id = ?;", (message_id,))
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_message(row) if row else None
