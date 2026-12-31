# Initial Application Audit Report — ZCAE (Universal AI Platform)

**Date**: 2026-12-31
**Repository**: `/home/antigravity/zero-cost-ai-executive` (`https://github.com/Debu130/ZCAE`, branch `main`, commit `0360b61`)
**Brand**: **ZCAE** (Zero-Cost AI Executive)
**Audit Phase**: Phase 1 — Complete Existing Application Audit

---

## Executive Summary

ZCAE is a well-structured, dual-mode application with a clean **FastAPI + aiosqlite (WAL)** backend, a **React 19 + Vite 6 + Tailwind CSS + Capacitor 9** frontend, an optional **Baileys WhatsApp sidecar** (Node 22), and complete Android branding/packaging. All baseline automated checks pass prior to Phase 1 fixes:
- Backend: **94/94 pytest tests passing**, `ruff check app tests` clean.
- Frontend: `npm run typecheck` exit 0, `npm run build` exit 0 (1.43 MB single JS chunk warning).
- Sidecar: `npm test` (6/6 suites) and `npm run check` exit 0.
- Launcher: `./start.sh --check` exit 0.
- Secrets hygiene: zero committed secrets or `.env` files.

However, the audit identified:
1. **Critical existing bugs** in both backend (CRM status transition mismatch `"strategy_ready"` vs `"strategized"`, non-existent top-level `lead` field reads) and frontend (Mode B `standaloneEngine.ts` API mismatches for Manual Handoff, AI Hub, and Draft with AI; unmapped lead stages; `SecurityTab` stale password badge; `AppShell` misleading `"Connected"` badge when offline; `BaileysTab` unadapted status; `useAuth` fail-open on non-offline errors; `LeadDetailDrawer` silent loss of `estimated_value`/`currency`).
2. **Security concerns** including Gmail OAuth empty-state CSRF bypass, missing SSRF guard on `custom_openai_base_url`, Gemini API key in URL query param, unescaped `</untrusted_lead_data>` in `manual_handoff.py`, missing rate limit on `PUT /api/auth/password`, missing server-side token revocation, plaintext `localStorage` tokens/keys, and Android `allowBackup="true"` / `usesCleartextTraffic="true"`.
3. **Missing core capabilities** required by the Master Development Prompt: multi-user accounts and per-user data isolation, official OpenAI **Sign in with ChatGPT (SIWC)** OAuth 2.0 + PKCE integration (with 7 connection states), general in-app AI chat + streaming + conversation history, homepage AI provider search bar, and mandatory UI/UX overhaul.
4. **Performance issues** including unpooled `httpx.AsyncClient` instances, blocking I/O in async handlers, single SQLite connection lock contention under concurrency, unnecessary secret decryption in `get_providers_status()`, 1.43 MB monolithic frontend JS bundle, and redundant polling.

---

## 1. Repository & Directory Structure

Top-level layout (`/home/antigravity/zero-cost-ai-executive`, 253 tracked files):
- `backend/` — Python 3.12 FastAPI server (`app/main.py`, `config.py`, `dependencies.py`, 13 route modules, `db/migrations/001_init.sql`, 9 `Protocol`-based SQLite repositories, 10 Pydantic schema modules, `security/` (`auth.py`, `crypto.py`, `ssrf.py`), `services/ai_hub/`, `services/channels/`, workers, 9 pytest modules).
- `frontend/` — React 19 + Vite 6 + Tailwind CSS 3 + TypeScript 5.7 + HashRouter + Capacitor 9 (`70` files under `src/`, `6` branding assets under `public/`, `android/` project).
- `sidecar-whatsapp/` — Optional Node.js 22 + Express 4 + `@whiskeysockets/baileys` sidecar (disabled by default).
- `releases/ZCAE.apk` (6.2 MB, tracked despite `*.apk` in `.gitignore:41`) & root `ZCAE.apk` (identical SHA-256 `bc55feb372a79c03b36a0f6243ad932b80733c9257b17c988fed19e437cab84c`).
- `.env.example`, `backend/.env.example`, `frontend/.env.example`, `sidecar-whatsapp/.env.example`, `start.sh`, `README.md`, `PROJECT.md`.

