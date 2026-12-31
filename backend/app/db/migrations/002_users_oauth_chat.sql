-- Zero-Cost AI Executive — Multi-User Isolation, OpenAI SIWC OAuth & In-App Chat Schema (002_users_oauth_chat.sql)
-- All timestamps are ISO-8601 UTC strings; all PKs are TEXT UUIDv4.
-- SECURITY: Plaintext OAuth tokens are NEVER stored in oauth_connections or oauth_pending_states.
-- Access/refresh/id tokens live encrypted in the Fernet `secrets` vault under per-user keys:
--   oauth:chatgpt:{user_id}:access_token
--   oauth:chatgpt:{user_id}:refresh_token
--   oauth:chatgpt:{user_id}:id_token

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    email TEXT UNIQUE COLLATE NOCASE,
    password_hash TEXT,
    role TEXT NOT NULL DEFAULT 'user' CHECK(role IN ('admin', 'user')),
    is_active INTEGER NOT NULL DEFAULT 1,
    token_version INTEGER NOT NULL DEFAULT 0,
    preferred_ai_provider TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- Seed default local owner account so existing single-user password/passwordless auth works seamlessly.
INSERT OR IGNORE INTO users (
    id, username, email, password_hash, role, is_active, token_version, preferred_ai_provider, created_at, updated_at
) VALUES (
    'default-admin',
    'admin',
    'admin@localhost',
    NULL,
    'admin',
    1,
    0,
    NULL,
    strftime('%Y-%m-%dT%H:%M:%f+00:00', 'now'),
    strftime('%Y-%m-%dT%H:%M:%f+00:00', 'now')
);

CREATE TABLE IF NOT EXISTS oauth_connections (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    provider TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT 'open_source_local',
    state TEXT NOT NULL DEFAULT 'not_connected' CHECK(
        state IN (
            'not_connected',
            'connecting',
            'authorization_required',
            'connected',
            'expired',
            'connection_failed',
            'disconnected'
        )
    ),
    client_id TEXT,
    ext_agent_host_id TEXT,
    account_email TEXT,
    account_sub TEXT,
    plan_type TEXT,
    granted_scopes_json TEXT NOT NULL DEFAULT '[]',
    has_plan_usage_scope INTEGER NOT NULL DEFAULT 0,
    expires_at TEXT,
    earliest_refresh_at TEXT,
    last_verified_at TEXT,
    last_error TEXT,
    connected_at TEXT,
    disconnected_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(user_id, provider),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_oauth_connections_user_provider
    ON oauth_connections(user_id, provider);

CREATE TABLE IF NOT EXISTS oauth_pending_states (
    state_hash TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    provider TEXT NOT NULL,
    redirect_uri TEXT NOT NULL,
    code_verifier_ciphertext TEXT NOT NULL,
    nonce TEXT NOT NULL,
    client_id TEXT NOT NULL,
    ext_agent_host_id TEXT,
    mode TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    used_at TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_oauth_pending_states_user
    ON oauth_pending_states(user_id, expires_at);

CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT 'New chat',
    provider TEXT,
    model TEXT,
    system_prompt TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_conversations_user_updated
    ON conversations(user_id, updated_at DESC);

CREATE TABLE IF NOT EXISTS chat_messages (
    id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('system', 'user', 'assistant')),
    content TEXT NOT NULL,
    provider TEXT,
    model TEXT,
    status TEXT NOT NULL DEFAULT 'completed' CHECK(
        status IN ('pending', 'streaming', 'completed', 'failed')
    ),
    error_message TEXT,
    latency_ms INTEGER,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_chat_messages_conv_created
    ON chat_messages(conversation_id, created_at ASC);
CREATE INDEX IF NOT EXISTS idx_chat_messages_user
    ON chat_messages(user_id, created_at DESC);
