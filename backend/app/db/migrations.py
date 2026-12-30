"""Idempotent SQL migration runner tracking applied versions in schema_migrations."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from app.db.connection import DatabaseManager

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


async def run_migrations(
    db: DatabaseManager,
    migrations_dir: Path | None = None,
) -> list[str]:
    """Apply all pending .sql migrations in sorted filename order.

    Returns the list of migration version names newly applied.
    """
    target_dir = migrations_dir or MIGRATIONS_DIR
    if not target_dir.exists():
        raise FileNotFoundError(f"Migrations directory not found: {target_dir}")

    applied_now: list[str] = []
    async with db.write() as conn:
        await conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version TEXT PRIMARY KEY,
                applied_at TEXT NOT NULL
            );
            """
        )
        cursor = await conn.execute("SELECT version FROM schema_migrations;")
        existing_rows = await cursor.fetchall()
        await cursor.close()
        applied_versions = {str(row[0]) for row in existing_rows}

        for sql_file in sorted(target_dir.glob("*.sql")):
            version = sql_file.name
            if version in applied_versions:
                continue
            script = sql_file.read_text(encoding="utf-8")
            await conn.executescript(script)
            await conn.execute(
                "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?);",
                (version, _utc_now_iso()),
            )
            applied_now.append(version)

    return applied_now