### Available Runtimes & Tools
| Tool | Version / Path | Status |
|---|---|---|
| Python (`backend/.venv`) | Python 3.12.16 (pytest 8.4.2, uvicorn 0.58.0, ruff 0.17.8) | Working |
| Node / npm | v22.23.5 / 12.2.2 | Working |
| OpenJDK / Gradle | OpenJDK 21.0.13 / `/usr/share/gradle/bin/gradle` | Working |
| Android SDK | `/opt/android-sdk` (`ANDROID_HOME` set) | Working |
| Git / GitHub CLI | git 2.56.1 / gh 2.103.3 | Working |
| `ollama` / `tesseract` | Not installed (optional local LLM & OCR) | Missing (optional) |

---

## 2. Classified Findings Summary

### 2.1 Backend Architecture, Database, Auth, AI & Security

| # | Classification | Area | File & Line(s) | Finding |
|---|---|---|---|---|
| B1 | `Working` | Tests & Lint | `backend/tests/*` | All 94/94 pytest tests pass (5.33s); `ruff check app tests` passes cleanly. |
| B2 | `Working` | Architecture / DB | `app/main.py:32-130`, `app/db/connection.py:21-35` | Clean FastAPI lifespan, DI via `app.state`, idempotent SQLite WAL migrations, 9 `Protocol`-based repositories. |
| B3 | `Working` | Crypto Vault | `app/security/crypto.py:29-103` | Atomic `0600` Fernet master key generation, encrypted-at-rest secrets, masked `****last4` hints. |
| B4 | `Working` | Password Hashing | `app/security/auth.py:20-58` | Stdlib `scrypt` (`N=2^14, r=8, p=1`) with 16-byte random salt and `hmac.compare_digest`. |
| B5 | `Working` | AI Hub Fallback | `app/services/ai_hub/hub.py:210-302` | Priority-ordered fallback across Ollama/Gemini/Groq/OpenRouter/Custom OpenAI with `ai_runs` DB logging. |
| B6 | `Working` | SSRF Core | `app/security/ssrf.py:24-180` | Comprehensive IP blocklist (incl. IPv6-mapped IPv4), scheme allowlist, manual redirect validation, 512 KB byte cap. |
| B7 | `Working` | Realtime SSE | `app/api/routes/events.py:14-25`, `app/services/alerts.py:21-83` | Bounded `asyncio.Queue` fan-out SSE broadcaster with 15s keep-alive heartbeats. |
| B8 | `Broken` | Lead Status Transition | `messages.py:274`, `approvals.py:122`, `autonomy.py:419` | Checked `"strategy_ready"` instead of DB enum `"strategized"` (`001_init.sql:66`). **Fixed in Phase 1.** |
| B9 | `Broken` | Non-existent Lead Columns | `messages.py:86-87,130,136,268-269`, `approvals.py:116-117`, `dispatcher.py:133-135`, `autonomy.py:370-371` | Read `matched_service_id`, `strategy_tag`, `linkedin_url`, `instagram_handle` from top-level `lead` dict instead of linked `deal` and `lead["socials"]`. **Fixed in Phase 1.** |
| B10 | `Partially working` | AI Retry / Cooldown | `app/services/ai_hub/hub.py:56,222-268` | Immediate 120s global cooldown on any single error; no transient retry/backoff for 429/503. Scheduled Phase 3. |
| B11 | `Partially working` | Gmail OAuth Callback | `channels.py:188-227`, `gmail_oauth.py:24-41` | Router-level `require_auth` breaks cookie-less browser callbacks; no PKCE. Scheduled Phase 2+. |
| B12 | `Missing` | Multi-User Accounts & Isolation | `001_init.sql`, `routes/auth.py` | No `users` table, registration, or `user_id` column scoping on any table. Single global `admin` identity only. Scheduled Phase 2. |
| B13 | `Missing` | ChatGPT SIWC OAuth | `services/ai_hub/hub.py`, `routes/ai.py` | No official OpenAI SIWC OAuth flow, PKCE, token refresh rotation, revocation, or 7-state machine. Scheduled Phase 2. |
| B14 | `Missing` | Universal Chat & Streaming | `routes/ai.py`, `ai_hub/base.py`, `001_init.sql` | No `/api/ai/chat`, SSE streaming endpoint, multi-turn `messages` list, or `conversations`/`chat_messages` tables. Scheduled Phase 3. |
| B15 | `Security concern` | Gmail OAuth CSRF Bypass | `app/api/routes/channels.py:196-197` | `if expected_state and state != expected_state:` skipped CSRF check when stored state was empty. **Fixed in Phase 1.** |
| B16 | `Security concern` | Missing Token Revocation | `routes/auth.py:134-137,176-187`, `dependencies.py` | Logout only deleted cookie; password change did not invalidate previously minted Bearer tokens. **Fixed in Phase 1** (persisted `auth_token_version` checked on every request and incremented on logout/password change/disable). |
| B17 | `Security concern` | Unthrottled Password Change | `app/api/routes/auth.py:140-160` | `PUT /api/auth/password` lacked `LoginRateLimiter`. **Fixed in Phase 1.** |
| B18 | `Security concern` | SSRF on `custom_openai_base_url` | `routes/ai.py:85-86`, `ai_hub/openai_compat.py:44,68` | Custom OpenAI base URL was saved and called without scheme/SSRF validation (risking metadata endpoints/private IPs). **Fixed in Phase 1** (blocks metadata & unsafe hosts while explicitly allowing loopback dev URLs like Ollama/vLLM). |
| B19 | `Security concern` | Gemini API Key in URL Query | `app/services/ai_hub/gemini.py:62` | Passed `params={"key": self.api_key}` in URL instead of `x-goog-api-key` header. **Fixed in Phase 1.** |
| B20 | `Security concern` | Prompt Injection Escape Gap | `app/services/ai_hub/manual_handoff.py:51,61-68` | Did not escape `</untrusted_lead_data>` (case-insensitive) in untrusted lead/inbound fields. **Fixed in Phase 1.** |
| B21 | `Security concern` | DNS Rebinding (TOCTOU) | `app/security/ssrf.py:149,159` | Validates DNS before `httpx` call without pinning resolved IP. Scheduled Phase 5 hardening. |
| B22 | `Security concern` | Minor Info Disclosure | `app/api/routes/health.py:40-41` | Unauthenticated `/api/health` exposes local `tesseract_path`. Scheduled Phase 5. |
| B23 | `Security concern` | Cookie CSRF Token | `dependencies.py:114-122`, `routes/auth.py:115-123` | Cookie auth relies solely on `SameSite=Lax` without explicit CSRF token/Origin check. Scheduled Phase 5. |
| B24 | `Performance issue` | Unpooled `httpx.AsyncClient` | `gemini.py`, `ollama.py`, `openai_compat.py`, `gmail_oauth.py` | Creates/closes a new client per request instead of reusing a pooled client. Scheduled Phase 3/5. |
| B25 | `Performance issue` | Blocking I/O in Async | `routes/leads.py:222,238`, `security/ssrf.py:49` | `upload_pdf` reads entire file into memory and writes synchronously; `default_dns_resolver` runs blocking `socket.getaddrinfo()`. Scheduled Phase 5. |
| B26 | `Performance issue` | Single SQLite Write Lock | `app/db/connection.py:18-19,59-69` | Single connection with global `_write_lock` can bottleneck concurrent multi-user writes. Monitor / document. |
| B27 | `Performance issue` | Unnecessary Secret Decryption | `app/services/ai_hub/hub.py:104-120,157-160` | `get_providers_status()` decrypts all 4 API keys even though it only returns metadata hints. Scheduled Phase 3. |

