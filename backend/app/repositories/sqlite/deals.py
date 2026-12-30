"""SQLite implementation of DealRepository."""

from __future__ import annotations

from typing import Any

from app.db.connection import DatabaseManager
from app.repositories.sqlite._utils import dumps_json, loads_json, new_id, utc_now_iso

_ALLOWED_UPDATE_FIELDS = {
    "service_id",
    "strategy_tag",
    "strategy_summary",
    "pain_points",
    "pitch_angle",
    "stage",
    "currency",
    "quoted_price",
    "discount_pct",
    "deal_value",
    "booking_url_sent",
    "next_followup_at",
    "followup_count",
    "max_followups",
}


def _row_to_deal(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "lead_id": row["lead_id"],
        "service_id": row["service_id"],
        "strategy_tag": row["strategy_tag"],
        "strategy_summary": row["strategy_summary"],
        "pain_points": loads_json(row["pain_points_json"], []),
        "pitch_angle": row["pitch_angle"],
        "stage": row["stage"],
        "currency": row["currency"],
        "quoted_price": float(row["quoted_price"]) if row["quoted_price"] is not None else None,
        "discount_pct": float(row["discount_pct"]) if row["discount_pct"] is not None else None,
        "deal_value": float(row["deal_value"]) if row["deal_value"] is not None else None,
        "booking_url_sent": bool(row["booking_url_sent"]),
        "next_followup_at": row["next_followup_at"],
        "followup_count": int(row["followup_count"]),
        "max_followups": int(row["max_followups"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


class SQLiteDealRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    async def create(self, data: dict[str, Any]) -> dict[str, Any]:
        deal_id = data.get("id") or new_id()
        now = utc_now_iso()
        async with self._db.write() as conn:
            await conn.execute(
                """
                INSERT INTO deals (
                    id, lead_id, service_id, strategy_tag, strategy_summary,
                    pain_points_json, pitch_angle, stage, currency, quoted_price,
                    discount_pct, deal_value, booking_url_sent, next_followup_at,
                    followup_count, max_followups, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    deal_id,
                    data["lead_id"],
                    data.get("service_id"),
                    data.get("strategy_tag"),
                    data.get("strategy_summary"),
                    dumps_json(data.get("pain_points"), []),
                    data.get("pitch_angle"),
                    data.get("stage") or "draft",
                    data.get("currency") or "INR",
                    data.get("quoted_price"),
                    data.get("discount_pct"),
                    data.get("deal_value"),
                    1 if data.get("booking_url_sent") else 0,
                    data.get("next_followup_at"),
                    int(data.get("followup_count", 0)),
                    int(data.get("max_followups", 3)),
                    now,
                    now,
                ),
            )
            cursor = await conn.execute("SELECT * FROM deals WHERE id = ?;", (deal_id,))
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_deal(row)

    async def get(self, deal_id: str) -> dict[str, Any] | None:
        async with self._db.read() as conn:
            cursor = await conn.execute("SELECT * FROM deals WHERE id = ?;", (deal_id,))
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_deal(row) if row else None

    async def list(
        self,
        *,
        lead_id: str | None = None,
        stage: str | None = None,
        service_id: str | None = None,
        strategy_tag: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        clauses: list[str] = []
        params: list[Any] = []
        if lead_id:
            clauses.append("lead_id = ?")
            params.append(lead_id)
        if stage:
            clauses.append("stage = ?")
            params.append(stage)
        if service_id:
            clauses.append("service_id = ?")
            params.append(service_id)
        if strategy_tag:
            clauses.append("strategy_tag = ?")
            params.append(strategy_tag)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        async with self._db.read() as conn:
            cnt_cur = await conn.execute(f"SELECT COUNT(*) AS cnt FROM deals {where_sql};", params)
            total = int((await cnt_cur.fetchone())["cnt"])
            await cnt_cur.close()

            cur = await conn.execute(
                f"SELECT * FROM deals {where_sql} ORDER BY updated_at DESC LIMIT ? OFFSET ?;",
                [*params, limit, offset],
            )
            rows = await cur.fetchall()
            await cur.close()
        return [_row_to_deal(row) for row in rows], total

    async def update(self, deal_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        sets: list[str] = []
        params: list[Any] = []
        for key, value in patch.items():
            if key not in _ALLOWED_UPDATE_FIELDS:
                continue
            if key == "pain_points":
                sets.append("pain_points_json = ?")
                params.append(dumps_json(value, []))
            elif key == "booking_url_sent":
                sets.append("booking_url_sent = ?")
                params.append(1 if value else 0)
            else:
                sets.append(f"{key} = ?")
                params.append(value)

        if not sets:
            return await self.get(deal_id)

        sets.append("updated_at = ?")
        params.append(utc_now_iso())
        params.append(deal_id)

        async with self._db.write() as conn:
            await conn.execute(f"UPDATE deals SET {', '.join(sets)} WHERE id = ?;", params)
            cursor = await conn.execute("SELECT * FROM deals WHERE id = ?;", (deal_id,))
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_deal(row) if row else None

    async def list_due_followups(self, now_iso: str, limit: int = 50) -> list[dict[str, Any]]:
        async with self._db.read() as conn:
            cursor = await conn.execute(
                """
                SELECT d.* FROM deals d
                JOIN leads l ON l.id = d.lead_id
                WHERE d.next_followup_at IS NOT NULL
                  AND d.next_followup_at <= ?
                  AND d.followup_count < d.max_followups
                  AND d.stage NOT IN ('closed_won', 'closed_lost', 'opted_out', 'meeting_booked')
                  AND l.do_not_contact = 0
                ORDER BY d.next_followup_at ASC
                LIMIT ?;
                """,
                (now_iso, limit),
            )
            rows = await cursor.fetchall()
            await cursor.close()
        return [_row_to_deal(row) for row in rows]

    async def cancel_followups_for_lead(self, lead_id: str) -> int:
        now = utc_now_iso()
        async with self._db.write() as conn:
            cursor = await conn.execute(
                """
                UPDATE deals
                SET next_followup_at = NULL,
                    stage = CASE
                        WHEN stage IN ('closed_won', 'closed_lost') THEN stage
                        ELSE 'opted_out'
                    END,
                    updated_at = ?
                WHERE lead_id = ?;
                """,
                (now, lead_id),
            )
            count = cursor.rowcount
            await cursor.close()
        return count
