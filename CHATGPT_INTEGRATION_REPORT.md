# CHATGPT_INTEGRATION_REPORT.md — ZCAE v1.6.0 Native Android SIWC

## 1. Architecture Summary
ZCAE (`com.zcae.app`, Capacitor 9 + React 19 + Android Java + optional FastAPI Mode A backend) now implements **OpenAI's official open-source Sign in with ChatGPT (SIWC)** directly inside the Android APK **without requiring a PC, Termux, or remote token-handling server**.

### Native Android Components (`frontend/android/app/src/main/java/com/zcae/app/`)
| File | Responsibility |
| --- | --- |
| `SiwcKeystoreVault.java` | Hardware-backed `AndroidKeyStore` **AES-256-GCM** encryption (fresh 12-byte IV per write), persistent opaque `ext_agent_host_id` (`urn:uuid:<UUIDv4>`), multi-account encrypted profile storage, token wipe on disconnect preserving registration mapping. |
| `SiwcOidcValidator.java` | Fetches/caches OpenAI JWKS (`jwks_uri`), verifies **RS256** JWT signature (`SHA256withRSA`), `iss`, `aud`, `exp`, and constant-time `nonce` (`MessageDigest.isEqual`). |
| `SiwcLoopbackServer.java` | Ephemeral `ServerSocket` bound **strictly to `127.0.0.1:0`**, handles `GET /auth/callback?code=...&state=...&client_id=...`, returns clean HTML status page, auto-closes immediately or after 5-minute timeout. |
| `ChatGptNativePlugin.java` | `@CapacitorPlugin(name = "ChatGptNative")`: opens **Chrome Custom Tabs** (`androidx.browser.customtabs.CustomTabsIntent`) with system-browser fallback (never embedded WebView), PKCE S256, `agent_name_hint=ZCAE` on first registration, omits `agent_name_hint` on reauth with `id_token_hint`/`login_hint`, uses callback-issued `client_id` for token exchange, `chatgpt.tokens.use.direct` scope check, rotating refresh lock, model discovery (`GET /v1/models`), streaming `POST /v1/responses` (`store: false`, `stream: true`), abort support, account switching, and best-effort revocation on disconnect. |
| `MainActivity.java` | Registers `ChatGptNativePlugin.class`. |

### TypeScript Bridge & UI
- `frontend/src/lib/nativeChatGpt.ts` — typed Capacitor bridge returning **zero tokens** to WebView JS.
- `frontend/src/api/client.ts` — automatically routes `/oauth/chatgpt/*` and streaming `chatgpt_oauth` chat requests through `ChatGptNativePlugin` when running inside `ZCAE.apk`.
- `frontend/src/components/ai/ChatGptConnectCard.tsx` — shows live **Connect ChatGPT** flow inside `ZCAE.apk`, subscribes to `oauthStateChanged` events, prevents double-opening Chrome Custom Tabs, and keeps zero dead buttons.

### Android App Link Status
- Verified HTTPS App Link `<intent-filter android:autoVerify="true">` template is documented in `AndroidManifest.xml` (commented out because no owned HTTPS domain serving `/.well-known/assetlinks.json` is configured for this open-source APK).
- Open-source ChatGPT **plan usage** (`dynamic_agent_client` + `chatgpt.tokens.use.direct`) uses the in-app **`127.0.0.1` loopback callback** directly on the device with zero domain or external server needed.

## 2. Strict Open-Source Terms Compliance
- Every user signs in with their own ChatGPT account on their own device.
- Every request originates directly from the user's Android runtime (`127.0.0.1` loopback + direct TLS to `api.openai.com`).
- `store: false` sent on every `POST /v1/responses` request.
- Zero central server pooling, sharing, or reselling subscriptions.
- Zero passwords, cookies, scraping, or `chatgpt.com/backend-api/*` calls.
- Zero API-key prompts or silent paid API fallbacks.
