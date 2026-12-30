"""SQLite implementation of AuditRepository."""

from __future__ import annotations

from typing import Any

from app.db.connection import DatabaseManager
from app.repositories.sqlite._utils import dumps_json, loads_json, new_id, utc_now_iso


def _row_to_audit(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "actor": row["actor"],
        "action": row["action"],
        "entity_type": row["entity_type"],
        "entity_id": row["entity_id"],
        "details": loads_json(row["details_json"], {}),
        "created_at": row["created_at"],
    }


class SQLiteAuditRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    async def log(
        self,
        *,
        actor: str,
        action: str,
        entity_type: str | None = None,
        entity_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        log_id = new_id()
        now = utc_now_iso()
        safe_actor = actor if actor in {"user", "system", "worker"} else "system"
        async with self._db.write() as conn:
            await conn.execute(
                """
                INSERT INTO audit_logs (
                    id, actor, action, entity_type, entity_id, details_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    log_id,
                    safe_actor,
                    action,
                    entity_type,
                    entity_id,
                    dumps_json(details, {}),
                    now,
                ),
            )
            cursor = await conn.execute("SELECT * FROM audit_logs WHERE id = ?;", (log_id,))
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_audit(row)

    async def list(self, *, limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
        async with self._db.read() as conn:
            cursor = await conn.execute(
                "SELECT * FROM audit_logs ORDER BY created_at DESC LIMIT ? OFFSET ?;",
                (limit, offset),
            )
            rows = await cursor.fetchall()
            await cursor.close()
        return [_row_to_audit(row) for row in rows]
