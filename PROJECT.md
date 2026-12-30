# Project: Zero-Cost AI Executive (v1 MVP)

## Architecture
A local-first, zero-cost-first monorepo in `/home/antigravity/zero-cost-ai-executive`:
- **`backend/`** — Python 3.12 (`FastAPI` + in-process `asyncio` workers + `aiosqlite` WAL SQLite database with `Protocol`-based Repository layer for future Postgres/Supabase/Firestore swap).
- **`frontend/`** — React 19 + Vite 6 + Tailwind CSS + TypeScript + Recharts + Lucide Icons monitoring dashboard (proxies `/api` to `http://127.0.0.1:8000` in dev; can also be served statically or via Vite preview).
- **`sidecar-whatsapp/`** — Optional, opt-in Node.js 22 + Express 4 + `@whiskeysockets/baileys` WhatsApp Web bridge bound to `127.0.0.1:3001` (disabled by default: `WA_SIDECAR_ENABLED=false`).
- **Docs & Startup Scripts** — Root `README.md`, `.env.example`, and `start.sh` / quick-start scripts.

## Code Layout
```text
zero-cost-ai-executive/
├── PROJECT.md
├── README.md
├── .env.example
├── .gitignore
├── start.sh
├── backend/
│   ├── requirements.txt
│   ├── .env.example
│   ├── pyproject.toml
│   ├── data/                        # Gitignored runtime DB, master key, uploads
│   ├── app/
│   │   ├── main.py                  # FastAPI app factory, CORS, lifespan, routers
│   │   ├── config.py                # Pydantic BaseSettings
│   │   ├── dependencies.py          # Depends(): repos, services, require_auth
│   │   ├── security/                # crypto.py (Fernet), auth.py (scrypt+HMAC), ssrf.py
│   │   ├── db/                      # connection.py (WAL), migrations.py, migrations/001_init.sql
│   │   ├── repositories/            # base.py (Protocols), factory.py, sqlite/*.py
│   │   ├── schemas/                 # Pydantic v2 DTOs (snake_case)
│   │   ├── services/
│   │   │   ├── pdf_pipeline.py      # PyMuPDF + pdfplumber + optional pytesseract OCR
│   │   │   ├── dedup.py             # Email, phone (digits/E.164), name+city dedup
│   │   │   ├── enrichment.py        # SSRF-safe public website/social HTML enrichment
│   │   │   ├── language.py          # en / hi / hinglish detector + override
│   │   │   ├── sales_brain.py       # Strategy, pitch, reply & objection engine + price/discount guardrails
│   │   │   ├── autonomy.py          # Opt-out detector, draft-vs-auto router, Gmail-safe rate warning
│   │   │   ├── alerts.py            # Email & Telegram alert hooks + SSE event broadcaster
│   │   │   ├── analytics.py         # Conversion metrics (reply/meeting/close) per service & strategy
│   │   │   ├── ai_hub/              # base.py, hub.py, ollama.py, gemini.py, openai_compat.py, manual_handoff.py
│   │   │   └── channels/            # base.py, gmail_smtp_imap.py, gmail_oauth.py, whatsapp_click.py, social_dm.py, baileys_client.py, stubs.py
│   │   ├── workers/                 # manager.py, lead_worker.py, gmail_poller.py, followup_worker.py
│   │   └── api/                     # router.py, routes/*.py
│   └── tests/                       # pytest unit & integration suite
├── frontend/
│   ├── package.json
│   ├── index.html
│   ├── vite.config.ts               # /api proxy -> http://127.0.0.1:8000
│   ├── tsconfig.json
│   ├── tailwind.config.js
│   ├── postcss.config.js
│   ├── .env.example
│   └── src/
│       ├── main.tsx, index.css, App.tsx
│       ├── types/api.ts             # Shared snake_case DTOs matching FastAPI
│       ├── lib/                     # apiClient.ts, format.ts, channels.ts, cn.ts
│       ├── hooks/                   # useAuth.tsx, usePolling.ts, useToast.tsx
│       ├── components/              # layout/, ui/, dashboard/, leads/, approvals/, conversations/, services/, settings/
│       └── pages/                   # LoginPage, DashboardPage, LeadsPage, LeadDetailPage, ApprovalsPage, ConversationsPage, ServicesPage, SettingsPage
└── sidecar-whatsapp/
    ├── package.json
    ├── .env.example
    ├── .gitignore
    ├── README.md
    └── src/
        ├── index.js
        ├── config.js
        ├── middleware/auth.js       # X-Sidecar-Token constant-time check
        ├── services/                # rateLimiter.js, sendQueue.js, whatsappClient.js
        └── routes/sidecarRoutes.js  # /health, /status, /qr, /connect, /disconnect, /send
```