### 2.2 Frontend, Navigation, Interactive Elements & Responsive Layouts

| # | Classification | Area | File & Line(s) | Finding |
|---|---|---|---|---|
| F1 | `Working` | Routing & TypeScript | `App.tsx:42-72`, `tsconfig.json` | Strict TypeScript passes cleanly; `HashRouter` with 7 routes, `ToastProvider`, `AuthProvider`, `ErrorBoundary`. |
| F2 | `Working` | Mode A API Client | `src/lib/apiClient.ts:126-195` | Dynamic `backendUrl`, `FormData`, credentials/Bearer injection, 401 handler, 5s connection test timeout. |
| F3 | `Working` | Native Capacitor Helpers | `src/lib/native.ts:16-98` | StatusBar, SplashScreen, haptics, clipboard fallback, external URL launcher. |
| F4 | `Working` | Branding & Assets | `public/brand/zcae-logo.png`, `ZcaeLogo.tsx` | Consistent ZCAE branding across web favicon, icons, and Android mipmaps/splashes. |
| F5 | `Working` | Dashboard & Filters | `DashboardPage.tsx`, `LeadsPage.tsx`, `ApprovalEditor.tsx` | 6 KPI cards, Recharts bar chart, sorting, lead filters/search, approval guardrail confirmation dialog. |
| F6 | `Working` | Offline PDF Bundling | `src/lib/standaloneEngine.ts:1-6` | Bundles `pdf.worker.min.mjs` locally via Vite `?url` with zero CDN dependency. |
| F7 | `Broken` | Mode B Manual Handoff | `PromptHandoffModal.tsx:49,99-103`, `standaloneEngine.ts:1110-1154` | Missing `/ai/manual-handoff/build` route in Mode B; `/import` ignored `raw_response`. **Fixed in Phase 1.** |
| F8 | `Broken` | Mode B Lead Stage Mapping | `adapters.ts:70-102`, `standaloneEngine.ts:556,875,1081` | `'meeting_scheduled'` and `'researched'` were unmapped and defaulted to `'new'`. **Fixed in Phase 1.** |
| F9 | `Broken` | Mode B AI Hub PUT No-Op | `AiHubTab.tsx:51-79`, `standaloneEngine.ts:1090-1104` | `AiHubTab` ignored `enabled` toggle when building `fallback_order`; Mode B `PUT /ai/providers` was a no-op with wrong response shape. **Fixed in Phase 1.** |
| F10 | `Broken` | `BaileysTab` Unadapted Status | `BaileysTab.tsx:25` | Skipped `adaptSidecarStatusFromApi`, unlike `ConversationsPage.tsx:76`. **Fixed in Phase 1.** |
| F11 | `Broken` | `SecurityTab` Stale Badge | `SecurityTab.tsx:58,98-100` | Always showed `Disabled` because it read `settings.security.password_enabled` instead of `useAuth().status.password_enabled`. **Fixed in Phase 1.** |
| F12 | `Broken` | `LeadDetailDrawer` Field Loss | `LeadDetailDrawer.tsx:51-57,386` | `estimated_value` and `currency` were dropped on save; `PromptHandoffModal` callback passed unadapted lead. **Fixed in Phase 1.** |
| F13 | `Broken` | Mode B "Draft with AI" Blank Body | `ConversationsPage.tsx:146-149`, `standaloneEngine.ts:1022-1043` | Sending empty `body` in Mode B produced a blank draft instead of generating an AI/fallback draft. **Fixed in Phase 1.** |
| F14 | `Broken` | Mode B `/strategize`, `/enrich`, `/jobs` | `LeadDetailDrawer.tsx:88`, `PdfUploadModal.tsx:28`, `standaloneEngine.ts` | Missing `/leads/:id/enrich`, `/leads/:id/strategize` alias, and `GET /jobs`. Scheduled Phase 4. |
| F15 | `Broken` | Other Settings/Form Field Drops | `GmailTab`, `OutreachLimitsTab`, `AlertsBookingTab`, `BaileysTab`, `ManualLeadModal`, `ServiceEditorModal` | ~15 secondary form fields dropped on Save. Scheduled Phase 4. |
| F16 | `Partially working` | `AppShell` Offline Badge | `AppShell.tsx:97-113` | Displayed `"Connected"` even when `apiOffline` was `true`. **Fixed in Phase 1** (shows `"Offline"` with rose styling when unreachable). |
| F17 | `Partially working` | `useAuth` Fail-Open | `useAuth.tsx:46-65` | Non-offline errors (e.g., 500/403) failed open with `authenticated: true, password_enabled: false`. **Fixed in Phase 1** (only bypasses on genuine offline/502+ connection errors; fails closed on HTTP auth/server errors). |
| F18 | `Partially working` | Mobile Nav & Dead Drawer | `AppShell.tsx:29,81-82`, `BottomNav.tsx:16-22` | `mobileOpen` never toggled; `/services` unreachable from `BottomNav`; `Topbar.tsx` unused. Scheduled Phase 4. |
| F19 | `Partially working` | Mixed Design System & Toast Overlap | `Sidebar`, `Button`, `Toast.tsx:32` | Mix of Material 3 and legacy `indigo-600`/`slate-*`; toast overlaps `BottomNav` on mobile. Scheduled Phase 4. |
| F20 | `Missing` | Homepage AI Provider Search | `DashboardPage.tsx` | No search bar to discover/filter AI providers on the homepage. Scheduled Phase 4. |
| F21 | `Missing` | ChatGPT OAuth UI (7 States) | `AiHubTab`, `ModeConfigCard`, `types/api.ts` | No ChatGPT provider option, Connect/Disconnect buttons, or 7-state indicator. Scheduled Phases 2 & 4. |
| F22 | `Missing` | In-App AI Brain Chat Page | `src/pages/` | No general user-to-AI chat page with streaming, history, loading, retry, and errors. Scheduled Phases 3 & 4. |
| F23 | `Missing` | Frontend Lint/Test & A11y | `package.json`, `index.html:7`, `Dialog.tsx`, `Drawer.tsx` | No ESLint/Vitest; `user-scalable=no` blocks pinch-zoom; nested `<a><Button>`; missing `aria-label`s. Scheduled Phases 4 & 6. |
| F24 | `Security concern` | Plaintext `localStorage` | `appConfig.ts:15,26,94`, `apiClient.ts:4,39` | Mode B API keys and Bearer tokens stored unencrypted in `localStorage`. Documented; OAuth tokens will NEVER be stored in frontend/localStorage. |
| F25 | `Security concern` | Mode B Prompts for OpenAI Key | `ModeConfigCard.tsx`, `AiBrainSwitch.tsx` | Existing BYO API key prompt conflicts with SIWC no-API-key requirement for ChatGPT. Scheduled Phase 4. |
| F26 | `Performance issue` | 1.43 MB Single JS Bundle | `vite build` output | Zero `React.lazy()` route splitting; `pdfjs-dist` and `recharts` statically imported. Scheduled Phase 4. |
| F27 | `Performance issue` | Redundant Polling | `AppShell.tsx:62`, `DashboardPage.tsx:130` | Both poll `/analytics/overview` and `/settings` independently (15s and 20s). Scheduled Phase 4. |

