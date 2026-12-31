# Final Implementation Report — ZCAE Universal AI Platform & ChatGPT Brain Integration

**Project**: Zero-Cost AI Executive (**ZCAE**)  
**Repository**: `/home/antigravity/zero-cost-ai-executive` (`https://github.com/Debu130/ZCAE`, branch `main`)  
**Date**: 2026-12-31  
**Status**: Complete (Phases 1–7) — All achievable code, security, UI/UX, and verification goals completed; live external OpenAI authentication awaits real user ChatGPT credentials.

---

## 1. Initial Application Condition

Prior to Phase 1 modifications, ZCAE was a dual-mode application with a clean FastAPI + `aiosqlite` (WAL) backend, a React 19 + Vite 6 + Tailwind CSS + Capacitor 9 frontend (Android APK), an optional Baileys WhatsApp sidecar (disabled by default), and consistent ZCAE branding. Baseline checks passed:
- **Backend**: `94/94` pytest tests passing, `ruff check app tests` clean.
- **Frontend**: `npm run typecheck` and `npm run build` exit 0 (`1.43 MB` single JS chunk).
- **Sidecar**: `6/6` smoke/unit checks and `node --check` exit 0.
- **Secrets hygiene**: Zero committed secrets or `.env` files.

Key gaps identified at baseline:
- Several broken CRM/Mode B paths (`strategy_ready` vs `strategized` enum mismatch, missing top-level `lead` field reads, unadapted `BaileysTab` status, stale `SecurityTab` badge, misleading offline `"Connected"` badge, broken Mode B Manual Handoff and AI Hub save).
- Security gaps (Gmail OAuth empty-state CSRF bypass, missing SSRF guard on `custom_openai_base_url`, Gemini key in URL query, unescaped `</untrusted_lead_data>`, unthrottled password change, no server-side token revocation).
- Missing core platform capabilities: multi-user accounts and per-user isolation, official OpenAI **Sign in with ChatGPT (SIWC)** OAuth 2.0 + PKCE integration (7 connection states), general in-app AI chat with SSE streaming and history, homepage AI provider search bar, and responsive UI/UX polish.

---

## 2. Features Inspected

Full-stack inspection across Phases 1, 5, and 6 covered:
- **Backend**: `app/main.py`, `config.py`, `dependencies.py`, all API route modules (`auth`, `ai`, `chat`, `oauth_chatgpt`, `leads`, `deals`, `messages`, `approvals`, `services`, `channels`, `settings`, `analytics`, `events`, `jobs`, `health`), SQLite migrations (`001_init.sql`, `002_users_oauth_chat.sql`), repositories (`users`, `oauth`, `conversations`, `audit`, `settings`, etc.), security modules (`auth.py`, `crypto.py`, `ssrf.py`, `oauth_pkce.py`), AI Hub providers, and background workers.
- **Frontend**: `App.tsx`, `api/client.ts`, `lib/apiClient.ts`, `lib/adapters.ts`, `lib/standaloneEngine.ts`, `hooks/useAuth.tsx`, `DashboardPage`, `ChatPage`, `LeadsPage`, `LeadDetailPage`, `ConversationsPage`, `ApprovalsPage`, `ServicesPage`, `SettingsPage`, `LoginPage`, `AiProviderSearch`, `ChatGptConnectCard`, `AiHubTab`, `SecurityTab`, `BaileysTab`, `AppShell`, `Sidebar`, `BottomNav`, `Drawer`, `Dialog`, `Toast`, and ZCAE branding assets.
- **Infrastructure & Sidecar**: `.env.example`, `sidecar-whatsapp/` (rate limiter, send queue, auth middleware, smoke tests), Android/Capacitor config (`AndroidManifest.xml`, `capacitor.config.ts`, icons/splash assets).
- **Official OpenAI SIWC Docs**: Verified tracks, discovery URL, PKCE S256, loopback redirect rules, scopes, token lifetimes/rotation, revocation, Responses API, plan eligibility, and terms of service.

---

## 3. Bugs Discovered