## Feature Inventory
Every feature from `ORIGINAL_REQUEST.md` is assigned to a milestone:

| # | Feature | Description | Milestone | Source |
|---|---------|-------------|-----------|--------|
| 1 | Local-first FastAPI + SQLite WAL + Repository layer | Clean `Protocol` repo layer ready for Postgres/Supabase/Firestore swap | M1 | ORIGINAL_REQUEST |
| 2 | Encrypted credential vault & optional password auth | Fernet encryption (`data/.master.key` or `APP_SECRET_KEY`) + `scrypt` & HMAC cookie/Bearer auth + non-localhost warning | M1 | ORIGINAL_REQUEST |
| 3 | Settings, outreach controls & audit trail | Pause/resume/stop, daily limits, dedup toggles, audit log, SSE stream | M1 | ORIGINAL_REQUEST |
| 4 | Digital & scanned/table PDF ingestion + OCR fallback | PyMuPDF + pdfplumber + graceful `pytesseract` OCR fallback (`fitz` pixmap rendering, no poppler required) | M2 | ORIGINAL_REQUEST |
| 5 | Sequential lead processing queue & deduplication | DB-backed `lead_jobs` + `asyncio.Lock`, email/phone/name+city dedup | M2 | ORIGINAL_REQUEST |
| 6 | Optional SSRF-safe public website/social enrichment | DNS/IP blocklist, redirect re-validation, byte/time caps, pain-point cues | M2 | ORIGINAL_REQUEST |
| 7 | Pluggable "Any AI" Hub with auto-fallback | Ollama default -> Gemini, Groq, OpenRouter, custom OpenAI-compatible + circuit breaker cooldown | M3 | ORIGINAL_REQUEST |
| 8 | 1-click manual AI handoff | Copy-ready prompt builder + ChatGPT/Gemini URLs + paste-back importer | M3 | ORIGINAL_REQUEST |
| 9 | Editable Service Catalog & Negotiation Playbook | All 8 default categories + custom services (INR/USD, target/floor/max discount %, delivery, FAQ/objection scripts) | M3 | ORIGINAL_REQUEST |
| 10 | Sales & Negotiation Brain + language auto-match | Strategy/pitch/reply/objection engine, English/Hindi/Hinglish auto-match, deterministic floor/discount guardrails | M3 | ORIGINAL_REQUEST |
| 11 | Gmail channel (SMTP/IMAP + optional OAuth 2.0) | App Password SMTP sender & IMAP reply poller + optional Gmail API OAuth 2.0 REST flow | M4 | ORIGINAL_REQUEST |
| 12 | WhatsApp click-to-chat (`wa.me`) & Social DM drafts | Copy-ready LinkedIn/Instagram DM drafts and zero-risk `wa.me` links | M4 | ORIGINAL_REQUEST |
| 13 | Opt-in Node.js Baileys WhatsApp Web sidecar | Separate Express + Baileys microservice, `WA_SIDECAR_ENABLED=false` default, `X-Sidecar-Token` auth, sliding-window rate limits, risk disclaimer | M4 | ORIGINAL_REQUEST |
| 14 | Phase-2 stubs & PSTN voice deferral | Telegram bot outreach & Android SMS gateway stubs; PSTN AI voice explicitly noted as deferred | M4 | ORIGINAL_REQUEST |
| 15 | Autonomy engine, Approval Queue & opt-out auto-flag | Draft-and-approve for initial outreach/pricing/discounts/contracts/escalations; autonomous standard replies & follow-ups; stop/unsubscribe/not interested detection | M4 | ORIGINAL_REQUEST |
| 16 | Alerts, Gmail-safe rate warnings & booking link | Dashboard Approval Queue + Email/Telegram alert hooks + non-blocking rate warnings + Cal.com/Google Calendar link | M4 | ORIGINAL_REQUEST |
| 17 | Conversion tracking analytics | Real reply/meeting/close rates per service & per strategy | M4 | ORIGINAL_REQUEST |
| 18 | React + Vite + Tailwind monitoring dashboard | All 6 views (Dashboard, Leads/CRM, Approval Queue, Conversations/Channels, Services/Playbook, Settings/AI Hub) + LoginPage | M5 | ORIGINAL_REQUEST |
| 19 | Documentation, quick-start scripts & E2E verification | Root `README.md`, `.env.example`, `start.sh`, live FastAPI + SQLite smoke test, frontend build, sidecar checks, forensic audit | M6 | ORIGINAL_REQUEST |

