# FINAL_VALIDATION_REPORT.md — ZCAE v1.6.0

## Release Metadata
- **App Name:** ZCAE (`com.zcae.app`)
- **Version:** `1.6.0` (`versionCode 6`)
- **APK File:** `releases/ZCAE.apk` (`5.9 MB`)
- **SHA-256:** `5524bbc771f1dfc6d276ff0cf6b6fd2fe68bbd83527660b43a348882f6d1c0a4`
- **Public Repository:** https://github.com/Debu130/ZCAE (`PUBLIC`)
- **Direct Download:** https://github.com/Debu130/ZCAE/raw/main/releases/ZCAE.apk

---

## Honest Status Matrix

### 1. Implemented and Verified (in this VM)
- Native Android `ChatGptNativePlugin.java`, `SiwcKeystoreVault.java`, `SiwcOidcValidator.java`, and `SiwcLoopbackServer.java` compiled cleanly into `ZCAE.apk`.
- Backend FastAPI SIWC OAuth fixes (`agent_name_hint=ZCAE`, callback-issued `client_id` exchange, reauth hints) — **`127 passed`**, `ruff` clean, live `POST /api/oauth/chatgpt/start` verified against `auth.openai.com`.
- WhatsApp Sidecar — **`ALL SIDECAR CHECKS PASSED`** (6/6).
- Frontend typecheck, 23-chunk code-split Vite build, Capacitor sync, and Gradle `assembleDebug` (`BUILD SUCCESSFUL in 27s`).
- Security & hygiene scans: zero logs, zero WebView logins, zero internal scraping, zero secrets committed, zero dead stub buttons.

### 2. Implemented, Awaiting Real Physical Android Device Testing
*(This VM is a headless Linux environment with no physical Android phone and no eligible ChatGPT Plus/Pro credentials — live interactive consent is never faked.)*
- Fresh APK installation & `urn:uuid:` `ext_agent_host_id` persistence across restarts.
- Live Chrome Custom Tabs sign-in & consent with a real ChatGPT Plus/Pro account.
- Live return via `127.0.0.1:<port>/auth/callback` on device.
- Live Responses API streaming reply (`store: false`) and model discovery (`GET /v1/models`).
- Live token refresh, disconnect revocation, reconnect, and denied/revoked/429 handling on device.

### 3. Awaiting OpenAI Eligibility or Approval
- **Account eligibility:** Live plan-backed inference requires an eligible **ChatGPT Plus or Pro** (or supported paid) account. Free accounts are ineligible per OpenAI policy.
- **Commercial multi-tenant SaaS / registered public client ID with verified HTTPS App Link:** Requires owning an HTTPS domain serving `/.well-known/assetlinks.json` and OpenAI approval via https://openai.com/form/sign-in-with-chatgpt-interest/.

### 4. Explicitly Unsupported / Prohibited
- Embedded WebView consumer `chatgpt.com` login, password capture, cookie/session extraction, or `chatgpt.com/backend-api/*` scraping.
- Silent fallback to paid API-key billing.
- Accessing user's consumer ChatGPT conversation history or saved memories (not granted by SIWC scopes).
