# Project: Universal AI Platform — ChatGPT Brain Integration (ZCAE)

## Architecture
- **Repository**: `/home/antigravity/zero-cost-ai-executive` (brand: **ZCAE** — Zero-Cost AI Executive)
- **Backend (`backend/`)**: Python 3.12, FastAPI, asyncio background workers, `aiosqlite` WAL SQLite with `Protocol`-based repositories, Fernet-encrypted credential vault (`0600`), optional password auth (`scrypt` + HMAC-SHA256 cookie/Bearer), SSRF guards, Pluggable AI Hub (`Ollama`, `Gemini`, `Groq`, `OpenRouter`, custom OpenAI-compatible, manual handoff).
- **Frontend (`frontend/`)**: React 19, Vite 6, Tailwind CSS, TypeScript, Recharts, `HashRouter`, Capacitor 9 Android wrapper (`com.zcae.app`). Dual-mode `apiClient.ts`:
  - **Mode A (`connected`)**: FastAPI backend URL with credentials/Bearer auth.
  - **Mode B (`standalone`)**: on-device `standaloneEngine.ts` with `localStorage` persistence and `pdfjs-dist`.
- **Optional Sidecar (`sidecar-whatsapp/`)**: Node.js 22 + Express 4 + `@whiskeysockets/baileys` (disabled by default).

## Official OpenAI Sign in with ChatGPT (SIWC) Integration Notes
Source: `/home/antigravity/.agents/teamwork/spec_miner_openai_oauth/handoff.md`
- **Track**: Open-source / local-runtime SIWC (`developers.openai.com/siwc/token-sharing-open-source`) — no waitlist for self-hosted/local runtimes. Commercial multi-tenant hosted SaaS requires waitlist approval (`openai.com/form/sign-in-with-chatgpt-interest/`).
- **Discovery**: Resolve endpoints dynamically from `https://auth.openai.com/.well-known/openid-configuration` (Issuer: `https://auth.openai.com`).
- **OAuth Flow**: Authorization Code + PKCE (`S256`) + cryptographic `state` validation + strict loopback redirect URI (`http://127.0.0.1:<port>/auth/callback` — NOT `localhost`) or configured official callback URI. Dynamic client registration uses `client_id=dynamic_agent_client` and persistent `ext_agent_host_id`.
- **Scopes & Resource**:
  - Identity: `openid profile email`
  - Plan usage: `offline_access resource.invoke chatgpt.tokens.use.direct`
  - Resource: `https://api.openai.com/v1`
  - Must verify granted scopes after token exchange (users may uncheck plan usage on consent screen).
- **Inference & Models**: `GET https://api.openai.com/v1/models` and `POST https://api.openai.com/v1/responses` (`stream: true`, `store: false`, `Authorization: Bearer <ACCESS_TOKEN>`). NEVER call internal `chatgpt.com/backend-api/codex/responses`. NEVER ask users for OpenAI API keys. NEVER silently fall back to paid API billing.
- **Tokens**: Access token ~1h, refresh token ~30d (rotating on every refresh — MUST serialize refreshes per connection with an async lock). Respect `earliest_refresh_at`. Revoke on disconnect using discovery `revocation_endpoint`.
- **Eligibility**: Go, Plus, Pro, Business (not Free). Local token storage under user control; no pooling/reselling/sharing or cross-user access.
- **Strict Honesty**: Never fake a `connected` state without real token exchange and verification.