## Milestones
| # | Name | Scope | Dependencies | Status |
|---|------|-------|-------------|--------|
| M1 | Backend Core & Security | `backend/app/{main,config,dependencies}.py`, `security/`, `db/`, `repositories/`, core schemas & routes (health, auth, settings, events, services/leads/jobs CRUD skeleton) | none | DONE |
| M2 | PDF Pipeline, Dedup & Enrichment | `pdf_pipeline.py`, `dedup.py`, `enrichment.py`, `lead_worker.py`, PDF upload & job progress APIs | M1 | DONE |
| M3 | AI Hub & Sales/Negotiation Brain | `ai_hub/*`, `language.py`, `sales_brain.py`, AI/strategy/manual-handoff APIs | M1 | DONE |
| M4 | Channels, Autonomy, Alerts, Analytics & Baileys Sidecar | `channels/*`, `autonomy.py`, `alerts.py`, `analytics.py`, `gmail_poller.py`, `followup_worker.py`, approvals/messages/deals/channels/analytics APIs, `sidecar-whatsapp/` | M1, M2, M3 | DONE |
| M5 | Frontend Dashboard | `frontend/` (React 19 + Vite 6 + Tailwind + TypeScript + Recharts + Lucide) covering all views wired to `/api` | M1 (contract defined) | DONE |
| M6 | Integration, Docs, Scripts & Verification | Root `README.md`, `.env.example`, `start.sh`, full backend tests, frontend typecheck/build, sidecar smoke test, live FastAPI+SQLite E2E smoke test, independent review/challenger/audit | M1–M5 | DONE |

## Interface Contracts

### Global REST API Conventions (Frontend ↔ Backend)
- Base URL prefix: **`/api`** (Vite dev proxy forwards `/api` → `http://127.0.0.1:8000`).
- JSON field casing: **`snake_case`** everywhere in request/response payloads.
- Auth: `HttpOnly`, `SameSite=Lax` cookie `session_token` **and** optional `Authorization: Bearer <token>` header. When dashboard password is not configured, `require_auth` passes through transparently.
- Error envelope: `{ "detail": "<human-readable message>", "code": "<optional_machine_code>" }` with standard HTTP status codes (`400`, `401`, `403`, `404`, `409`, `422`, `429`, `500`, `503`).
- Secrets policy: **Never** return plaintext secrets from any GET/PUT endpoint. Only return boolean flags (e.g., `has_api_key`, `has_app_password`, `has_bot_token`, `has_sidecar_token`) and optional last-4-char `hint`.

