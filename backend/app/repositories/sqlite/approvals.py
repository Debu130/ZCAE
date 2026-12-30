"""SQLite implementation of ApprovalRepository."""

from __future__ import annotations

from typing import Any

from app.db.connection import DatabaseManager
from app.repositories.sqlite._utils import dumps_json, loads_json, new_id, utc_now_iso

_ALLOWED_UPDATE_FIELDS = {
    "status",
    "reason",
    "risk_flags",
    "proposed_payload",
    "decision_note",
    "decided_at",
}


def _row_to_approval(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "lead_id": row["lead_id"],
        "deal_id": row["deal_id"],
        "message_id": row["message_id"],
        "action_type": row["action_type"],
        "reason": row["reason"],
        "risk_flags": loads_json(row["risk_flags_json"], []),
        "proposed_payload": loads_json(row["proposed_payload_json"], {}),
        "status": row["status"],
        "decision_note": row["decision_note"],
        "decided_at": row["decided_at"],
        "created_at": row["created_at"],
    }


class SQLiteApprovalRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    async def create(self, data: dict[str, Any]) -> dict[str, Any]:
        approval_id = data.get("id") or new_id()
        now = utc_now_iso()
        async with self._db.write() as conn:
            await conn.execute(
                """
                INSERT INTO approval_queue (
                    id, lead_id, deal_id, message_id, action_type, reason,
                    risk_flags_json, proposed_payload_json, status,
                    decision_note, decided_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    approval_id,
                    data["lead_id"],
                    data.get("deal_id"),
                    data.get("message_id"),
                    data["action_type"],
                    data["reason"],
                    dumps_json(data.get("risk_flags"), []),
                    dumps_json(data.get("proposed_payload"), {}),
                    data.get("status") or "pending",
                    data.get("decision_note"),
                    data.get("decided_at"),
                    now,
                ),
            )
            cursor = await conn.execute(
                "SELECT * FROM approval_queue WHERE id = ?;", (approval_id,)
            )
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_approval(row)

    async def get(self, approval_id: str) -> dict[str, Any] | None:
        async with self._db.read() as conn:
            cursor = await conn.execute(
                "SELECT * FROM approval_queue WHERE id = ?;", (approval_id,)
            )
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_approval(row) if row else None

    async def list(
        self,
        *,
        status: str | None = "pending",
        lead_id: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        clauses: list[str] = []
        params: list[Any] = []
        if status and status != "all":
            clauses.append("status = ?")
            params.append(status)
        if lead_id:
            clauses.append("lead_id = ?")
            params.append(lead_id)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        async with self._db.read() as conn:
            cnt_cur = await conn.execute(
                f"SELECT COUNT(*) AS cnt FROM approval_queue {where_sql};", params
            )
            total = int((await cnt_cur.fetchone())["cnt"])
            await cnt_cur.close()

            cur = await conn.execute(
                f"SELECT * FROM approval_queue {where_sql} ORDER BY created_at DESC LIMIT ? OFFSET ?;",
                [*params, limit, offset],
            )
            rows = await cur.fetchall()
            await cur.close()
        return [_row_to_approval(row) for row in rows], total

    async def update(self, approval_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        sets: list[str] = []
        params: list[Any] = []
        for key, value in patch.items():
            if key not in _ALLOWED_UPDATE_FIELDS:
                continue
            if key == "risk_flags":
                sets.append("risk_flags_json = ?")
                params.append(dumps_json(value, []))
            elif key == "proposed_payload":
                sets.append("proposed_payload_json = ?")
                params.append(dumps_json(value, {}))
            else:
                sets.append(f"{key} = ?")
                params.append(value)

        if not sets:
            return await self.get(approval_id)

        params.append(approval_id)
        async with self._db.write() as conn:
            await conn.execute(
                f"UPDATE approval_queue SET {', '.join(sets)} WHERE id = ?;", params
            )
            cursor = await conn.execute(
                "SELECT * FROM approval_queue WHERE id = ?;", (approval_id,)
            )
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_approval(row) if row else None
