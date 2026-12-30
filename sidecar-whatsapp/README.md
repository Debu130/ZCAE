# WhatsApp Web Sidecar (Optional — Baileys)

An **optional, opt-in** Node.js 22 + Express 4 + `@whiskeysockets/baileys` bridge microservice for the **Zero-Cost AI Executive** dashboard.

> **Important Risk Disclaimer**
>
> This sidecar uses **Baileys**, an **unofficial** WhatsApp Web client library. Sending automated or bulk messages through unofficial WhatsApp Web automation violates WhatsApp's Terms of Service and carries a real risk of **temporary or permanent account restriction or ban**.
>
> **Disabled by default (`WA_SIDECAR_ENABLED=false`).** The main Zero-Cost AI Executive backend and dashboard work 100% without starting this sidecar, using official **click-to-chat (`wa.me`) links** as the recommended zero-risk default. Only enable this sidecar if you accept the risk and preferably with a dedicated number and conservative rate limits.

---

## Quick Start (Opt-In Setup)

1. **Install dependencies** (requires Node.js `>=20`):
   ```bash
   cd sidecar-whatsapp
   npm install
   ```

2. **Create `.env` from `.env.example`**:
   ```bash
   cp .env.example .env
   ```

3. **Generate a strong shared secret token**:
   ```bash
   node -e "console.log(require('crypto').randomBytes(32).toString('hex'))"
   ```
   Put the generated value in **both**:
   - `sidecar-whatsapp/.env` as `WA_SIDECAR_TOKEN`
   - `backend/.env` (or Settings → Baileys Sidecar in the dashboard)

4. **Leave disabled to test safely, or opt in**:
   - Default safe mode: `WA_SIDECAR_ENABLED=false`
   - Opt-in live mode: `WA_SIDECAR_ENABLED=true`

5. **Run the sidecar** (binds to loopback `127.0.0.1:3001` by default):
   ```bash
   npm start
   ```

6. **Pair via QR code** (only when `WA_SIDECAR_ENABLED=true`):
   - Trigger `POST /connect` (or click **Connect** in Dashboard → Settings → Baileys Sidecar).
   - Fetch `GET /qr` (or scan the QR displayed in the dashboard) using WhatsApp → **Linked Devices**.
   - Local auth state is saved under `./data/auth_state` (gitignored, mode `0700`). Treat it like a password—never commit or share it.

---

## HTTP API Contract

All endpoints **except `GET /health`** require the header:

```
X-Sidecar-Token: <WA_SIDECAR_TOKEN>
```

Token comparison uses SHA-256 + `crypto.timingSafeEqual`. If `WA_SIDECAR_TOKEN` is missing or left as the default placeholder, all protected endpoints **fail closed with HTTP `503`**.

| Method & Path | Auth | Description |
|---|---|---|
| `GET /health` | None | Always `200`. Returns `{ ok, enabled, paired, state, uptimeMs, disclaimer }`. Never leaks token or QR. |
| `GET /status` | Required | Full state (`disabled`, `offline`, `disconnected`, `connecting`, `qr_ready`, `connected`, `logged_out`, `error`), `pairedPhone`, `pairedName`, `reconnectAttempts`, `rateLimits`, `lastError`, `disclaimer`. |
| `GET /qr` | Required | Returns `{ available, qrDataUrl, expiresAt, state }`. Gracefully returns `available: false` when disabled, offline, or already connected. |
| `POST /connect` | Required | Returns `403 SIDECAR_DISABLED` if disabled. Otherwise initiates lazy-loaded Baileys socket and returns `202`. |
| `POST /disconnect` | Required | Body `{ logout?: boolean }`. Closes socket cleanly. If `logout: true`, deletes `./data/auth_state`. |
| `POST /send` | Required | Body `{ to, text, leadId?, messageId?, dryRun? }`. Enforces opt-in (`403`), connected check (`503`), sliding-window rate limits (`429` with `retryAfterMs`), WhatsApp registration check via `onWhatsApp()` (`404`), and single-flight FIFO jitter queue. |

---

## Safety & Degradation Features

- **Opt-in by default**: `WA_SIDECAR_ENABLED=false`.
- **Loopback-only binding**: Defaults to `127.0.0.1:3001` so the sidecar is not exposed to your LAN or internet.
- **Lazy Baileys loading**: `@whiskeysockets/baileys` is imported dynamically inside `connect()` so disabled startup never fails or consumes unnecessary memory.
- **Persisted sliding-window rate limiter**: Enforces per-minute (`3`), per-hour (`20`), and per-day (`80`) limits persisted to `./data/rate_limits.json` across restarts.
- **Single-flight FIFO send queue with jitter**: Enforces randomized delay (`4000–12000ms` default) between consecutive sends to prevent burst traffic.
- **Graceful disconnect handling**: `DisconnectReason.loggedOut` transitions cleanly to `logged_out` without infinite reconnect loops; transient drops use capped exponential backoff (2s → 60s).
- **Dry-run support**: `POST /send` with `{ "dryRun": true }` validates phone/text and checks rate limits without consuming quota or touching the WhatsApp socket.

---

## Scripts

```bash
npm start      # Start the sidecar server
npm run dev    # Start with Node --watch
npm run check  # Syntax-check all source files (node --check)
npm test       # Run rate limiter unit checks & live disabled-mode smoke test
```
