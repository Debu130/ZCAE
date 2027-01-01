# ZCAE — Official OpenAI Sign in with ChatGPT (Android & Architecture Evaluation)

Verified directly against OpenAI's official developer documentation:
- `https://developers.openai.com/siwc/native-mobile`
- `https://developers.openai.com/siwc/quickstart`
- `https://developers.openai.com/siwc/token-sharing-open-source/sign-in`
- `https://developers.openai.com/siwc/token-sharing-open-source/profiles-and-sessions`
- `https://developers.openai.com/siwc/token-sharing-open-source/errors-and-recovery`

---

## 1. Key Distinction: Identity Login vs. ChatGPT Plan Usage

| Capability | Official OpenAI Track | Callback Mechanism | Client Registration | Grants AI Inference? |
| --- | --- | --- | --- | --- |
| **Identity-only Sign-In** (`openid profile email`) | Native Mobile (`siwc/native-mobile`) | **Direct Android App Link** (`https://app.example.com/oauth/callback` + `assetlinks.json`) or website backend | Registered public client ID (no client secret) | **No** — returns an ID token only |
| **ChatGPT Plan Usage** (`chatgpt.tokens.use.direct` + `resource=https://api.openai.com/v1`) | Open-Source Token Sharing (`token-sharing-open-source/sign-in`) | **Loopback callback listener** (`http://127.0.0.1:<port>/auth/callback`) | First-time `client_id=dynamic_agent_client` + `agent_name_hint` + `ext_agent_host_id` → callback returns **issued `client_id`** | **Yes** — eligible **ChatGPT Plus & Pro** (and supported paid plans) via `POST /v1/responses` (`store: false`) |
| **Commercial Multi-Tenant SaaS Plan Usage** | Partner Trial / Approval (`request-client-id`) | Verified HTTPS redirect URI | Pre-registered client ID (approval-gated) | Only after OpenAI approval |

> **Important:** Do **not** confuse an identity-only App Link login with permission to call the Responses API using the user's ChatGPT plan. Calling `POST /v1/responses` on a user's ChatGPT plan requires the `chatgpt.tokens.use.direct` scope.

---

## 2. Real Official-Spec Bugs Found & Fixed in This Re-Evaluation

Auditing `backend/app/services/openai_oauth.py`, `backend/app/api/routes/oauth_chatgpt.py`, and `backend/app/main.py` against `developers.openai.com/siwc/token-sharing-open-source/sign-in` uncovered **three real protocol bugs**:

1. **Missing `agent_name_hint` on first-time dynamic registration:**
   - OpenAI requires `agent_name_hint` when starting first-time registration with `client_id=dynamic_agent_client`.
   - **Fixed:** Now sends `agent_name_hint=ZCAE` on initial registration.
2. **Callback ignored the OpenAI-issued `client_id` query parameter:**
   - OpenAI states: *"`dynamic_agent_client` is the first-time registration entrypoint, not the client ID to save or use for token exchange."*
   - **Fixed:** Both `/auth/callback` (`main.py`) and `/api/oauth/chatgpt/callback` (`oauth_chatgpt.py`) now accept `client_id`, pass it into `handle_callback(callback_client_id=...)`, exchange the authorization code with the **issued `client_id`**, and persist it in `oauth_connections`.
3. **Reauthorization did not omit `agent_name_hint` or attach login hints:**
   - **Fixed:** Returning sign-ins omit `agent_name_hint`, reuse the saved issued `client_id` + stable `ext_agent_host_id`, and attach `id_token_hint` (loaded securely from the Fernet vault via `_load_token`) and `login_hint` (saved account email).
4. **Regression Test Added:**
   - `backend/tests/test_oauth_chatgpt.py::test_dynamic_agent_client_name_hint_and_issued_client_id_reauth`
   - Full backend suite: **`127 passed, 1 warning`**, `ruff check app tests` clean.

---

## 3. Compliance with Native Android Requirements