### 2.3 Infrastructure, Capacitor/Android & Optional Sidecar

| # | Classification | Area | File & Line(s) | Finding |
|---|---|---|---|---|
| I1 | `Working` | Git & Secret Hygiene | `.env.example`, `.gitignore` | Clean tree, no real secrets tracked (only 1 synthetic test fixture at `test_core_api.py:114`). |
| I2 | `Working` | WhatsApp Sidecar | `sidecar-whatsapp/` | 6/6 tests & `npm run check` pass; disabled by default, loopback bind, fail-closed `503`, `timingSafeEqual` auth, `0o600` persistence. |
| I3 | `Working` | Android Assets | `frontend/android/app/src/main/res/` | Complete adaptive icon and portrait/landscape splash assets across all densities. |
| I4 | `Partially working` | Tracked APK Artifact | `releases/ZCAE.apk`, `.gitignore:41` | 6.2 MB APK tracked in git despite `*.apk` ignore rule; duplicated by root `ZCAE.apk`. |
| I5 | `Partially working` | Capacitor Version Skew | `frontend/package.json:31` | `@capacitor/cli ^8.7.2` vs `@capacitor/core`/`@capacitor/android ^9.2.1`. |
| I6 | `Partially working` | Android Version/Signing | `frontend/android/app/build.gradle` | `versionName "1.0"` vs commit `v1.0.1`; `minifyEnabled false`; no release `signingConfigs`. |
| I7 | `Partially working` | Sidecar Relative Paths | `sidecar-whatsapp/src/config.js:51-52` | `WA_AUTH_DIR` / `WA_RATE_LIMIT_FILE` resolve relative to CWD instead of module dir. |
| I8 | `Missing` | CI/CD & Containers | Repo root | No `.github/workflows/`, `Dockerfile`, or `docker-compose.yml`. |
| I9 | `Missing` | OpenAI OAuth Env Vars | `.env.example`, `backend/.env.example` | No `OPENAI_SIWC_*` environment templates yet. Scheduled Phase 2. |
| I10 | `Security concern` | Android `allowBackup` | `AndroidManifest.xml:5` | `android:allowBackup="true"` permits backup extraction of WebView `localStorage`. |
| I11 | `Security concern` | Android Cleartext Traffic | `AndroidManifest.xml:10`, `capacitor.config.ts:9,12` | `usesCleartextTraffic="true"` / `cleartext: true` / `allowMixedContent: true` (intentional for LAN dev; risky for production OAuth). |
| I12 | `Security concern` | Unofficial Baileys Client | `sidecar-whatsapp/` | Unofficial WhatsApp Web library carries ToS/ban risk (properly disclosed and disabled by default). |