- **Phase 1 (Initial Audit)**:
  - **Backend**: `"strategy_ready"` vs `"strategized"` status mismatch; non-existent top-level `lead` field reads (`matched_service_id`, `strategy_tag`, `linkedin_url`, `instagram_handle`); Gmail OAuth empty-state CSRF bypass; missing server-side token revocation; unthrottled `PUT /api/auth/password`; missing SSRF validation on `custom_openai_base_url`; Gemini API key in URL query string; unescaped `</untrusted_lead_data>` delimiter.
  - **Frontend**: Mode B Manual Handoff `/build` missing and `/import` ignoring `raw_response`; unmapped lead stages (`meeting_scheduled`, `researched`); `AiHubTab` ignoring `enabled` toggle and Mode B `PUT /ai/providers` no-op; `BaileysTab` unadapted status; `SecurityTab` stale password badge; `LeadDetailDrawer` dropping `estimated_value`/`currency`; Mode B blank `"Draft with AI"` body; `AppShell` showing `"Connected"` while offline; `useAuth` failing open on non-offline HTTP errors.
- **Phase 5 (First Independent Re-Audit)**:
  - **Backend (B1–B10)**: `process_oauth_callback()` missing `expected_user_id` check (Critical); `AUTH_TOKEN_VERSION_SETTING` writable and missing `require_admin` on global mutations (Major); OIDC `nonce` never verified against `id_token` (Major); `consume_pending_state()` missing `rowcount == 1` check (Major); ineligible `free` plan still marked `connected` (Major); `stream_message()` missing `ai_runs` telemetry and duplicate failed retry rows (Major); unused `verify_state()`, unbounded `_refresh_locks`, unused vault tokens on partial consent, and missing regression tests (Minor).
  - **Frontend (F1–F4)**: Infinite refetch/unmount loop between `AiHubTab` and `ChatGptConnectCard` (Critical); `SecurityTab` omitting `current_password` on `PUT /auth/password` (Major); 5 nested `<Link><Button>` pairs (Major); collapsed `connecting`/`disconnected` badges, stale `conversations` closure in `ChatPage`, unused `pendingApprovals` badge flag (Minor).
- **Phase 6 (Second Independent Re-Audit)**:
  - **Backend**: Unauthenticated session-invalidation DoS on `POST /api/auth/logout-all` and `POST /api/auth/logout?all_sessions=true` (**Major**); OIDC `nonce` check skipped when `nonce` claim omitted from `id_token` (Minor); `stream_message()` creating duplicate row on retry (Minor); `POST /api/auth/register` resetting rate-limit bucket on success (Minor); free-plan rejection leaving `has_plan_usage_scope=True` (Minor); `audit_logs.actor` CHECK constraint coercing user IDs to `'system'` (Minor, deferred).
  - **Frontend**: `setSending(false)` in `ChatPage.tsx` `finally` block not guarded by `if (abortRef.current === controller)` (Minor).
  - **Test Reliability**: Pre-existing base64 trailing-padding-bit flake in `test_crypto_auth.py::test_hmac_session_token_roundtrip_and_tamper`.

---

## 4. Bugs Fixed

All confirmed critical and major bugs across Phases 1, 5, and 6 were fixed with minimal, targeted edits:
- **Phase 1**: Aligned CRM transitions to `"strategized"` and linked `deal`/`socials` reads; fixed Gmail OAuth CSRF with `secrets.compare_digest`; added `custom_openai_base_url` SSRF guard; moved Gemini key to `x-goog-api-key` header; escaped `</untrusted_lead_data>` case-insensitively; rate-limited `PUT /api/auth/password`; added persisted `auth_token_version` invalidation; fixed all 9 frontend/Mode B defects (`SecurityTab`, `AppShell`, `adapters`, `BaileysTab`, `PromptHandoffModal`, `useAuth`, `AiHubTab`, `LeadDetailDrawer`, `ConversationsPage`).
- **Phase 5**: Bound OAuth callbacks to `expected_user_id`; blocked `AUTH_TOKEN_VERSION_SETTING` tampering (`403`) and enforced `require_admin` on global settings/AI mutations; verified OIDC `nonce` with `hmac.compare_digest`; checked `rowcount == 1` + `verify_state()` in `consume_pending_state()`; rejected ineligible `free` plans (`connection_failed`) and wiped unusable tokens on partial consent; added `ai_runs` telemetry to `stream_message()` and retry row reuse in `send_message()`; bounded `_refresh_locks`; fixed `AiHubTab`/`ChatGptConnectCard` infinite loop via silent refresh + ref; added `Current Password` input to `SecurityTab`; replaced all 5 nested `<Link><Button>` pairs; separated `connecting`/`disconnected` badges in `AiProviderSearch` and fixed stale closure in `ChatPage`.
- **Phase 6**: Required valid auth (or passwordless local mode) before incrementing `token_version` on `logout-all` (`401`) and `logout?all_sessions=true` (no-op); rejected ID tokens omitting expected `nonce`; reused existing `failed` assistant row on `stream_message()` retry; removed rate-limit reset on successful registration; persisted `has_plan_usage_scope=False` on free-plan rejection; guarded `setSending(false)` in `ChatPage.tsx` with `if (abortRef.current === controller)`; fixed `test_crypto_auth.py` base64 trailing-bit flake.