## Feature Inventory
| # | Feature | Description | Milestone | Source |
|---|---------|-------------|-----------|--------|
| 1 | Complete Initial Audit Report | `INITIAL_AUDIT_REPORT.md` covering backend, frontend, infra, sidecar, OpenAI OAuth spec | M1 (Phase 1) | ORIGINAL_REQUEST Phase 1 |
| 2 | Critical Existing Bug Fixes | Fix confirmed backend/frontend bugs and security concerns without losing features | M1 (Phase 1) | ORIGINAL_REQUEST Phase 1 |
| 3 | User Accounts & Per-User Isolation | Support per-user identity scoping (`users`, `user_id` on conversations/oauth connections/sessions) while preserving existing single-user admin mode seamlessly | M2 (Phase 2) | ORIGINAL_REQUEST Objective + Phase 3 |
| 4 | Official ChatGPT OAuth Backend | OIDC discovery, dynamic/configured client_id, PKCE S256, `state` & redirect URI validation, loopback callback, Fernet-encrypted token vault, async-locked token refresh rotation, revocation on disconnect, scope & eligibility verification | M2 (Phase 2) | ORIGINAL_REQUEST Phase 2 |
| 5 | 7 Connection States | `not_connected`, `connecting`, `authorization_required`, `connected`, `expired`, `connection_failed`, `disconnected` | M2 (Phase 2) | ORIGINAL_REQUEST Phase 2 |
| 6 | ChatGPT AI Brain Provider & Routing | Add `chatgpt_oauth` provider to AI Hub, route messages to `https://api.openai.com/v1/responses` (`store: false`, SSE streaming), models list, loading/retry/error handling | M3 (Phase 3) | ORIGINAL_REQUEST Phase 3 |
| 7 | In-App Chat & Conversation History | Persistent `conversations` + `chat_messages` tables, `/api/ai/chat` (and SSE streaming), per-user isolation, history preservation, retry failed turns | M3 (Phase 3) | ORIGINAL_REQUEST Phase 3 |
| 8 | Mandatory UI/UX Overhaul | Homepage AI provider search bar, polished provider selection & ChatGPT connection card (all 7 states), dedicated in-app AI Chat view, mobile/tablet responsiveness, empty/loading/error states, accessibility, no dead buttons, preserve ZCAE branding | M4 (Phase 4) | ORIGINAL_REQUEST Phase 4 |
| 9 | First Independent Re-Audit | Fresh verification cycle + `FIRST_REAUDIT_REPORT.md` + fixes | M5 (Phase 5) | ORIGINAL_REQUEST Phase 5 |
| 10 | Second Independent Re-Audit | Second independent cycle from scratch + missing tests + build/typecheck + `SECOND_REAUDIT_REPORT.md` + fixes | M6 (Phase 6) | ORIGINAL_REQUEST Phase 6 |
| 11 | Final Delivery Report | `FINAL_IMPLEMENTATION_REPORT.md` covering all 15 required sections | M7 (Phase 7) | ORIGINAL_REQUEST Phase 7 |

## Milestones
| # | Name | Scope | Dependencies | Status |
|---|------|-------|-------------|--------|
| M1 | Phase 1: Audit Report & Critical Fixes | `INITIAL_AUDIT_REPORT.md` + critical backend/frontend/security bug fixes | none | DONE |
| M2 | Phase 2: Official ChatGPT OAuth Integration | Backend OAuth service, DB tables, user isolation, 7 states, callback, refresh, revoke, env vars | M1 | DONE |
| M3 | Phase 3: ChatGPT AI Brain & In-App Chat | `chatgpt_oauth` AI Hub provider, Responses API + SSE streaming, `/api/ai/chat`, conversation history, isolation | M2 | DONE |
| M4 | Phase 4: Mandatory UI/UX Improvements | Homepage AI search, 7-state ChatGPT connect UI, Chat view, mobile nav & responsiveness, a11y, zero dead buttons | M3 | DONE |
| M5 | Phase 5: First Independent Re-Audit | Independent audit + `FIRST_REAUDIT_REPORT.md` + fix discovered issues | M4 | DONE |
| M6 | Phase 6: Second Independent Re-Audit | Independent audit from scratch + add missing tests + build/typecheck + `SECOND_REAUDIT_REPORT.md` + fix confirmed issues | M5 | DONE |
| M7 | Phase 7: Final Delivery | `FINAL_IMPLEMENTATION_REPORT.md` (15 sections) | M6 | DONE |

## Interface Contracts
### Backend Auth & User Isolation
- Existing single-user password auth (`scrypt` + HMAC-SHA256 cookie/Bearer) continues working seamlessly with default local owner account (`admin`).
- Multi-user accounts supported via `users` table (`id`, `username`/`email`, `password_hash`, `role`, `created_at`). Auth endpoints: existing `/api/auth/status`, `/api/auth/login`, `/api/auth/logout`, `/api/auth/password`, plus `/api/auth/register` (respecting single-user/multi-user configuration).
- Every `oauth_connections` row and `conversations` row is strictly scoped by `user_id`. Queries/mutations always enforce `WHERE user_id = :current_user_id`.