---

## 3. OpenAI "Sign in with ChatGPT" (SIWC) Eligibility & Spec Summary

Source: Official OpenAI documentation research (`developers.openai.com/siwc`, `help.openai.com`, `openai.com/policies/sign-in-with-chatgpt-terms/`).

1. **Two Official Tracks**:
   - **Open-Source / Local-Runtime Track (`token-sharing-open-source`)**: Generally available today with **no waitlist/approval** for open-source apps running locally or on a user-controlled self-hosted runtime. Matches ZCAE's self-hosted Mode A FastAPI architecture.
   - **Commercial / Hosted SaaS Partner Track**: **Waitlist / approval-gated** via `https://openai.com/form/sign-in-with-chatgpt-interest/`. Required before any multi-tenant centralized SaaS deployment.
2. **Protocol & Discovery**:
   - Dynamically resolve endpoints from `https://auth.openai.com/.well-known/openid-configuration` (Issuer: `https://auth.openai.com`).
   - Authorization Code + **PKCE (`S256`)** + cryptographic **`state`** + OIDC `nonce`.
   - Dynamic client registration uses `client_id=dynamic_agent_client` + persistent `ext_agent_host_id` with strict loopback redirect URI `http://127.0.0.1:<port>/auth/callback` (never `localhost`).