---

## 5. ChatGPT Integration Architecture

ZCAE integrates **ChatGPT as the `chatgpt_oauth` AI brain** using OpenAI's official **Sign in with ChatGPT (SIWC)** specification:
- **Official Track**: `open_source_local` (`developers.openai.com/siwc/token-sharing-open-source`) by default (self-hosted/local runtime, no waitlist), with optional `registered_client` mode for approved commercial deployments.
- **OIDC Discovery**: Dynamically resolves `authorization_endpoint`, `token_endpoint`, and `revocation_endpoint` from `https://auth.openai.com/.well-known/openid-configuration`.
- **Inference & Models**: Exclusively calls `GET https://api.openai.com/v1/models` and `POST https://api.openai.com/v1/responses` (`stream: true`, `store: false`, `Authorization: Bearer <ACCESS_TOKEN>`).
- **In-App Chat**: Dedicated `ChatPage` backed by `/api/ai/providers`, `/api/ai/conversations`, `/api/ai/chat`, and `/api/ai/chat/stream` (SSE events: `meta`, `delta`, `done`, `error`), preserving full multi-turn history in SQLite (`conversations`, `chat_messages`).
- **Strict Honesty & Zero Paid Fallback**: `DEFAULT_FALLBACK_ORDER` excludes `chatgpt_oauth`. ZCAE **never** asks users for OpenAI API keys, **never** calls undocumented `chatgpt.com/backend-api/*` endpoints, **never** silently falls back to paid API billing, and **never** fakes a `connected` state. Mode B (`standalone` browser-only/APK) honestly reports `not_connected` and directs users to Mode A for encrypted server-side token storage.

---

## 6. Authentication Implementation

- **App Authentication**: Supports both **single-user local owner mode** (`default-admin`, optional passwordless localhost or `scrypt` + HMAC-SHA256 cookie/Bearer auth) and **multi-user accounts** (`users` table, `POST /api/auth/register` gated by `ZCAE_ALLOW_REGISTRATION`, `POST /api/auth/login`, `POST /api/auth/logout`, `POST /api/auth/logout-all`, `PUT /api/auth/password`).
- **ChatGPT OAuth 2.0 + PKCE (`S256`)**:
  - `GET /api/oauth/chatgpt/status`
  - `POST /api/oauth/chatgpt/start` — generates PKCE `code_verifier`/`code_challenge` (`S256`), SHA-256-hashed cryptographic `state`, OIDC `nonce`, dynamic `client_id=dynamic_agent_client` + persistent `ext_agent_host_id`, strict loopback `http://127.0.0.1:<port>/auth/callback` (rejects `localhost`).
  - `GET /api/oauth/chatgpt/callback` (and `/auth/callback`) — atomically consumes single-use `state` (`rowcount == 1`), verifies `expected_user_id` and OIDC `nonce` (missing or mismatched rejected), exchanges `code` + `code_verifier`, verifies `chatgpt.tokens.use.direct` scope and plan eligibility (`Go`/`Plus`/`Pro`/`Business`), encrypts tokens in Fernet vault.
  - `POST /api/oauth/chatgpt/refresh` — serialized per `user_id` with `asyncio.Lock` and double-check pattern; respects `earliest_refresh_at`.
  - `POST /api/oauth/chatgpt/verify` — verifies active token against `GET /v1/models`.
  - `POST /api/oauth/chatgpt/disconnect` — best-effort revocation at discovery `revocation_endpoint`, wipes all 3 vault keys, transitions to `disconnected`.
- **All 7 Canonical Connection States**: `not_connected`, `connecting`, `authorization_required`, `connected`, `expired`, `connection_failed`, `disconnected`.

---

## 7. Security Measures