### ChatGPT OAuth Connection States (Backend ↔ Frontend)
Exact canonical enum values:
- `not_connected`
- `connecting`
- `authorization_required`
- `connected`
- `expired`
- `connection_failed`
- `disconnected`

API endpoints under `/api/oauth/chatgpt/`:
- `GET /api/oauth/chatgpt/status` → `{ state, provider: "chatgpt", configured, mode, account_email, plan_type, granted_scopes, has_plan_usage_scope, expires_at, earliest_refresh_at, last_error, requires_approval, approval_url, callback_url }` (never returns tokens/secrets).
- `POST /api/oauth/chatgpt/start` → initiates PKCE S256 + `state`, returns `{ state, status: "authorization_required", authorization_url, callback_url, oauth_state, mode }` (honestly reports error/configuration requirements if runtime cannot complete real OAuth).
- `GET /api/oauth/chatgpt/callback` → validates `state`, redirect URI, exchanges `code` + `code_verifier`, verifies granted scopes and token claims, encrypts and stores tokens in vault/DB, transitions state to `connected` (or `connection_failed` on error / missing required scope).
- `POST /api/oauth/chatgpt/refresh` → async-locked token refresh rotation, transitions to `connected` or `expired`/`connection_failed`.
- `POST /api/oauth/chatgpt/disconnect` → revokes refresh token at discovery `revocation_endpoint` (best-effort network call), wipes encrypted tokens from storage, transitions to `disconnected`.
- `POST /api/oauth/chatgpt/verify` → verifies current access token against official models endpoint (`GET /v1/models`) and updates connection state accurately.

### In-App AI Chat API (Backend ↔ Frontend)
- `GET /api/ai/providers` → catalog of AI providers (including `chatgpt_oauth` with live connection state & eligibility info, plus existing `ollama`, `gemini`, `groq`, `openrouter`, `openai_compat`, `manual_handoff`).
- `GET /api/ai/conversations` / `POST /api/ai/conversations` / `GET /api/ai/conversations/{id}` / `DELETE /api/ai/conversations/{id}` — scoped to `user_id`.
- `POST /api/ai/chat` → accepts `{ conversation_id?, provider?, model?, message, retry_message_id? }`; routes strictly through selected provider (no silent paid API fallback); persists user & assistant messages; returns structured result.
- `POST /api/ai/chat/stream` → SSE streaming endpoint (`text/event-stream`) emitting `meta`, `delta`, `done`, `error` events.

## Code Layout
- `backend/app/api/routes/` — FastAPI route modules (`auth.py`, `ai.py`, `oauth_chatgpt.py`, `chat.py`, existing routes)
- `backend/app/ai/` — AI provider adapters (`chatgpt_oauth.py`, `hub.py`, `gemini.py`, `groq.py`, `openrouter.py`, `openai_compat.py`, `ollama.py`, `manual_handoff.py`)
- `backend/app/db/` — SQLite schema, migrations, repositories
- `backend/app/security/` — Fernet vault, auth hashing/sessions, SSRF guard, OAuth PKCE helpers
- `backend/app/services/` — OAuth manager, chat service, existing services
- `backend/tests/` — pytest test suite
- `frontend/src/api/` — `apiClient.ts`, `adapters.ts`, typed clients
- `frontend/src/components/` — UI components (`AiBrainSwitch`, `ChatGptConnectCard`, navigation, modals)
- `frontend/src/pages/` — `HomePage`, `ChatPage`, `SettingsPage`, existing pages
- `frontend/src/lib/` — `standaloneEngine.ts`, helpers
- Reports at repo root: `INITIAL_AUDIT_REPORT.md`, `FIRST_REAUDIT_REPORT.md`, `SECOND_REAUDIT_REPORT.md`, `FINAL_IMPLEMENTATION_REPORT.md`
