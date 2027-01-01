# ZCAE — Zero-Cost AI Executive

<p align="left">
  <img src="frontend/public/brand/zcae-logo.png" alt="ZCAE logo" width="84" />
</p>

## Download ZCAE (Android APK — v1.7.0)

- **Direct Download (Public):** **[Download `ZCAE.apk` (v1.7.0, 5.9 MB)](https://github.com/Debu130/ZCAE/raw/main/releases/ZCAE.apk)**
- **SHA-256:** `5c1bc66cefc693c370548db7269445b4e9b727d920ab56ec3e4f1352779ae613`
- Transfer to any Android device, tap to install (*allow Install unknown apps* if prompted), and open **ZCAE**.
- **Starts ready on-device (Mode B):** Upload PDFs, toggle **Auto AI** ↔ **Manual AI (1-click ChatGPT / Gemini handoff)** right on the Home screen, connect your **ChatGPT Plus/Pro** account natively inside the APK, and open native WhatsApp/Gmail/DM drafts with zero server setup.
- **Optional Mode A (Connected Backend):** Tap **On-Device** in the top bar anytime to connect your local Wi-Fi or tunnel FastAPI backend for OCR, Ollama, Gmail IMAP auto-polling, and optional Baileys sidecar.

### How to Log In & Use ChatGPT

1. **Android APK — Native Sign in with ChatGPT (No PC or API key needed in v1.7.0):**
   - Open **ZCAE** → **AI Chat** or **Home → Connect ChatGPT**.
   - ZCAE opens OpenAI's official `auth.openai.com` page in **Chrome Custom Tabs** (never an embedded WebView, never asks for your password or API key).
   - Sign in with an eligible **ChatGPT Plus or Pro** account and allow **Use your ChatGPT plan** (`chatgpt.tokens.use.direct`). *(Free accounts are ineligible per OpenAI's policy; ZCAE never falls back to paid API billing.)*
   - ZCAE receives the callback on its on-device `127.0.0.1:1455` loopback listener (with ephemeral port fallback), repeats `resource=https://api.openai.com/v1` on token exchange & refresh, validates the RS256 OIDC ID token, encrypts tokens in **Android Keystore (AES-256-GCM)**, and routes chats directly to OpenAI's Responses API (`store: false`) with your CRM context.
2. **PC / Laptop (Mode A — Local Backend):**
   - Run `./start.sh` on your computer (starts FastAPI with `http://127.0.0.1:8000/auth/callback` and Fernet-encrypted token vault).
   - Open `http://127.0.0.1:5173` → **AI Chat** or **Home → Connect ChatGPT**.
3. **Free Alternatives (Zero subscription required):**
   - Paste a **free API key** from **Google AI Studio (Gemini)**, **Groq**, or **OpenRouter** in **Settings**.
   - Or flip the **Manual AI** pill on **Home** for 1-tap copy & open in **ChatGPT / Gemini**.

---

A local-first, zero-cost-first autonomous AI Sales & Deal Closing Agent built with **FastAPI + SQLite (WAL)**, **React 19 + Vite + Tailwind CSS**, **Capacitor Android APK (`ZCAE`)**, and an optional **Node.js Baileys WhatsApp Web sidecar**.

There are **no mandatory paid AI APIs or paid telephony requirements**. All data stays on your device/machine behind a clean `Protocol`-based repository layer so a free-tier cloud DB (Postgres / Supabase / Firestore) can be plugged in later.

---

## What v1 MVP Does

1. **Lead Input (PDF + OCR + Manual)**: Upload digital, table, or scanned PDFs containing business/shop details (`PyMuPDF` + `pdfplumber` + optional local `Tesseract` OCR fallback). Leads are deduplicated by email, phone (digits/E.164), or name+city.
2. **Enrichment & Sequential Processing**: Processes leads sequentially via a DB-backed queue with optional SSRF-safe public website/social HTML enrichment to spot pain-point cues.
3. **Pluggable AI Hub ("Any AI")**: Local **Ollama** by default, with automatic fallback to free-tier APIs (**Gemini**, **Groq**, **OpenRouter**, or any custom OpenAI-compatible endpoint) and a **1-click manual handoff** to ChatGPT/Gemini.
4. **Sales & Negotiation Brain**: Editable Service Catalog & Negotiation Playbook covering all 8 default service categories (Website Development, AI Chatbot Development, AI Automation, Business Process Automation, Web Applications, Software Development, Digital Solutions, Online Monetization) plus custom entries. Supports INR/USD pricing, floor price & max discount guardrails, objection/FAQ scripts, and English/Hindi/Hinglish language auto-matching.
5. **Communication & Approval Queue**: Draft-and-approve safety for initial outreach, pricing/discounts, contracts, and escalations; autonomous mode for standard replies and routine follow-ups. Includes opt-out auto-flagging (`stop` / `unsubscribe` / `not interested`), Gmail-safe rate warnings, and instant Dashboard/Email/Telegram alerts.
6. **Monitoring Dashboard & Conversion Tracking**: Tracks real reply, meeting, and close conversion rates per service and per strategy—zero fake/mock dashboard metrics.

---

## Architecture

```text
+----------------------------------+        /api (Vite proxy in dev)
|  React 19 + Vite + Tailwind UI   |----------------------------------+
|  http://127.0.0.1:5173           |                                  |
+----------------------------------+                                  v
                                                   +----------------------------------+
                                                   |  FastAPI Backend + Async Workers |
                                                   |  http://127.0.0.1:8000           |
                                                   |  - PDF/OCR pipeline & dedup      |
                                                   |  - AI Hub + Sales Brain          |
                                                   |  - Autonomy & Approval Queue     |
                                                   |  - Fernet Vault & Auth/SSRF      |
                                                   |  - SQLite (WAL) Repository Layer |
                                                   +--------+---------------+---------+
                                                            |               |
                     +--------------------------------------+               |
                     |                                                      |
                     v                                                      v
  +-------------------------------------+                +------------------------------------+
  | AI Providers (Pluggable Hub)        |                | Channels & Alerts                  |
  | - Ollama (127.0.0.1:11434, default) |                | - Gmail (SMTP/IMAP + OAuth 2.0)    |
  | - Gemini / Groq / OpenRouter        |                | - wa.me click-to-chat drafts       |
  | - Custom OpenAI-compatible API      |                | - LinkedIn / Instagram DM drafts   |
  | - 1-click ChatGPT/Gemini handoff    |                | - Telegram instant alert hooks     |
  +-------------------------------------+                | - Optional Baileys WA Sidecar      |
                                                         |   (127.0.0.1:3001, disabled by def)|
                                                         +------------------------------------+
```

---

## Quick Start

### 1. Using `./start.sh`

Check prerequisites first:

```bash
./start.sh --check
```

Start the Backend (`127.0.0.1:8000`) and Frontend (`127.0.0.1:5173`):

```bash
./start.sh
```

Other launcher flags:

```bash
./start.sh --backend-only    # Start only FastAPI backend
./start.sh --frontend-only   # Start only Vite React dashboard
./start.sh --with-sidecar    # Also start optional Baileys sidecar (127.0.0.1:3001)
```

Press `Ctrl+C` to cleanly stop all started child processes.

### 2. Manual Startup

**Backend (`backend/`):**

```bash
cd backend
uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt
cp .env.example .env   # optional — sensible local defaults already apply
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Frontend (`frontend/`):**

```bash
cd frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```

**Optional WhatsApp Sidecar (`sidecar-whatsapp/`):**

```bash
cd sidecar-whatsapp
npm install
cp .env.example .env   # set WA_SIDECAR_ENABLED=true and a strong WA_SIDECAR_TOKEN to opt in
npm start
```

---

## External Runtime Prerequisites (Honest Notes)

Core development works with **Python 3.12+**, **Node.js 20+ (22 tested)**, **npm**, and **SQLite** (all available locally). The following external tools/credentials are **optional and not preinstalled** in the default dev environment:

| Dependency | Purpose | Status if Missing |
|---|---|---|
| **Ollama** (`http://127.0.0.1:11434`) | Local, offline LLM inference (`llama3.2` default) | Gracefully falls back to free-tier APIs (Gemini/Groq/OpenRouter) or 1-click manual handoff. |
| **`tesseract-ocr`** (+ `tesseract-ocr-hin`) | OCR fallback for scanned/image-only PDFs (including Hindi) | Digital and table PDFs work out of the box via `PyMuPDF` and `pdfplumber`. `/api/health` reports `tesseract_available: false`. |
| **Gmail / AI / Telegram Credentials** | Live email send/poll, cloud LLM fallbacks, Telegram alerts | Configured by you in **Settings** (encrypted at rest) or `.env`. |
| **WhatsApp Phone Pairing** | Required only for opt-in `sidecar-whatsapp/` | Sidecar is disabled by default; official `wa.me` click-to-chat links work immediately with zero pairing. |

---

## AI Hub Fallback Chain & Manual Handoff

Configure providers in **Dashboard → Settings → AI Hub** (API keys are encrypted with Fernet at rest and never returned in plaintext):

1. **Ollama** (local default at `http://127.0.0.1:11434`)
2. **Gemini** free tier
3. **Groq** free tier
4. **OpenRouter** free tier
5. **Custom OpenAI-compatible** endpoint

Failed providers automatically trip a circuit-breaker cooldown so requests move smoothly down the fallback chain. When no local model or API key is configured, use the **1-click Manual Handoff** modal to copy a tailored sales/objection prompt, open ChatGPT or Gemini in your browser, and paste the reply back into the lead record.

---

## Communication Channels

| Channel | Status | Notes |
|---|---|---|
| **Gmail** (SMTP/IMAP App Password **or** Gmail API OAuth 2.0) | **Active in v1** | Includes non-blocking Gmail-safe rate warnings and reply polling. |
| **WhatsApp Click-to-Chat (`wa.me`)** | **Active in v1** | Recommended zero-cost, zero-ban-risk default. Opens pre-filled drafts. |
| **Social DM Drafts (LinkedIn / Instagram)** | **Active in v1** | Copy-ready personalized outreach drafts. |
| **Baileys WhatsApp Web Sidecar** | **Opt-in in v1** | Disabled by default (`WA_SIDECAR_ENABLED=false`). Uses sliding-window rate limits (`3/min`, `20/hr`, `80/day`), randomized jitter (`4–12s`), and `X-Sidecar-Token` auth. |
| **Telegram Bot Outreach** | **Phase-2 stub** | Note: Telegram *instant owner alerts* are supported separately; automated prospect outreach is stubbed. |
| **Android SMS Gateway** | **Phase-2 stub** | Planned for a future release. |
| **PSTN AI Voice Calling** | **Deferred** | Carrier/telephony fees prevent reliable zero-cost automated PSTN calling in v1. |

> **Risk Disclaimer (Baileys Sidecar):** `@whiskeysockets/baileys` connects via the unofficial WhatsApp Web protocol. Automated messaging can violate WhatsApp's Terms of Service and may result in temporary or permanent account bans. Only enable it explicitly with conservative rate limits, or stick to official `wa.me` click-to-chat drafts.

---

## Autonomy, Controls & Security

- **Approval Queue**: Initial outreach, pricing/discount offers, contracts, and escalated objections require human approval (approve, edit-and-approve, or reject). Routine replies and follow-ups can run autonomously.
- **Opt-out Auto-Flagging**: Replies containing opt-out cues (`stop`, `unsubscribe`, `not interested`, etc.) are automatically flagged to halt further outreach.
- **Rate Warnings & Pause/Stop**: Configurable daily limits, email/phone/name+city deduplication, non-blocking Gmail-safe rate warnings, and instant global pause/stop buttons.
- **Meeting Scheduling**: Uses your free Cal.com or Google Calendar booking link.
- **Encrypted Secret Vault**: Saved API keys, Gmail credentials, Telegram tokens, and sidecar tokens are encrypted at rest with **Fernet** using `APP_SECRET_KEY` or an auto-generated `0600` key file at `backend/data/.master.key`. API responses only expose boolean `has_*` flags and optional 4-char hints.
- **Optional Dashboard Password**: Leave empty for passwordless local dev, or set `DASHBOARD_PASSWORD` / configure via **Settings → Security** (`scrypt` password hashing, HMAC-SHA256 signed `HttpOnly` cookie or Bearer token, login rate limiting). Strongly recommended whenever exposing the dashboard over a tunnel or network.
- **SSRF Protection**: Optional public website enrichment validates schemes (`http`/`https`), blocks private/loopback/link-local/reserved IPs via DNS resolution, re-validates redirects, and enforces strict byte/time caps.

---

## Testing & Verification Commands

**Backend (`backend/`):**

```bash
cd backend
.venv/bin/ruff check app tests
.venv/bin/pytest -v
```

**Frontend (`frontend/`):**

```bash
cd frontend
npm run typecheck
npm run build
```

**Optional WhatsApp Sidecar (`sidecar-whatsapp/`):**

```bash
cd sidecar-whatsapp
npm run check
npm test
```

See also:
- `.env.example` — Consolidated environment variable reference
- `sidecar-whatsapp/README.md` — Detailed opt-in WhatsApp sidecar guide
- `PROJECT.md` — Architecture & API interface contracts
