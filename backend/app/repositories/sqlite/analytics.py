"""SQLite implementation of AnalyticsRepository."""

from __future__ import annotations

from typing import Any

from app.db.connection import DatabaseManager
from app.repositories.sqlite._utils import new_id, utc_now_iso


def _row_to_ai_run(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "provider": row["provider"],
        "model": row["model"],
        "task_type": row["task_type"],
        "lead_id": row["lead_id"],
        "status": row["status"],
        "latency_ms": int(row["latency_ms"]),
        "prompt_tokens_est": int(row["prompt_tokens_est"]),
        "completion_tokens_est": int(row["completion_tokens_est"]),
        "error_message": row["error_message"],
        "created_at": row["created_at"],
    }


def _row_to_event(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "event_type": row["event_type"],
        "channel": row["channel"],
        "service_id": row["service_id"],
        "strategy_tag": row["strategy_tag"],
        "lead_id": row["lead_id"],
        "deal_id": row["deal_id"],
        "value": float(row["value"]) if row["value"] is not None else None,
        "created_at": row["created_at"],
    }


class SQLiteAnalyticsRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    async def log_ai_run(self, data: dict[str, Any]) -> dict[str, Any]:
        run_id = data.get("id") or new_id()
        now = utc_now_iso()
        async with self._db.write() as conn:
            await conn.execute(
                """
                INSERT INTO ai_runs (
                    id, provider, model, task_type, lead_id, status,
                    latency_ms, prompt_tokens_est, completion_tokens_est,
                    error_message, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    run_id,
                    data["provider"],
                    data["model"],
                    data["task_type"],
                    data.get("lead_id"),
                    data["status"],
                    int(data.get("latency_ms", 0)),
                    int(data.get("prompt_tokens_est", 0)),
                    int(data.get("completion_tokens_est", 0)),
                    data.get("error_message"),
                    now,
                ),
            )
            cursor = await conn.execute("SELECT * FROM ai_runs WHERE id = ?;", (run_id,))
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_ai_run(row)

    async def list_ai_runs(self, *, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        async with self._db.read() as conn:
            cursor = await conn.execute(
                "SELECT * FROM ai_runs ORDER BY created_at DESC LIMIT ? OFFSET ?;",
                (limit, offset),
            )
            rows = await cursor.fetchall()
            await cursor.close()
        return [_row_to_ai_run(row) for row in rows]

    async def record_event(self, data: dict[str, Any]) -> dict[str, Any]:
        event_id = data.get("id") or new_id()
        now = utc_now_iso()
        async with self._db.write() as conn:
            await conn.execute(
                """
                INSERT INTO outreach_events (
                    id, event_type, channel, service_id, strategy_tag,
                    lead_id, deal_id, value, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    event_id,
                    data["event_type"],
                    data.get("channel"),
                    data.get("service_id"),
                    data.get("strategy_tag"),
                    data.get("lead_id"),
                    data.get("deal_id"),
                    data.get("value"),
                    now,
                ),
            )
            cursor = await conn.execute("SELECT * FROM outreach_events WHERE id = ?;", (event_id,))
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_event(row)

    async def count_events_since(
        self,
        *,
        event_type: str,
        since_iso: str,
        channel: str | None = None,
    ) -> int:
        clauses = ["event_type = ?", "created_at >= ?"]
        params: list[Any] = [event_type, since_iso]
        if channel:
            clauses.append("channel = ?")
            params.append(channel)
        async with self._db.read() as conn:
            cursor = await conn.execute(
                f"SELECT COUNT(*) AS cnt FROM outreach_events WHERE {' AND '.join(clauses)};",
                params,
            )
            row = await cursor.fetchone()
            await cursor.close()
        return int(row["cnt"]) if row else 0

    async def get_overview_counts(self, today_start_iso: str) -> dict[str, Any]:
        async with self._db.read() as conn:
            cur = await conn.execute("SELECT COUNT(*) AS cnt FROM leads;")
            total_leads = int((await cur.fetchone())["cnt"])
            await cur.close()

            cur = await conn.execute("SELECT COUNT(*) AS cnt FROM leads WHERE do_not_contact = 1;")
            opted_out = int((await cur.fetchone())["cnt"])
            await cur.close()

            cur = await conn.execute("SELECT COUNT(*) AS cnt FROM deals;")
            total_deals = int((await cur.fetchone())["cnt"])
            await cur.close()

            cur = await conn.execute(
                "SELECT COUNT(*) AS cnt FROM approval_queue WHERE status = 'pending';"
            )
            pending_approvals = int((await cur.fetchone())["cnt"])
            await cur.close()

            cur = await conn.execute(
                """
                SELECT event_type, COUNT(*) AS cnt
                FROM outreach_events
                GROUP BY event_type;
                """
            )
            event_rows = await cur.fetchall()
            await cur.close()
            event_counts = {str(r["event_type"]): int(r["cnt"]) for r in event_rows}

            cur = await conn.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM outreach_events
                WHERE event_type = 'send' AND created_at >= ?;
                """,
                (today_start_iso,),
            )
            sends_today = int((await cur.fetchone())["cnt"])
            await cur.close()

            cur = await conn.execute(
                """
                SELECT COUNT(*) AS cnt
                FROM outreach_events
                WHERE event_type = 'send' AND channel = 'gmail' AND created_at >= ?;
                """,
                (today_start_iso,),
            )
            gmail_sends_today = int((await cur.fetchone())["cnt"])
            await cur.close()

        return {
            "total_leads": total_leads,
            "opted_out_leads": opted_out,
            "total_deals": total_deals,
            "pending_approvals": pending_approvals,
            "sent_count": event_counts.get("send", 0),
            "reply_count": event_counts.get("reply", 0),
            "meeting_count": event_counts.get("meeting", 0),
            "close_won_count": event_counts.get("close_won", 0),
            "close_lost_count": event_counts.get("close_lost", 0),
            "sends_today": sends_today,
            "gmail_sends_today": gmail_sends_today,
        }

    async def get_breakdown_by_service(self) -> list[dict[str, Any]]:
        async with self._db.read() as conn:
            cursor = await conn.execute(
                """
                SELECT
                    s.id AS service_id,
                    s.name AS service_name,
                    s.slug AS service_slug,
                    SUM(CASE WHEN e.event_type = 'send' THEN 1 ELSE 0 END) AS sent_count,
                    SUM(CASE WHEN e.event_type = 'reply' THEN 1 ELSE 0 END) AS reply_count,
                    SUM(CASE WHEN e.event_type = 'meeting' THEN 1 ELSE 0 END) AS meeting_count,
                    SUM(CASE WHEN e.event_type = 'close_won' THEN 1 ELSE 0 END) AS close_won_count,
                    SUM(CASE WHEN e.event_type = 'close_won' THEN COALESCE(e.value, 0) ELSE 0 END) AS revenue
                FROM services s
                LEFT JOIN outreach_events e ON e.service_id = s.id
                GROUP BY s.id, s.name, s.slug
                ORDER BY sent_count DESC, s.name ASC;
                """
            )
            rows = await cursor.fetchall()
            await cursor.close()
        return [
            {
                "service_id": row["service_id"],
                "service_name": row["service_name"],
                "service_slug": row["service_slug"],
                "sent_count": int(row["sent_count"] or 0),
                "reply_count": int(row["reply_count"] or 0),
                "meeting_count": int(row["meeting_count"] or 0),
                "close_won_count": int(row["close_won_count"] or 0),
                "revenue": float(row["revenue"] or 0.0),
            }
            for row in rows
        ]

    async def get_breakdown_by_strategy(self) -> list[dict[str, Any]]:
        async with self._db.read() as conn:
            cursor = await conn.execute(
                """
                SELECT
                    COALESCE(strategy_tag, 'untagged') AS strategy_tag,
                    COALESCE(channel, 'unknown') AS channel,
                    SUM(CASE WHEN event_type = 'send' THEN 1 ELSE 0 END) AS sent_count,
                    SUM(CASE WHEN event_type = 'reply' THEN 1 ELSE 0 END) AS reply_count,
                    SUM(CASE WHEN event_type = 'meeting' THEN 1 ELSE 0 END) AS meeting_count,
                    SUM(CASE WHEN event_type = 'close_won' THEN 1 ELSE 0 END) AS close_won_count,
                    SUM(CASE WHEN event_type = 'close_won' THEN COALESCE(value, 0) ELSE 0 END) AS revenue
                FROM outreach_events
                GROUP BY COALESCE(strategy_tag, 'untagged'), COALESCE(channel, 'unknown')
                ORDER BY sent_count DESC;
                """
            )
            rows = await cursor.fetchall()
            await cursor.close()
        return [
            {
                "strategy_tag": row["strategy_tag"],
                "channel": row["channel"],
                "sent_count": int(row["sent_count"] or 0),
                "reply_count": int(row["reply_count"] or 0),
                "meeting_count": int(row["meeting_count"] or 0),
                "close_won_count": int(row["close_won_count"] or 0),
                "revenue": float(row["revenue"] or 0.0),
            }
            for row in rows
        ]