3. **Scopes & Resource**:
   - Identity: `openid profile email`
   - Plan usage: `offline_access resource.invoke chatgpt.tokens.use.direct`
   - Resource: `https://api.openai.com/v1`
   - Must verify granted scopes after token exchange (user may uncheck plan usage on consent screen).
4. **Inference & Token Lifecycle**:
   - Models: `GET https://api.openai.com/v1/models`; Inference: `POST https://api.openai.com/v1/responses` (`stream: true`, `store: false`, `Authorization: Bearer <ACCESS_TOKEN>`).
   - Access tokens ~1h; refresh tokens ~30d (rotating on every refresh — MUST serialize refreshes with an async lock). Respect `earliest_refresh_at`. Revoke on disconnect using discovery `revocation_endpoint`.
   - Eligible plans: **Go, Plus, Pro, Business** (not Free).
5. **Hard Prohibitions**:
   - Never ask users for OpenAI API keys for ChatGPT SIWC.
   - Never silently fall back to paid API billing.
   - Never call undocumented `chatgpt.com/backend-api/*` endpoints.
   - Never collect ChatGPT passwords, cookies, or browser sessions.
   - Never fake a `connected` state without real token exchange and verification.

---

## 4. Phase 1 Immediate Fixes vs. Phases 2–4 Roadmap

