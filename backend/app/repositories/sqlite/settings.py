"""SQLite implementation of SettingsRepository (non-secret settings + encrypted secrets)."""

from __future__ import annotations

from typing import Any

from app.db.connection import DatabaseManager
from app.repositories.sqlite._utils import dumps_json, loads_json, utc_now_iso


class SQLiteSettingsRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    async def get_all(self) -> dict[str, Any]:
        async with self._db.read() as conn:
            cursor = await conn.execute("SELECT key, value_json FROM settings;")
            rows = await cursor.fetchall()
            await cursor.close()
        return {str(row["key"]): loads_json(row["value_json"], None) for row in rows}

    async def get(self, key: str, default: Any = None) -> Any:
        async with self._db.read() as conn:
            cursor = await conn.execute("SELECT value_json FROM settings WHERE key = ?;", (key,))
            row = await cursor.fetchone()
            await cursor.close()
        if not row:
            return default
        return loads_json(row["value_json"], default)

    async def set(self, key: str, value: Any) -> None:
        now = utc_now_iso()
        async with self._db.write() as conn:
            await conn.execute(
                """
                INSERT INTO settings (key, value_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at;
                """,
                (key, dumps_json(value, None), now),
            )

    async def set_many(self, values: dict[str, Any]) -> None:
        if not values:
            return
        now = utc_now_iso()
        async with self._db.write() as conn:
            for key, value in values.items():
                await conn.execute(
                    """
                    INSERT INTO settings (key, value_json, updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at;
                    """,
                    (key, dumps_json(value, None), now),
                )

    async def get_secret_ciphertext(self, key: str) -> tuple[str, str] | None:
        async with self._db.read() as conn:
            cursor = await conn.execute(
                "SELECT ciphertext, hint FROM secrets WHERE key = ?;", (key,)
            )
            row = await cursor.fetchone()
            await cursor.close()
        if not row:
            return None
        return str(row["ciphertext"]), str(row["hint"])

    async def set_secret_ciphertext(self, key: str, ciphertext: str, hint: str) -> None:
        now = utc_now_iso()
        async with self._db.write() as conn:
            await conn.execute(
                """
                INSERT INTO secrets (key, ciphertext, hint, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    ciphertext = excluded.ciphertext,
                    hint = excluded.hint,
                    updated_at = excluded.updated_at;
                """,
                (key, ciphertext, hint, now),
            )

    async def delete_secret(self, key: str) -> bool:
        async with self._db.write() as conn:
            cursor = await conn.execute("DELETE FROM secrets WHERE key = ?;", (key,))
            deleted = cursor.rowcount > 0
            await cursor.close()
        return deleted

    async def list_secret_metadata(self) -> dict[str, dict[str, Any]]:
        """Return ONLY presence hints and timestamps — never ciphertext or plaintext."""
        async with self._db.read() as conn:
            cursor = await conn.execute("SELECT key, hint, updated_at FROM secrets;")
            rows = await cursor.fetchall()
            await cursor.close()
        return {
            str(row["key"]): {
                "is_set": True,
                "hint": str(row["hint"]),
                "updated_at": str(row["updated_at"]),
            }
            for row in rows
        }
