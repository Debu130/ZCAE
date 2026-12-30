"""SQLite implementation of ServiceRepository."""

from __future__ import annotations

import re
from typing import Any

from app.db.connection import DatabaseManager
from app.repositories.sqlite._utils import dumps_json, loads_json, new_id, utc_now_iso

_ALLOWED_UPDATE_FIELDS = {
    "slug",
    "name",
    "category",
    "description",
    "currency",
    "target_price",
    "floor_price",
    "max_discount_pct",
    "delivery_time_days",
    "value_props",
    "faq",
    "objection_scripts",
    "is_active",
}


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    return slug or f"service-{new_id()[:8]}"


def _row_to_service(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "slug": row["slug"],
        "name": row["name"],
        "category": row["category"],
        "description": row["description"],
        "currency": row["currency"],
        "target_price": float(row["target_price"]),
        "floor_price": float(row["floor_price"]),
        "max_discount_pct": float(row["max_discount_pct"]),
        "delivery_time_days": int(row["delivery_time_days"]),
        "value_props": loads_json(row["value_props_json"], []),
        "faq": loads_json(row["faq_json"], []),
        "objection_scripts": loads_json(row["objection_scripts_json"], []),
        "is_active": bool(row["is_active"]),
        "is_custom": bool(row["is_custom"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


class SQLiteServiceRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    async def list(self, *, active_only: bool = False) -> list[dict[str, Any]]:
        where_sql = "WHERE is_active = 1" if active_only else ""
        async with self._db.read() as conn:
            cursor = await conn.execute(
                f"SELECT * FROM services {where_sql} ORDER BY is_custom ASC, created_at ASC, name ASC;"
            )
            rows = await cursor.fetchall()
            await cursor.close()
        return [_row_to_service(row) for row in rows]

    async def count(self) -> int:
        async with self._db.read() as conn:
            cursor = await conn.execute("SELECT COUNT(*) AS cnt FROM services;")
            row = await cursor.fetchone()
            await cursor.close()
        return int(row["cnt"]) if row else 0

    async def get(self, service_id: str) -> dict[str, Any] | None:
        async with self._db.read() as conn:
            cursor = await conn.execute("SELECT * FROM services WHERE id = ?;", (service_id,))
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_service(row) if row else None

    async def get_by_slug(self, slug: str) -> dict[str, Any] | None:
        async with self._db.read() as conn:
            cursor = await conn.execute("SELECT * FROM services WHERE slug = ?;", (slug,))
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_service(row) if row else None

    async def create(self, data: dict[str, Any]) -> dict[str, Any]:
        service_id = data.get("id") or new_id()
        slug = data.get("slug") or _slugify(data["name"])
        now = utc_now_iso()

        async with self._db.write() as conn:
            await conn.execute(
                """
                INSERT INTO services (
                    id, slug, name, category, description, currency,
                    target_price, floor_price, max_discount_pct, delivery_time_days,
                    value_props_json, faq_json, objection_scripts_json,
                    is_active, is_custom, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    service_id,
                    slug,
                    data["name"],
                    data.get("category") or data["name"],
                    data.get("description") or "",
                    data.get("currency") or "INR",
                    float(data.get("target_price", 0)),
                    float(data.get("floor_price", 0)),
                    float(data.get("max_discount_pct", 15)),
                    int(data.get("delivery_time_days", 14)),
                    dumps_json(data.get("value_props"), []),
                    dumps_json(data.get("faq"), []),
                    dumps_json(data.get("objection_scripts"), []),
                    1 if data.get("is_active", True) else 0,
                    1 if data.get("is_custom", True) else 0,
                    now,
                    now,
                ),
            )
            cursor = await conn.execute("SELECT * FROM services WHERE id = ?;", (service_id,))
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_service(row)

    async def update(self, service_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        sets: list[str] = []
        params: list[Any] = []
        for key, value in patch.items():
            if key not in _ALLOWED_UPDATE_FIELDS:
                continue
            if key in {"value_props", "faq", "objection_scripts"}:
                sets.append(f"{key}_json = ?")
                params.append(dumps_json(value, []))
            elif key == "is_active":
                sets.append("is_active = ?")
                params.append(1 if value else 0)
            else:
                sets.append(f"{key} = ?")
                params.append(value)

        if not sets:
            return await self.get(service_id)

        sets.append("updated_at = ?")
        params.append(utc_now_iso())
        params.append(service_id)

        async with self._db.write() as conn:
            await conn.execute(
                f"UPDATE services SET {', '.join(sets)} WHERE id = ?;",
                params,
            )
            cursor = await conn.execute("SELECT * FROM services WHERE id = ?;", (service_id,))
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_service(row) if row else None

    async def delete(self, service_id: str) -> tuple[bool, str]:
        """Hard-delete custom services; soft-deactivate built-in default services."""
        existing = await self.get(service_id)
        if not existing:
            return False, "not_found"
        async with self._db.write() as conn:
            if existing["is_custom"]:
                await conn.execute("DELETE FROM services WHERE id = ?;", (service_id,))
                return True, "deleted"
            await conn.execute(
                "UPDATE services SET is_active = 0, updated_at = ? WHERE id = ?;",
                (utc_now_iso(), service_id),
            )
            return True, "deactivated"
