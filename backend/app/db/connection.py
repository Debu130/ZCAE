"""Async SQLite connection manager with WAL mode and foreign key enforcement."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite


class DatabaseManager:
    """Manages an async SQLite connection pool/handle configured for WAL concurrency."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self._conn: aiosqlite.Connection | None = None
        self._write_lock = asyncio.Lock()

    async def connect(self) -> aiosqlite.Connection:
        """Open the SQLite connection and configure WAL, foreign keys, and timeouts."""
        if self._conn is not None:
            return self._conn

        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = await aiosqlite.connect(str(self.db_path), timeout=5.0)
        conn.row_factory = aiosqlite.Row
        await conn.execute("PRAGMA journal_mode=WAL;")
        await conn.execute("PRAGMA synchronous=NORMAL;")
        await conn.execute("PRAGMA foreign_keys=ON;")
        await conn.execute("PRAGMA busy_timeout=5000;")
        await conn.commit()
        self._conn = conn
        return conn

    async def close(self) -> None:
        """Close the underlying SQLite connection if open."""
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    @property
    def is_connected(self) -> bool:
        return self._conn is not None

    async def get_connection(self) -> aiosqlite.Connection:
        """Return the active connection, opening it if necessary."""
        if self._conn is None:
            return await self.connect()
        return self._conn

    @asynccontextmanager
    async def read(self) -> AsyncIterator[aiosqlite.Connection]:
        """Yield connection for read queries."""
        conn = await self.get_connection()
        yield conn

    @asynccontextmanager
    async def write(self) -> AsyncIterator[aiosqlite.Connection]:
        """Serialize write transactions with an asyncio.Lock for clean SQLite WAL behavior."""
        conn = await self.get_connection()
        async with self._write_lock:
            try:
                yield conn
                await conn.commit()
            except Exception:
                await conn.rollback()
                raise

    async def ping(self) -> bool:
        """Verify database connectivity and WAL readiness."""
        try:
            conn = await self.get_connection()
            cursor = await conn.execute("SELECT 1;")
            row = await cursor.fetchone()
            await cursor.close()
            return row is not None and row[0] == 1
        except Exception:
            return False

    async def get_journal_mode(self) -> str:
        """Return the active SQLite journal mode."""
        conn = await self.get_connection()
        cursor = await conn.execute("PRAGMA journal_mode;")
        row = await cursor.fetchone()
        await cursor.close()
        return str(row[0]).lower() if row else "unknown"