- **Encryption at Rest**: Fernet symmetric encryption (`data/.master.key`, `0600`) for all secrets, PKCE verifiers (`code_verifier_ciphertext`), and ChatGPT OAuth tokens (`oauth:chatgpt:{user_id}:access_token|refresh_token|id_token`). Zero plaintext token columns in SQLite and zero OpenAI OAuth tokens in API responses, logs, or `localStorage`.
- **Per-User Data Isolation & RBAC**: Every `oauth_connections`, `conversations`, and `chat_messages` query enforces `WHERE user_id = :current_user_id` (`404` on cross-user access). Global settings/AI mutations enforce `require_admin`; `_DISALLOWED_SETTING_KEYS` blocks reading/writing `dashboard_password_hash` and `auth_token_version`.
- **CSRF, Replay & Session Hardening**: Atomic single-use `state` consumption, `expected_user_id` callback binding, strict OIDC `nonce` enforcement (rejects missing and mismatched), HMAC-SHA256 tokens with server-side `token_version` revocation, authenticated `logout-all` protection against unauthenticated admin DoS, and per-IP rate limiting on login, password change, and registration.
- **SSRF & Prompt Injection**: IP/scheme/redirect SSRF guards (including `custom_openai_base_url`), Gemini API key moved to `x-goog-api-key` header, and case-insensitive escaping of `</untrusted_lead_data>`.
- **Frontend XSS Safety**: `MessageContent` renders Markdown blocks as pure React text nodes with zero `dangerouslySetInnerHTML`, `innerHTML`, `eval(`, or `new Function`.

---

## 8. UI/UX Improvements

- **Homepage AI Provider Search (`AiProviderSearch.tsx`)**: Instant search/filter across all AI providers with distinct status badges for all 7 ChatGPT OAuth states plus `Scope needed` and `Offline`.
- **ChatGPT Connection Experience (`ChatGptConnectCard.tsx`)**: Dedicated card with all 7 states, Connect/Verify/Refresh/Disconnect actions, explicit plan/approval disclosures, zero API-key prompts, and honest Mode B standalone guidance.
- **Dedicated In-App AI Chat (`ChatPage.tsx`)**: Multi-turn conversation sidebar, provider/model selector, SSE streaming with Stop control (race-safe abort handling), Retry on failed turns, loading/empty/error states, and safe code/list rendering.
- **Multi-User Auth UI (`LoginPage.tsx`)**: Tabbed Sign In / Create Account view gated by `allow_registration`, inline validation, and `role="alert"` error banners.
- **Navigation, Mobile & Accessibility**: Mobile hamburger drawer exposes all 7 routes alongside 5-item `BottomNav`; `user-scalable=no` removed; nested `<Link><Button>` pairs eliminated; `aria-label`, `role="dialog"`, `aria-modal="true"`, `role="alert"`, and `Escape` handlers added; Toast positioned cleanly above `BottomNav`; zero dead buttons or misleading offline badges.

---

## 9. First Re-Audit Results

See `FIRST_REAUDIT_REPORT.md` for full details.
- `auditor_p5`: **`CLEAN`** (zero integrity violations).
- `reviewer_p5_backend`: Initially `REQUEST_CHANGES` (`114 passed` pytest, `ruff` clean); 10 findings (**B1–B10**: 1 Critical, 5 Major, 4 Minor) identified and resolved.
- `reviewer_p5_frontend`: Initially `REQUEST_CHANGES` (`tsc --noEmit` & `vite build` exit 0); 4 findings (**F1–F4**: 1 Critical, 2 Major, 1 Minor) identified and resolved.

---

## 10. Second Re-Audit Results

