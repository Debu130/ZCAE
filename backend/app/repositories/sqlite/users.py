"""SQLite repository for user accounts and per-user session token versions."""

from __future__ import annotations

from typing import Any

from app.db.connection import DatabaseManager
from app.repositories.sqlite._utils import new_id, utc_now_iso


def _row_to_user(row: Any) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "username": str(row["username"]),
        "email": row["email"],
        "password_hash": row["password_hash"],
        "role": str(row["role"]),
        "is_active": bool(row["is_active"]),
        "token_version": int(row["token_version"] or 0),
        "preferred_ai_provider": row["preferred_ai_provider"],
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
    }


class SQLiteUserRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    async def create(self, data: dict[str, Any]) -> dict[str, Any]:
        user_id = str(data.get("id") or new_id())
        now = utc_now_iso()
        username = str(data["username"]).strip()
        email = str(data["email"]).strip().lower() if data.get("email") else None
        password_hash = data.get("password_hash")
        role = str(data.get("role") or "user")
        is_active = 1 if data.get("is_active", True) else 0
        token_version = int(data.get("token_version", 0))
        preferred = data.get("preferred_ai_provider")

        async with self._db.write() as conn:
            await conn.execute(
                """
                INSERT INTO users (
                    id, username, email, password_hash, role, is_active,
                    token_version, preferred_ai_provider, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (
                    user_id,
                    username,
                    email,
                    password_hash,
                    role,
                    is_active,
                    token_version,
                    preferred,
                    now,
                    now,
                ),
            )
        user = await self.get(user_id)
        assert user is not None
        return user

    async def get(self, user_id: str) -> dict[str, Any] | None:
        async with self._db.read() as conn:
            cursor = await conn.execute("SELECT * FROM users WHERE id = ?;", (user_id,))
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_user(row) if row else None

    async def get_by_username(self, username: str) -> dict[str, Any] | None:
        cleaned = (username or "").strip()
        if not cleaned:
            return None
        async with self._db.read() as conn:
            cursor = await conn.execute(
                "SELECT * FROM users WHERE LOWER(username) = LOWER(?);",
                (cleaned,),
            )
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_user(row) if row else None

    async def get_by_email(self, email: str) -> dict[str, Any] | None:
        cleaned = (email or "").strip()
        if not cleaned:
            return None
        async with self._db.read() as conn:
            cursor = await conn.execute(
                "SELECT * FROM users WHERE LOWER(email) = LOWER(?);",
                (cleaned,),
            )
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_user(row) if row else None

    async def get_by_login(self, identifier: str) -> dict[str, Any] | None:
        cleaned = (identifier or "").strip()
        if not cleaned:
            return None
        if "@" in cleaned:
            user = await self.get_by_email(cleaned)
            if user:
                return user
        return await self.get_by_username(cleaned)

    async def update(self, user_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        allowed = {
            "username",
            "email",
            "password_hash",
            "is_active",
            "token_version",
            "preferred_ai_provider",
        }
        updates: list[str] = []
        params: list[Any] = []
        for key, value in patch.items():
            if key not in allowed:
                continue
            if key == "is_active":
                value = 1 if value else 0
            elif key == "email" and value is not None:
                value = str(value).strip().lower() or None
            updates.append(f"{key} = ?")
            params.append(value)

        if not updates:
            return await self.get(user_id)

        updates.append("updated_at = ?")
        params.append(utc_now_iso())
        params.append(user_id)

        async with self._db.write() as conn:
            await conn.execute(
                f"UPDATE users SET {', '.join(updates)} WHERE id = ?;",
                tuple(params),
            )
        return await self.get(user_id)

    async def increment_token_version(self, user_id: str) -> int:
        now = utc_now_iso()
        async with self._db.write() as conn:
            await conn.execute(
                "UPDATE users SET token_version = token_version + 1, updated_at = ? WHERE id = ?;",
                (now, user_id),
            )
            cursor = await conn.execute(
                "SELECT token_version FROM users WHERE id = ?;",
                (user_id,),
            )
            row = await cursor.fetchone()
            await cursor.close()
        return int(row["token_version"]) if row else 0
