"""SQLite repository for per-user OAuth connections and PKCE pending states.

SECURITY: Plaintext OAuth access/refresh/id tokens are NEVER stored here.
"""

from __future__ import annotations

from typing import Any

from app.db.connection import DatabaseManager
from app.repositories.sqlite._utils import dumps_json, loads_json, new_id, utc_now_iso
from app.security.oauth_pkce import verify_state


def _row_to_connection(row: Any) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "user_id": str(row["user_id"]),
        "provider": str(row["provider"]),
        "mode": str(row["mode"]),
        "state": str(row["state"]),
        "client_id": row["client_id"],
        "ext_agent_host_id": row["ext_agent_host_id"],
        "account_email": row["account_email"],
        "account_sub": row["account_sub"],
        "plan_type": row["plan_type"],
        "granted_scopes": loads_json(row["granted_scopes_json"], []),
        "has_plan_usage_scope": bool(row["has_plan_usage_scope"]),
        "expires_at": row["expires_at"],
        "earliest_refresh_at": row["earliest_refresh_at"],
        "last_verified_at": row["last_verified_at"],
        "last_error": row["last_error"],
        "connected_at": row["connected_at"],
        "disconnected_at": row["disconnected_at"],
        "created_at": str(row["created_at"]),
        "updated_at": str(row["updated_at"]),
    }


def _row_to_pending(row: Any) -> dict[str, Any]:
    return {
        "state_hash": str(row["state_hash"]),
        "user_id": str(row["user_id"]),
        "provider": str(row["provider"]),
        "redirect_uri": str(row["redirect_uri"]),
        "code_verifier_ciphertext": str(row["code_verifier_ciphertext"]),
        "nonce": str(row["nonce"]),
        "client_id": str(row["client_id"]),
        "ext_agent_host_id": row["ext_agent_host_id"],
        "mode": str(row["mode"]),
        "expires_at": str(row["expires_at"]),
        "used_at": row["used_at"],
        "created_at": str(row["created_at"]),
    }


class SQLiteOAuthRepository:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    async def get_connection(self, user_id: str, provider: str) -> dict[str, Any] | None:
        async with self._db.read() as conn:
            cursor = await conn.execute(
                "SELECT * FROM oauth_connections WHERE user_id = ? AND provider = ?;",
                (user_id, provider),
            )
            row = await cursor.fetchone()
            await cursor.close()
        return _row_to_connection(row) if row else None

    async def upsert_connection(
        self, user_id: str, provider: str, data: dict[str, Any]
    ) -> dict[str, Any]:
        existing = await self.get_connection(user_id, provider)
        now = utc_now_iso()

        if existing is None:
            conn_id = str(data.get("id") or new_id())
            scopes_json = dumps_json(data.get("granted_scopes"), [])
            async with self._db.write() as conn:
                await conn.execute(
                    """
                    INSERT INTO oauth_connections (
                        id, user_id, provider, mode, state, client_id, ext_agent_host_id,
                        account_email, account_sub, plan_type, granted_scopes_json,
                        has_plan_usage_scope, expires_at, earliest_refresh_at,
                        last_verified_at, last_error, connected_at, disconnected_at,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                    """,
                    (
                        conn_id,
                        user_id,
                        provider,
                        str(data.get("mode") or "open_source_local"),
                        str(data.get("state") or "not_connected"),
                        data.get("client_id"),
                        data.get("ext_agent_host_id"),
                        data.get("account_email"),
                        data.get("account_sub"),
                        data.get("plan_type"),
                        scopes_json,
                        1 if data.get("has_plan_usage_scope") else 0,
                        data.get("expires_at"),
                        data.get("earliest_refresh_at"),
                        data.get("last_verified_at"),
                        data.get("last_error"),
                        data.get("connected_at"),
                        data.get("disconnected_at"),
                        now,
                        now,
                    ),
                )
        else:
            allowed = {
                "mode",
                "state",
                "client_id",
                "ext_agent_host_id",
                "account_email",
                "account_sub",
                "plan_type",
                "granted_scopes",
                "has_plan_usage_scope",
                "expires_at",
                "earliest_refresh_at",
                "last_verified_at",
                "last_error",
                "connected_at",
                "disconnected_at",
            }
            updates: list[str] = []
            params: list[Any] = []
            for key, value in data.items():
                if key not in allowed:
                    continue
                if key == "granted_scopes":
                    updates.append("granted_scopes_json = ?")
                    params.append(dumps_json(value, []))
                elif key == "has_plan_usage_scope":
                    updates.append("has_plan_usage_scope = ?")
                    params.append(1 if value else 0)
                else:
                    updates.append(f"{key} = ?")
                    params.append(value)
            updates.append("updated_at = ?")
            params.append(now)
            params.extend([user_id, provider])
            async with self._db.write() as conn:
                await conn.execute(
                    f"UPDATE oauth_connections SET {', '.join(updates)} WHERE user_id = ? AND provider = ?;",
                    tuple(params),
                )

        row = await self.get_connection(user_id, provider)
        assert row is not None
        return row

    async def create_pending_state(self, data: dict[str, Any]) -> dict[str, Any]:
        now = utc_now_iso()
        async with self._db.write() as conn:
            await conn.execute(
                """
                INSERT INTO oauth_pending_states (
                    state_hash, user_id, provider, redirect_uri,
                    code_verifier_ciphertext, nonce, client_id,
                    ext_agent_host_id, mode, expires_at, used_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?);
                """,
                (
                    str(data["state_hash"]),
                    str(data["user_id"]),
                    str(data["provider"]),
                    str(data["redirect_uri"]),
                    str(data["code_verifier_ciphertext"]),
                    str(data["nonce"]),
                    str(data["client_id"]),
                    data.get("ext_agent_host_id"),
                    str(data["mode"]),
                    str(data["expires_at"]),
                    now,
                ),
            )
            cursor = await conn.execute(
                "SELECT * FROM oauth_pending_states WHERE state_hash = ?;",
                (str(data["state_hash"]),),
            )
            row = await cursor.fetchone()
            await cursor.close()
        assert row is not None
        return _row_to_pending(row)

    async def consume_pending_state(
        self,
        state_hash: str,
        *,
        now_iso: str,
        expected_user_id: str | None = None,
    ) -> dict[str, Any] | None:
        """Atomically mark a pending state as used if unused, unexpired, and matching user."""
        async with self._db.write() as conn:
            cursor = await conn.execute(
                "SELECT * FROM oauth_pending_states WHERE state_hash = ?;",
                (state_hash,),
            )
            row = await cursor.fetchone()
            await cursor.close()
            if row is None:
                return None
            pending = _row_to_pending(row)
            if not verify_state(pending["state_hash"], state_hash):
                return None
            if pending["used_at"] is not None:
                return None
            if pending["expires_at"] <= now_iso:
                return None
            if expected_user_id is not None and pending["user_id"] != expected_user_id:
                return None
            upd = await conn.execute(
                "UPDATE oauth_pending_states SET used_at = ? WHERE state_hash = ? AND used_at IS NULL;",
                (now_iso, state_hash),
            )
            if int(upd.rowcount or 0) != 1:
                return None
            pending["used_at"] = now_iso
            return pending

    async def cleanup_expired_states(self, now_iso: str) -> int:
        async with self._db.write() as conn:
            cursor = await conn.execute(
                "DELETE FROM oauth_pending_states WHERE expires_at <= ? OR used_at IS NOT NULL;",
                (now_iso,),
            )
            return int(cursor.rowcount or 0)
