# FIRST_REAUDIT_REPORT.md — ZCAE v1.6.0 (Pass 1)

## Scope
OAuth correctness, Android callback handling, token security, Responses API compliance, existing backend/sidecar/frontend regression, and APK compilation.

## Results
| Area | Check | Status |
| --- | --- | --- |
| **Native Java Security** | `grep` scan for `Log.`, `System.out`, `chatgpt.com/backend-api`, `WebView.loadUrl` | **PASS** — `CLEAN: zero logs, zero WebView logins, zero internal scraping` |
| **OAuth Spec Compliance** | `agent_name_hint=ZCAE` on first reg, omitted on reauth; callback-issued `client_id` exchange; PKCE S256; `state` + `nonce` + RS256 JWKS validation; `urn:uuid:` `ext_agent_host_id` | **PASS** |
| **Keystore Encryption** | `AndroidKeyStore` AES-256-GCM master key + fresh 12-byte IV; zero tokens returned in `buildStatusDto()` | **PASS** |
| **Loopback Callback** | Strictly bound to `127.0.0.1:0`; HTML escaped; closes immediately after callback or timeout | **PASS** |
| **Responses API** | `POST https://api.openai.com/v1/responses` with `store: false`, `stream: true`, `chatgpt.tokens.use.direct` check, `abortChat()` | **PASS** |
| **Double Tab Prevention** | `ChatGptConnectCard.tsx` skips `openExternalUrl()` when `nativeSiwc` already launched `CustomTabsIntent` | **PASS** |
| **Backend Regression** | `.venv/bin/ruff check app tests && .venv/bin/pytest -q` | **PASS** — `127 passed, 1 warning in 8.58s` |
| **WhatsApp Sidecar** | `npm run check && npm test` | **PASS** — `ALL SIDECAR CHECKS PASSED` (6/6) |
| **APK Compilation** | `npm run typecheck && npm run build && npx cap sync android && ./gradlew assembleDebug` | **PASS** — `BUILD SUCCESSFUL in 27s` (`5.9M`, `versionCode 6`, `versionName "1.6.0"`) |
| **APK Zip Contents** | 10 DEX files, 23 split JS chunks, 15/15 launcher PNGs, 11/11 splash PNGs, brand logo, offline `pdf.worker.min` | **PASS** |