### Fixed Immediately in Phase 1 (this milestone)
- **Backend**:
  - `"strategy_ready"` → `"strategized"` in `messages.py`, `approvals.py`, `autonomy.py`.
  - Non-existent top-level `lead` field reads (`matched_service_id`, `strategy_tag`, `linkedin_url`, `instagram_handle`) fixed to read from linked `deal` and `lead["socials"]` across `messages.py`, `approvals.py`, `dispatcher.py`, and `autonomy.py`.
  - Gmail OAuth empty-state CSRF bypass fixed in `channels.py` using constant-time `secrets.compare_digest`.
  - SSRF validation guard added for `custom_openai_base_url` (`ai.py` & `openai_compat.py`) — blocks metadata/link-local/unsafe targets while permitting loopback dev URLs (e.g., Ollama/vLLM).
  - Gemini API key moved from URL query parameter to `x-goog-api-key` header (`gemini.py`).
  - Case-insensitive `</untrusted_lead_data>` escaping added in `manual_handoff.py`.
  - Rate limiting added to `PUT /api/auth/password` (`auth.py`).
  - Server-side token invalidation via persisted `auth_token_version` checked in `require_auth` and `/api/auth/status`, incremented on logout-all/password change/disable (`dependencies.py`, `security/auth.py`, `routes/auth.py`).
  - Regression tests added in `backend/tests/test_phase1_fixes.py`.
- **Frontend**:
  - `SecurityTab`: reads `useAuth().status.password_enabled` so password lock status displays accurately.
  - `AppShell`: topbar badge reflects `"Offline"` when `apiOffline` is true instead of misleading `"Connected"`.
  - `adapters.ts`: maps `'meeting_scheduled'` → `'meeting_booked'` and `'researched'` → `'enriched'`.
  - `BaileysTab`: adapts `/channels/baileys/status` via `adaptSidecarStatusFromApi`.
  - `PromptHandoffModal` / `standaloneEngine.ts`: added `/ai/manual-handoff/build` and aligned `/ai/manual-handoff/import` to accept `raw_response`.
  - `useAuth.tsx`: stopped failing open on non-offline HTTP errors (403/500).
  - `AiHubTab.tsx`: persists provider `enabled` toggle via `fallback_order`; Mode B `PUT /ai/providers` persists state and returns adapted shape.
  - `LeadDetailDrawer.tsx`: preserves/sends `estimated_value` & `currency` and adapts lead returned after `PromptHandoffModal`.
  - `ConversationsPage.tsx` / `standaloneEngine.ts`: Mode B "Draft with AI" generates a real draft message when `body` is omitted.

### Scheduled for Phases 2–4
- **Phase 2**: `users` table & per-user `user_id` isolation, official OpenAI SIWC OAuth backend (`/api/oauth/chatgpt/*`), OIDC discovery, PKCE S256, `state` & loopback redirect URI validation, Fernet-encrypted token vault, async-locked token refresh rotation, revocation on disconnect, 7 canonical connection states, env var templates.
- **Phase 3**: `chatgpt_oauth` AI Hub provider, Responses API (`store: false`, SSE streaming), `/api/ai/providers`, `/api/ai/chat`, `/api/ai/chat/stream`, persistent `conversations` & `chat_messages` tables, retry/error handling, per-user conversation isolation.
- **Phase 4**: Mandatory UI/UX overhaul — homepage AI provider search bar, polished 7-state ChatGPT connect UI (zero API key prompts), dedicated in-app AI Chat page, mobile nav fix (`/services` reachable), Toast offset, code-splitting (`React.lazy`), accessibility fixes, remaining Mode B/Settings field-loss fixes, zero dead buttons.