- **System browser / Chrome Custom Tabs:** ZCAE uses `@capacitor/browser` (`openExternalUrl` in `frontend/src/lib/native.ts`), which opens **Chrome Custom Tabs** on Android.
- **Zero embedded WebView login:** ZCAE never embeds `chatgpt.com` or Google Sign-In inside an Android `WebView`.
- **Zero API-key prompts for ChatGPT OAuth:** No API key is requested on the ChatGPT OAuth path.
- **Zero unofficial bypasses:** No cookie extraction, no session scraping, no `chatgpt.com/backend-api/*` calls.
- **PKCE (S256), CSRF `state`, OIDC `nonce`, rotation & revocation:** Implemented and unit-tested in `backend/app/security/oauth_pkce.py` and `backend/app/services/openai_oauth.py`.
- **Credential storage:** Encrypted at rest in Mode A backend via **Fernet** (`SecretVault`), never returned in API responses or stored in `localStorage`. *(For a future native Kotlin/AppAuth Android-only identity client, Android Keystore / `EncryptedSharedPreferences` is the equivalent storage layer.)*
- **Error recovery (`401` / `403` / `503` / `429`):** Mapped accurately with zero silent fallback to paid API billing.

---

## 4. Can ZCAE Run OpenAI SIWC Without a Separate Continuously Running PC?

### Short Technical Answer
- **Identity-only login via Android App Link:** Yes (requires owning an HTTPS domain serving `/.well-known/assetlinks.json` and an approved public `client_id` from OpenAI). Note: this alone **does not** grant ChatGPT plan-backed AI inference.
- **Open-source ChatGPT Plan Usage (`dynamic_agent_client`):** Requires a loopback listener (`http://127.0.0.1:<port>/auth/callback`) on the host running ZCAE's backend. A pure static WebView (`Mode B`) cannot host a loopback OAuth callback or hold encrypted server-side tokens.

### Zero-Cost Hosting / Runtime Options
1. **Local PC / Laptop (`./start.sh`) — Recommended & 100% Free:** Runs FastAPI on `127.0.0.1:8000` with `/auth/callback`, Fernet vault, SQLite, PDF+OCR, and optional Ollama.
2. **Android On-Device via Termux (Localhost on the Phone Itself):** Users can run the Python backend directly inside Termux on Android (`127.0.0.1:8000`), then connect **ZCAE.apk** to `http://127.0.0.1:8000` (Mode A). Keeps `127.0.0.1` loopback completely on the phone with zero PC or cloud cost.
3. **Always-Free Cloud VM (Oracle Cloud Always Free ARM / Fly.io / Render):** Can host the FastAPI backend for Mode A remote access, **but** commercial/multi-tenant hosted SIWC plan usage requires OpenAI approval (`https://openai.com/form/sign-in-with-chatgpt-interest/`) and a verified HTTPS redirect URI + `assetlinks.json`.

---

## 5. Remaining External Requirements & Physical-Device Testing Checklist

This build environment is a headless remote Linux VM with **no physical Android device** and **no real ChatGPT Plus/Pro account credentials**. Live interactive consent cannot be executed or faked here.

### Manual Device Verification Checklist (on real Android device + eligible Plus/Pro account)
- [ ] Start backend (`./start.sh` on PC or Termux on Android) and confirm `GET /api/health` returns `200`.
- [ ] Tap **Connect ChatGPT** → confirm Chrome Custom Tabs opens `https://auth.openai.com/api/accounts/authorize` with `client_id=dynamic_agent_client`, `agent_name_hint=ZCAE`, `ext_agent_host_id`, `code_challenge_method=S256`.
- [ ] Complete login & consent with an eligible ChatGPT Plus/Pro account.
- [ ] Confirm OpenAI redirects to `/auth/callback` with `code`, `state`, and issued `client_id`.
- [ ] Confirm status transitions to `connected` with `has_plan_usage_scope: true`.
- [ ] Send a real prompt in **AI Chat** and receive a real Responses API answer (`store: false`).
- [ ] Restart ZCAE and verify connection persists without re-login.
- [ ] Test **Disconnect** → verify tokens wiped & state becomes `disconnected`.
- [ ] Test **Reconnect** → verify `agent_name_hint` omitted, issued `client_id` reused, `id_token_hint` / `login_hint` included.
- [ ] Test ineligible Free account / `429` usage limit → verify clear error with zero fallback to paid API billing.

### OpenAI External Prerequisites
- Eligible account: **ChatGPT Plus or Pro** (and supported paid tiers; Free tier is ineligible).
- Commercial multi-tenant SaaS / registered public client ID with HTTPS App Link: requires domain verification (`/.well-known/assetlinks.json`) and OpenAI approval via `https://openai.com/form/sign-in-with-chatgpt-interest/`.
