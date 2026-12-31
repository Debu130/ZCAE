"""Factory for instantiating concrete repository adapters."""

from __future__ import annotations

from app.db.connection import DatabaseManager
from app.repositories.base import RepositorySet
from app.repositories.sqlite.analytics import SQLiteAnalyticsRepository
from app.repositories.sqlite.approvals import SQLiteApprovalRepository
from app.repositories.sqlite.audit import SQLiteAuditRepository
from app.repositories.sqlite.conversations import SQLiteConversationRepository
from app.repositories.sqlite.deals import SQLiteDealRepository
from app.repositories.sqlite.jobs import SQLiteJobRepository
from app.repositories.sqlite.leads import SQLiteLeadRepository
from app.repositories.sqlite.messages import SQLiteMessageRepository
from app.repositories.sqlite.oauth import SQLiteOAuthRepository
from app.repositories.sqlite.services import SQLiteServiceRepository
from app.repositories.sqlite.settings import SQLiteSettingsRepository
from app.repositories.sqlite.users import SQLiteUserRepository


def get_repositories(db_manager: DatabaseManager, backend: str = "sqlite") -> RepositorySet:
    """Create and return the configured repository set.

    Currently implements 'sqlite'. Future cloud backends ('postgres', 'supabase', 'firestore')
    can be plugged in here without modifying services or API routes.
    """
    normalized = backend.strip().lower()
    if normalized == "sqlite":
        return RepositorySet(
            leads=SQLiteLeadRepository(db_manager),
            services=SQLiteServiceRepository(db_manager),
            deals=SQLiteDealRepository(db_manager),
            messages=SQLiteMessageRepository(db_manager),
            approvals=SQLiteApprovalRepository(db_manager),
            jobs=SQLiteJobRepository(db_manager),
            settings=SQLiteSettingsRepository(db_manager),
            analytics=SQLiteAnalyticsRepository(db_manager),
            audit=SQLiteAuditRepository(db_manager),
            users=SQLiteUserRepository(db_manager),
            oauth=SQLiteOAuthRepository(db_manager),
            conversations=SQLiteConversationRepository(db_manager),
        )
    raise ValueError(f"Unsupported DB_BACKEND '{backend}'. Supported backends: sqlite.")
