"""SQLite implementation of LeadRepository."""

from __future__ import annotations

from typing import Any

from app.db.connection import DatabaseManager
from app.repositories.sqlite._utils import dumps_json, loads_json, new_id, utc_now_iso
from app.services.dedup import phone_dedup_variants

_ALLOWED_UPDATE_FIELDS = {
    "business_name",
    "contact_name",
    "email",
    "email_normalized",
    "phone",
    "phone_normalized",
    "website",
    "socials",
    "city",
    "category",
    "language",
    "language_override",
    "source_pdf_id",
    "raw_text",
    "enrichment",
    "enrichment_status",
    "dedup_hash",
    "do_not_contact",
    "dnc_reason",
    "dnc_at",
    "status",
}


def _row_to_lead(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "business_name": row["business_name"],
        "contact_name": row["contact_name"],
        "email": row["email"],
        "email_normalized": row["email_normalized"],
        "phone": row["phone"],
        "phone_normalized": row["phone_normalized"],
        "website": row["website"],
        "socials": loads_json(row["socials_json"], {}),
        "city": row["city"],
        "category": row["category"],
        "language": row["language"],
        "language_override": bool(row["language_override"]),
        "source_pdf_id": row["source_pdf_id"],
        "raw_text": row["raw_text"],
        "enrichment": loads_json(row["enrichment_json"], {}),
        "enrichment_status": row["enrichment_status"],
        "dedup_hash": row["dedup_hash"],
        "do_not_contact": bool(row["do_not_contact"]),
        "dnc_reason": row["dnc_reason"],
        "dnc_at": row["dnc_at"],
        "status": row["status"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _normalize_email(email: str | None) -> str | None:
    if not email:
        return None
    cleaned = email.strip().lower()
    return cleaned or None


def _normalize_phone(phone: str | None) -> str | None:
    if not phone:
        return None
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) < 7:
        return None
    return digits


class SQLiteLeadRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    async def create(self, data: dict[str, Any]) -> dict[str, Any]:
        lead_id = data.get("id") or new_id()
        now = utc_now_iso()
        email = data.get("email")
        phone = data.get("phone")
        email_norm = data.get("email_normalized")
        if email_norm is None and email is not None:
            email_norm = _normalize_email(email)
        phone_norm = data.get("phone_normalized")
        if phone_norm is None and phone is not None:
            phone_norm = _normalize_phone(phone)

        async with self._db.write() as conn:
            await conn.execute(
                """
                INSERT INTO leads (
                    id, business_name, contact_name, email, email_normalized,
                    phone, phone_normalized, website, socials_json, city, category,
                    language, language_override, source_pdf_id, raw_text,
                    enrichment_json, enrichment_status, dedup_hash,
                    do_not_contact, dnc_reason, dnc_at, status, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    lead_id,
                    data["business_name"],
                    data.get("contact_name"),
                    email,
                    email_norm,
                    phone,
                    phone_norm,
                    data.get("website"),
                    dumps_json(data.get("socials"), {}),
                    data.get("city"),
                    data.get("category"),
                    data.get("language") or "en",
                    1 if data.get("language_override") else 0,
                    data.get("source_pdf_id"),
                    data.get("raw_text"),
                    dumps_json(data.get("enrichment"), {}),
                    data.get("enrichment_status") or "none",
                    data.get("dedup_hash"),
                    1 if data.get("do_not_contact") else 0,
                    data.get("dnc_reason"),
                    data.get("dnc_at"),
                    data.get("status") or "new",
                    now,
                    now,
                ),
            )
            cursor = await conn.execute("SELECT * FROM leads WHERE id = ?;", (lead_id,))
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_lead(row)

    async def get(self, lead_id: str) -> dict[str, Any] | None:
        async with self._db.read() as conn:
            cursor = await conn.execute("SELECT * FROM leads WHERE id = ?;", (lead_id,))
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_lead(row) if row else None

    async def list(
        self,
        *,
        status: str | None = None,
        language: str | None = None,
        service_id: str | None = None,
        dnc: bool | None = None,
        q: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        where_clauses: list[str] = []
        params: list[Any] = []

        if status:
            where_clauses.append("l.status = ?")
            params.append(status)
        if language:
            where_clauses.append("l.language = ?")
            params.append(language)
        if dnc is not None:
            where_clauses.append("l.do_not_contact = ?")
            params.append(1 if dnc else 0)
        if service_id:
            where_clauses.append(
                "EXISTS (SELECT 1 FROM deals d WHERE d.lead_id = l.id AND d.service_id = ?)"
            )
            params.append(service_id)
        if q and q.strip():
            like_q = f"%{q.strip()}%"
            where_clauses.append(
                "(l.business_name LIKE ? OR l.contact_name LIKE ? OR l.email LIKE ? OR l.phone LIKE ? OR l.city LIKE ? OR l.category LIKE ?)"
            )
            params.extend([like_q, like_q, like_q, like_q, like_q, like_q])

        where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

        async with self._db.read() as conn:
            count_cursor = await conn.execute(
                f"SELECT COUNT(*) AS cnt FROM leads l {where_sql};",
                params,
            )
            total = int((await count_cursor.fetchone())["cnt"])
            await count_cursor.close()

            list_cursor = await conn.execute(
                f"SELECT l.* FROM leads l {where_sql} ORDER BY l.created_at DESC LIMIT ? OFFSET ?;",
                [*params, limit, offset],
            )
            rows = await list_cursor.fetchall()
            await list_cursor.close()

        return [_row_to_lead(row) for row in rows], total

    async def update(self, lead_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        sets: list[str] = []
        params: list[Any] = []

        effective = dict(patch)
        if "email" in effective and "email_normalized" not in effective:
            effective["email_normalized"] = _normalize_email(effective["email"])
        if "phone" in effective and "phone_normalized" not in effective:
            effective["phone_normalized"] = _normalize_phone(effective["phone"])

        for key, value in effective.items():
            if key not in _ALLOWED_UPDATE_FIELDS:
                continue
            if key == "socials":
                sets.append("socials_json = ?")
                params.append(dumps_json(value, {}))
            elif key == "enrichment":
                sets.append("enrichment_json = ?")
                params.append(dumps_json(value, {}))
            elif key in {"language_override", "do_not_contact"}:
                sets.append(f"{key} = ?")
                params.append(1 if value else 0)
            else:
                sets.append(f"{key} = ?")
                params.append(value)

        if not sets:
            return await self.get(lead_id)

        sets.append("updated_at = ?")
        params.append(utc_now_iso())
        params.append(lead_id)

        async with self._db.write() as conn:
            await conn.execute(
                f"UPDATE leads SET {', '.join(sets)} WHERE id = ?;",
                params,
            )
            cursor = await conn.execute("SELECT * FROM leads WHERE id = ?;", (lead_id,))
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_lead(row) if row else None

    async def delete(self, lead_id: str) -> bool:
        async with self._db.write() as conn:
            cursor = await conn.execute("DELETE FROM leads WHERE id = ?;", (lead_id,))
            deleted = cursor.rowcount > 0
            await cursor.close()
        return deleted

    async def find_duplicate(
        self,
        *,
        email_normalized: str | None = None,
        phone_normalized: str | None = None,
        dedup_hash: str | None = None,
    ) -> dict[str, Any] | None:
        clauses: list[str] = []
        params: list[Any] = []
        if email_normalized:
            clauses.append("email_normalized = ?")
            params.append(email_normalized)
        if phone_normalized:
            variants = phone_dedup_variants(phone_normalized)
            placeholders = ", ".join("?" for _ in variants)
            clauses.append(f"phone_normalized IN ({placeholders})")
            params.extend(variants)
        if dedup_hash:
            clauses.append("dedup_hash = ?")
            params.append(dedup_hash)
        if not clauses:
            return None

        async with self._db.read() as conn:
            cursor = await conn.execute(
                f"SELECT * FROM leads WHERE {' OR '.join(clauses)} LIMIT 1;",
                params,
            )
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_lead(row) if row else None

    async def find_by_email(self, email_normalized: str) -> dict[str, Any] | None:
        if not email_normalized:
            return None
        async with self._db.read() as conn:
            cursor = await conn.execute(
                "SELECT * FROM leads WHERE email_normalized = ? ORDER BY updated_at DESC LIMIT 1;",
                (email_normalized.strip().lower(),),
            )
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_lead(row) if row else None

    async def mark_opt_out(self, lead_id: str, reason: str) -> dict[str, Any] | None:
        now = utc_now_iso()
        return await self.update(
            lead_id,
            {
                "do_not_contact": True,
                "dnc_reason": reason,
                "dnc_at": now,
                "status": "opted_out",
            },
        )