See `SECOND_REAUDIT_REPORT.md` for full details.
- `auditor_p6`: **`CLEAN`** (all 6 forensic checks passed; `27 passed` target-scoped tests).
- `reviewer_p6_frontend`: **`APPROVE`** (zero critical/major defects; 4 minor non-blocking recommendations; Minor #3 `setSending` abort race fixed).
- `reviewer_p6_backend`: Initially `REQUEST_CHANGES` (`121 passed` pytest, `ruff` clean); 1 Major (**B-P6-1**) and 5 Minor (**B-P6-2** to **B-P6-6**) findings. Findings **1, 2, 3, 4, and 6** were fixed and covered by `backend/tests/test_phase6_fixes.py`. Finding 5 (`audit_logs.actor` CHECK constraint) is documented as non-blocking.

---

## 11. Automated Test Results

All numbers below are from fresh final runs executed **after** the last Phase 6 edit:

| Component | Command | Exit Code | Verified Result |
|-----------|---------|-----------|-----------------|
| **Backend Lint** | `cd backend && ./.venv/bin/ruff check app tests` | `0` | `All checks passed!` |
| **Backend Tests** | `cd backend && ./.venv/bin/pytest -v` | `0` | **`126 passed, 1 warning in 9.50s`** (`StarletteDeprecationWarning` from `httpx`/`starlette.testclient`) |
| **Frontend Typecheck** | `cd frontend && npm run typecheck` | `0` | `tsc --noEmit` — 0 errors |
| **Frontend Build** | `cd frontend && npm run build` | `0` | `vite v6.4.6` — **2,092 modules transformed**, built in **9.60s** (`dist/assets/index-BcX5STjJ.js` `1,493.74 kB │ gzip: 431.22 kB`) |
| **WhatsApp Sidecar Tests** | `cd sidecar-whatsapp && npm test` | `0` | **`ALL SIDECAR CHECKS PASSED`** (6/6 suites) |
| **WhatsApp Sidecar Check** | `cd sidecar-whatsapp && npm run check` | `0` | `node --check` clean on all 7 source files |

Test count progression across project lifecycle: `94` (baseline) → `114` (Phase 5 audit) → `121` (Phase 5 fixes) → **`126`** (Phase 6 final fixes including 5 new tests in `backend/tests/test_phase6_fixes.py`).

---

## 12. Remaining Limitations

1. **Live External OpenAI Verification**: End-to-end interactive login against `https://auth.openai.com` and live inference against `https://api.openai.com/v1/responses` could not be executed in this sandbox because it requires a real user's ChatGPT Go/Plus/Pro/Business account and browser consent session.
2. **Commercial Hosted Deployment**: Multi-tenant SaaS hosting requires OpenAI partner approval (see Section 15).
3. **Minor Non-Blocking Engineering Items**:
   - `audit_logs.actor` SQLite CHECK constraint coerces UUID/admin actors to `'system'` (`001_init.sql:211`).
   - No frontend unit/component test framework installed (`vitest` / `@testing-library/react` / `playwright`).
   - Single frontend JS bundle chunk (`1,493.74 kB` minified / `431.22 kB` gzip) exceeds Vite's `500 kB` warning threshold; route-level `React.lazy` splitting is recommended.
   - Modal/drawer overlays support `Escape` and `aria-modal="true"` but do not yet trap/restore Tab focus.
   - `_decode_jwt_payload()` trusts ID token claims received directly over TLS from OpenAI's token endpoint; JWKS RS256 signature verification is optional defense-in-depth.
4. **Mode B (`standalone`) Limitation**: Official OpenAI SIWC requires Mode A (FastAPI backend) for encrypted server-side token storage; browser-only standalone mode cannot perform SIWC securely.
5. **Android/Infra Notes (pre-existing)**: `releases/ZCAE.apk` tracked in git despite `.gitignore`; `allowBackup="true"` and `usesCleartextTraffic="true"` in `AndroidManifest.xml` (intended for local LAN dev; disable for production OAuth); optional `ollama` / `tesseract` binaries not installed in sandbox.

---

## 13. Exact Instructions to Run the Application

### Prerequisites
- Python 3.12+ (virtual environment in `backend/.venv`)
- Node.js 22+ and npm

### 1. Backend (Mode A — Required for Official ChatGPT SIWC)
```bash
cd /home/antigravity/zero-cost-ai-executive/backend
cp ../.env.example .env   # Optional; defaults run locally with zero paid APIs
./.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
- API & docs: `http://127.0.0.1:8000/api/health`
- First run auto-creates `data/executive.db` (SQLite WAL with `001_init.sql` & `002_users_oauth_chat.sql`) and `data/.master.key` (`0600`).

### 2. Frontend (Web UI)
```bash
cd /home/antigravity/zero-cost-ai-executive/frontend
npm install
npm run dev
```
- Open `http://127.0.0.1:5173` (Vite proxies `/api` to `http://127.0.0.1:8000`).
- Production build: `npm run typecheck && npm run build` (outputs to `frontend/dist`).

### 3. Optional WhatsApp Sidecar (Disabled by Default)
Only enable if you explicitly accept unofficial Baileys WhatsApp Web ToS risk:
```bash
cd /home/antigravity/zero-cost-ai-executive/sidecar-whatsapp
npm install
# Set WA_SIDECAR_ENABLED=true and a strong 32-byte hex WA_SIDECAR_TOKEN in both backend/.env and sidecar-whatsapp/.env
npm start
```

### 4. Verify All Automated Checks
```bash
cd /home/antigravity/zero-cost-ai-executive/backend && ./.venv/bin/ruff check app tests && ./.venv/bin/pytest -v
cd /home/antigravity/zero-cost-ai-executive/frontend && npm run typecheck && npm run build
cd /home/antigravity/zero-cost-ai-executive/sidecar-whatsapp && npm test && npm run check
```

---

## 14. Exact Instructions for Configuring Official OpenAI Authorization

### Track A — Self-Hosted / Local Runtime (`open_source_local`, Default — No Waitlist)
1. Ensure the backend is running on **`127.0.0.1`** (NOT `localhost` — OpenAI's open-source SIWC spec explicitly forbids substituting `localhost` for loopback callbacks).
2. In `backend/.env` (defaults already match):
   ```dotenv
   ZCAE_ALLOW_REGISTRATION=true
   OPENAI_SIWC_MODE=open_source_local
   OPENAI_SIWC_ISSUER=https://auth.openai.com
   OPENAI_SIWC_CLIENT_ID=
   OPENAI_SIWC_REDIRECT_URI=http://127.0.0.1:8000/auth/callback
   OPENAI_SIWC_API_BASE_URL=https://api.openai.com/v1
   OPENAI_SIWC_DEFAULT_MODEL=gpt-5
   ```
3. Open ZCAE → **Settings → AI Hub** (or search **ChatGPT** on the Homepage) → click **Connect ChatGPT**.
4. Complete the official OpenAI consent screen in your browser, keeping **Use your ChatGPT plan** (`chatgpt.tokens.use.direct`) **checked**.
5. OpenAI redirects back to `http://127.0.0.1:8000/auth/callback`. ZCAE validates `state`, `expected_user_id`, and `nonce`, exchanges the authorization code with PKCE `S256`, verifies plan eligibility and scopes, encrypts tokens in `data/.master.key`/SQLite, and transitions status to **`Connected`**.
6. Select **ChatGPT** in **Chat** to converse directly inside ZCAE. Use **Disconnect** at any time to revoke the refresh token and wipe local vault entries.

### Track B — Commercial / Hosted SaaS (`registered_client` — Requires Approval)
1. Apply via `https://openai.com/form/sign-in-with-chatgpt-interest/`.
2. Once approved, configure the assigned client ID and exact registered HTTPS callback URL in `backend/.env`:
   ```dotenv
   OPENAI_SIWC_MODE=registered_client
   OPENAI_SIWC_CLIENT_ID=<your-approved-client-id>
   OPENAI_SIWC_REDIRECT_URI=https://<your-domain>/api/oauth/chatgpt/callback
   ```

---

## 15. Approval and Eligibility Requirements

| Requirement | Details |
|-------------|---------|
| **Open-Source / Self-Hosted Track** | Generally available with **no waitlist/approval** under `developers.openai.com/siwc/token-sharing-open-source` when tokens are stored locally under the user's control and requests originate from the user's own runtime. |
| **Commercial / Multi-Tenant SaaS Track** | **Waitlist / approval-gated** via `https://openai.com/form/sign-in-with-chatgpt-interest/`. Required before hosting ZCAE centrally for multiple external users. |
| **Eligible ChatGPT Plans** | **Go, Plus, Pro, and Business** plans only. **Free** accounts are ineligible for plan-backed inference (buying API credits does not grant eligibility). |
| **Business Workspace Admin Controls** | Business members require workspace Admin Console → Tenant settings → External access → `Use ChatGPT plan: Allowed` and an active usage cap percentage. |
| **Personal App Usage Limits** | Personal Go/Plus/Pro users manage weekly per-app caps in ChatGPT **Settings → Usage → App limits**. Credit spillover is off by default and requires explicit user opt-in. |
| **Policy Restrictions (SIWC Terms)** | Prohibits pooling, reselling, or sharing tokens across users; rotating accounts to bypass limits; collecting passwords/cookies; calling undocumented `chatgpt.com/backend-api/*` endpoints; or storing tokens in unauthorized remote/managed environments. |