### Canonical API Endpoints (`/api`)
- Health: `GET /api/health`
- Auth: `GET /api/auth/status`, `POST /api/auth/login`, `POST /api/auth/logout`, `PUT /api/auth/password`
- Leads: `POST /api/leads/upload-pdf`, `POST /api/leads`, `GET /api/leads`, `GET /api/leads/{lead_id}`, `PATCH /api/leads/{lead_id}`, `DELETE /api/leads/{lead_id}`, `POST /api/leads/{lead_id}/enrich`, `POST /api/leads/{lead_id}/strategize`, `POST /api/leads/{lead_id}/opt-out`
- Jobs: `GET /api/jobs`, `GET /api/jobs/{job_id}`
- Services: `GET /api/services`, `POST /api/services`, `PUT /api/services/{service_id}`, `DELETE /api/services/{service_id}`
- AI Hub: `GET /api/ai/providers`, `PUT /api/ai/providers`, `POST /api/ai/providers/{name}/test`, `POST /api/ai/manual-handoff/build`, `POST /api/ai/manual-handoff/import`, `GET /api/ai/runs`
- Deals: `GET /api/deals`, `GET /api/deals/{deal_id}`, `PATCH /api/deals/{deal_id}`
- Messages: `GET /api/messages`, `POST /api/messages/draft`, `POST /api/messages/{message_id}/send`, `POST /api/messages/inbound/simulate`
- Approvals: `GET /api/approvals`, `POST /api/approvals/{id}/approve`, `POST /api/approvals/{id}/edit-approve`, `POST /api/approvals/{id}/reject`
- Channels: `GET /api/channels/status`, `POST /api/channels/gmail/test`, `POST /api/channels/gmail/poll-now`, `GET /api/channels/gmail/oauth/start`, `GET /api/channels/gmail/oauth/callback`, `GET /api/channels/baileys/status`, `POST /api/channels/baileys/connect`, `POST /api/channels/baileys/disconnect`, `POST /api/channels/baileys/send-test`
- Settings: `GET /api/settings`, `PUT /api/settings`, `PUT /api/settings/secrets`, `POST /api/settings/pause`, `POST /api/settings/alerts/test`
- Analytics: `GET /api/analytics/overview`, `GET /api/analytics/by-service`, `GET /api/analytics/by-strategy`
- Events: `GET /api/events` (SSE)

### Backend ↔ Optional Baileys Sidecar (`http://127.0.0.1:3001`)
- Auth header on all routes except `GET /health`: `X-Sidecar-Token: <WA_SIDECAR_TOKEN>` (constant-time `crypto.timingSafeEqual`).
- `GET /health` → `200 { ok: true, enabled, paired, state, uptimeMs, disclaimer }`
- `GET /status` → `200 { enabled, state, pairedPhone, pairedName, reconnectAttempts, rateLimits, lastError, disclaimer }`
- `GET /qr` → `200 { available, qrDataUrl, expiresAt, state }`
- `POST /connect` → `403` if disabled, else `202 { state }`
- `POST /disconnect` → `200 { state }`
- `POST /send` → `{ to, text, leadId?, messageId?, dryRun? }` → `403` if disabled, `429` if rate-limited, `503` if not connected, `200 { sent, waMessageId, jid, rateLimits }`

## Environment Prerequisites (Honest Notes)
- Available on this VM: Python `3.12.16` (`uv 0.13.9`, `venv`), Node `v22.23.5`, `npm 12.2.2`, `sqlite3 3.45.1` / `3.50.6`.
- Optional external runtime binaries **not preinstalled** on this VM (gracefully handled at runtime and documented in `README.md`):
  - `ollama` (for local LLM inference on `http://127.0.0.1:11434`; auto-falls back to free-tier APIs or manual handoff).
  - `tesseract-ocr` (+ `tesseract-ocr-hin` for Hindi scanned PDFs; digital/table PDFs work out of the box via `PyMuPDF`/`pdfplumber`).
  - Live Gmail / Gemini / Groq / OpenRouter / Telegram credentials (user-configured in Settings or `.env`).
  - WhatsApp phone pairing for optional `sidecar-whatsapp` (disabled by default; `wa.me` click-to-chat is the zero-risk default).
