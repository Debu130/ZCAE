"""SQLite implementation of JobRepository."""

from __future__ import annotations

from typing import Any

from app.db.connection import DatabaseManager
from app.repositories.sqlite._utils import dumps_json, loads_json, new_id, utc_now_iso

_ALLOWED_UPDATE_FIELDS = {
    "status",
    "total_items",
    "processed_items",
    "created_leads",
    "duplicate_leads",
    "warnings",
    "error_message",
    "started_at",
    "finished_at",
}


def _row_to_job(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "job_type": row["job_type"],
        "filename": row["filename"],
        "file_path": row["file_path"],
        "status": row["status"],
        "total_items": int(row["total_items"]),
        "processed_items": int(row["processed_items"]),
        "created_leads": int(row["created_leads"]),
        "duplicate_leads": int(row["duplicate_leads"]),
        "warnings": loads_json(row["warnings_json"], []),
        "error_message": row["error_message"],
        "created_at": row["created_at"],
        "started_at": row["started_at"],
        "finished_at": row["finished_at"],
    }


class SQLiteJobRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    async def create(self, data: dict[str, Any]) -> dict[str, Any]:
        job_id = data.get("id") or new_id()
        now = utc_now_iso()
        async with self._db.write() as conn:
            await conn.execute(
                """
                INSERT INTO lead_jobs (
                    id, job_type, filename, file_path, status,
                    total_items, processed_items, created_leads, duplicate_leads,
                    warnings_json, error_message, created_at, started_at, finished_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    job_id,
                    data["job_type"],
                    data.get("filename"),
                    data.get("file_path"),
                    data.get("status") or "queued",
                    int(data.get("total_items", 0)),
                    int(data.get("processed_items", 0)),
                    int(data.get("created_leads", 0)),
                    int(data.get("duplicate_leads", 0)),
                    dumps_json(data.get("warnings"), []),
                    data.get("error_message"),
                    now,
                    data.get("started_at"),
                    data.get("finished_at"),
                ),
            )
            cursor = await conn.execute("SELECT * FROM lead_jobs WHERE id = ?;", (job_id,))
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_job(row)

    async def get(self, job_id: str) -> dict[str, Any] | None:
        async with self._db.read() as conn:
            cursor = await conn.execute("SELECT * FROM lead_jobs WHERE id = ?;", (job_id,))
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_job(row) if row else None

    async def list(
        self,
        *,
        status: str | None = None,
        job_type: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        clauses: list[str] = []
        params: list[Any] = []
        if status:
            clauses.append("status = ?")
            params.append(status)
        if job_type:
            clauses.append("job_type = ?")
            params.append(job_type)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        async with self._db.read() as conn:
            cnt_cur = await conn.execute(
                f"SELECT COUNT(*) AS cnt FROM lead_jobs {where_sql};", params
            )
            total = int((await cnt_cur.fetchone())["cnt"])
            await cnt_cur.close()

            cur = await conn.execute(
                f"SELECT * FROM lead_jobs {where_sql} ORDER BY created_at DESC LIMIT ? OFFSET ?;",
                [*params, limit, offset],
            )
            rows = await cur.fetchall()
            await cur.close()
        return [_row_to_job(row) for row in rows], total

    async def update(self, job_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        sets: list[str] = []
        params: list[Any] = []
        for key, value in patch.items():
            if key not in _ALLOWED_UPDATE_FIELDS:
                continue
            if key == "warnings":
                sets.append("warnings_json = ?")
                params.append(dumps_json(value, []))
            else:
                sets.append(f"{key} = ?")
                params.append(value)

        if not sets:
            return await self.get(job_id)

        params.append(job_id)
        async with self._db.write() as conn:
            await conn.execute(f"UPDATE lead_jobs SET {', '.join(sets)} WHERE id = ?;", params)
            cursor = await conn.execute("SELECT * FROM lead_jobs WHERE id = ?;", (job_id,))
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_job(row) if row else None

    async def get_next_queued(self) -> dict[str, Any] | None:
        async with self._db.read() as conn:
            cursor = await conn.execute(
                "SELECT * FROM lead_jobs WHERE status = 'queued' ORDER BY created_at ASC LIMIT 1;"
            )
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_job(row) if row else None
