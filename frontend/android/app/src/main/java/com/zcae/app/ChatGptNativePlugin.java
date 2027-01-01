package com.zcae.app;

import android.content.Intent;
import android.net.Uri;
import android.util.Base64;

import androidx.browser.customtabs.CustomTabsIntent;

import com.getcapacitor.JSArray;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Native Android Capacitor plugin implementing OpenAI's official open-source
 * Sign in with ChatGPT (OAuth 2.0 + PKCE S256 + Chrome Custom Tabs + Keystore + Responses API).
 *
 * ZERO tokens ever leave Java or enter WebView JavaScript.
 * ZERO embedded WebView logins, passwords, cookies, or scraping.
 * ZERO fallback to paid API-key billing.
 */
@CapacitorPlugin(name = "ChatGptNative")
public class ChatGptNativePlugin extends Plugin {
    private static final String DISCOVERY_URL = "https://auth.openai.com/.well-known/openid-configuration";
    private static final String API_BASE = "https://api.openai.com/v1";
    private static final String DYNAMIC_CLIENT_ID = "dynamic_agent_client";
    private static final String PLAN_USAGE_SCOPE = "chatgpt.tokens.use.direct";
    private static final String SIWC_SCOPES = "openid profile email offline_access resource.invoke " + PLAN_USAGE_SCOPE;
    private static final String SIWC_RESOURCE = "https://api.openai.com/v1";
    private static final String AGENT_NAME_HINT = "ZCAE";
    private static final String APPROVAL_URL = "https://openai.com/form/sign-in-with-chatgpt-interest/";

    private final ExecutorService executor = Executors.newCachedThreadPool();
    private final Object refreshLock = new Object();

    private SiwcKeystoreVault vault;
    private SiwcLoopbackServer activeLoopback;
    private volatile HttpURLConnection activeChatConn;
    private volatile boolean chatAborted = false;

    private String pendingState;
    private String pendingNonce;
    private String pendingVerifier;
    private String pendingRedirectUri;
    private String pendingAccountKey;
    private String pendingClientId;
    private JSONObject cachedDiscovery;
    private long discoveryFetchedAtMs = 0L;

    @Override
    public void load() {
        super.load();
        vault = new SiwcKeystoreVault(getContext());
    }

    private JSONObject discoverMetadata() throws Exception {
        long now = System.currentTimeMillis();
        if (cachedDiscovery != null && (now - discoveryFetchedAtMs) < 3_600_000L) {
            return cachedDiscovery;
        }
        HttpURLConnection conn = (HttpURLConnection) new URL(DISCOVERY_URL).openConnection();
        conn.setRequestMethod("GET");
        conn.setConnectTimeout(10000);
        conn.setReadTimeout(10000);
        conn.setRequestProperty("Accept", "application/json");
        int code = conn.getResponseCode();
        if (code < 200 || code >= 300) {
            throw new IllegalStateException("OpenAI discovery failed (HTTP " + code + ")");
        }
        String body = readStream(conn.getInputStream());
        conn.disconnect();
        cachedDiscovery = new JSONObject(body);
        discoveryFetchedAtMs = now;
        return cachedDiscovery;
    }

    private String readStream(InputStream is) throws Exception {
        if (is == null) return "";
        StringBuilder sb = new StringBuilder();
        try (BufferedReader br = new BufferedReader(new InputStreamReader(is, StandardCharsets.UTF_8))) {
            String line;
            while ((line = br.readLine()) != null) {
                sb.append(line);
            }
        }
        return sb.toString();
    }

    private String computeS256Challenge(String verifier) throws Exception {
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        byte[] digest = md.digest(verifier.getBytes(StandardCharsets.US_ASCII));
        return Base64.encodeToString(digest, Base64.URL_SAFE | Base64.NO_WRAP | Base64.NO_PADDING);
    }

    private boolean isEligiblePlan(String planType) {
        if (planType == null || planType.isEmpty()) return false;
        String p = planType.trim().toLowerCase();
        return p.equals("plus") || p.equals("pro") || p.equals("go")
                || p.equals("business") || p.equals("team") || p.equals("enterprise");
    }

    /** Build a token-free status DTO safe for returning to WebView JavaScript. */
    private JSObject buildStatusDto(String accountKey) {
        JSONObject acct = vault.loadAccount(accountKey);
        String state = acct.optString("state", "not_connected");
        String planType = acct.isNull("plan_type") ? null : acct.optString("plan_type", null);
        boolean hasScope = acct.optBoolean("has_plan_usage_scope", false);
        long expiresAt = acct.optLong("expires_at", 0L);

        if ("connected".equals(state) && expiresAt > 0 && expiresAt < System.currentTimeMillis()) {
            state = "expired";
        }

        JSObject dto = new JSObject();
        dto.put("state", state);
        dto.put("provider", "chatgpt");
        dto.put("configured", true);
        dto.put("mode", "native_android_siwc");
        dto.put("ext_agent_host_id", vault.getOrCreateHostId());
        dto.put("active_account_key", accountKey);
        dto.put("account_email", acct.isNull("account_email") ? null : acct.optString("account_email", null));
        dto.put("plan_type", planType);
        dto.put("eligible", planType == null ? null : ("free".equalsIgnoreCase(planType) ? Boolean.FALSE : Boolean.valueOf(isEligiblePlan(planType))));
        dto.put("has_plan_usage_scope", hasScope);
        dto.put("expires_at", expiresAt > 0 ? new java.text.SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", java.util.Locale.US).format(new java.util.Date(expiresAt)) : null);
        dto.put("last_error", acct.isNull("last_error") ? null : acct.optString("last_error", null));
        dto.put("last_verified_at", acct.isNull("last_verified_at") ? null : acct.optString("last_verified_at", null));
        dto.put("requires_approval", false);
        dto.put("approval_url", APPROVAL_URL);
        dto.put("callback_url", activeLoopback != null ? activeLoopback.getCallbackUrl() : null);

        if ("free".equalsIgnoreCase(planType)) {
            dto.put("eligibility_note", "ChatGPT Free accounts are ineligible for plan-backed API requests. Upgrade to Plus or Pro. ZCAE never falls back to paid API billing.");
        } else {
            dto.put("eligibility_note", "Native Android Sign in with ChatGPT (Chrome Custom Tabs + Keystore + loopback callback). Eligible plans: ChatGPT Plus & Pro. No API key required.");
        }

        JSArray scopes = new JSArray();
        JSONArray storedScopes = acct.optJSONArray("granted_scopes");
        if (storedScopes != null) {
            for (int i = 0; i < storedScopes.length(); i++) {
                scopes.put(storedScopes.optString(i));
            }
        }
        dto.put("granted_scopes", scopes);

        // Safe account list (never includes tokens!)
        JSArray accountsArr = new JSArray();
        List<String> keys = vault.listAccountKeys();
        for (String k : keys) {
            JSONObject a = vault.loadAccount(k);
            JSObject entry = new JSObject();
            entry.put("account_key", k);
            entry.put("account_email", a.optString("account_email", "ChatGPT account"));
            entry.put("plan_type", a.isNull("plan_type") ? null : a.optString("plan_type", null));
            entry.put("state", a.optString("state", "not_connected"));
            accountsArr.put(entry);
        }
        dto.put("accounts", accountsArr);
        return dto;
    }

    private void emitStatus(String accountKey) {
        notifyListeners("oauthStateChanged", buildStatusDto(accountKey));
    }

    private void bringAppToFront() {
        try {
            Intent intent = new Intent(getContext(), MainActivity.class);
            intent.addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT | Intent.FLAG_ACTIVITY_SINGLE_TOP);
            getContext().startActivity(intent);
        } catch (Exception ignored) {
            // ignore
        }
    }

    @PluginMethod
    public void getStatus(PluginCall call) {
        call.resolve(buildStatusDto(vault.getActiveAccountKey()));
    }

    @PluginMethod
    public void getHostId(PluginCall call) {
        JSObject res = new JSObject();
        res.put("ext_agent_host_id", vault.getOrCreateHostId());
        call.resolve(res);
    }

    @PluginMethod
    public void cancelAuthorization(PluginCall call) {
        if (activeLoopback != null) {
            activeLoopback.stop();
            activeLoopback = null;
        }
        pendingState = null;
        pendingNonce = null;
        pendingVerifier = null;
        pendingRedirectUri = null;
        pendingAccountKey = null;
        pendingClientId = null;
        vault.clearPendingAuth();
        call.resolve(buildStatusDto(vault.getActiveAccountKey()));
    }

    @PluginMethod
    public void startAuthorization(PluginCall call) {
        executor.execute(() -> {
            try {
                boolean forceNew = Boolean.TRUE.equals(call.getBoolean("forceNewAccount", false));
                String reqKey = call.getString("accountKey");
                String accountKey = forceNew
                        ? ("acct_" + System.currentTimeMillis())
                        : (reqKey != null && !reqKey.isEmpty() ? reqKey : vault.getActiveAccountKey());

                JSONObject existing = vault.loadAccount(accountKey);
                String savedClientId = existing.optString("issued_client_id", "");
                String clientId = (!forceNew && !savedClientId.isEmpty()) ? savedClientId : DYNAMIC_CLIENT_ID;
                String hostId = vault.getOrCreateHostId();

                if (activeLoopback != null) {
                    activeLoopback.stop();
                }
                activeLoopback = new SiwcLoopbackServer();
                activeLoopback.start();
                String redirectUri = activeLoopback.getCallbackUrl();

                JSONObject discovery = discoverMetadata();
                String authEndpoint = discovery.getString("authorization_endpoint");

                pendingState = vault.randomBase64Url(32);
                pendingNonce = vault.randomBase64Url(24);
                pendingVerifier = vault.randomBase64Url(48);
                pendingRedirectUri = redirectUri;
                pendingAccountKey = accountKey;
                pendingClientId = clientId;

                JSONObject pendingTx = new JSONObject();
                pendingTx.put("state", pendingState);
                pendingTx.put("nonce", pendingNonce);
                pendingTx.put("verifier", pendingVerifier);
                pendingTx.put("redirect_uri", pendingRedirectUri);
                pendingTx.put("account_key", pendingAccountKey);
                pendingTx.put("client_id", pendingClientId);
                vault.savePendingAuth(pendingTx);

                String challenge = computeS256Challenge(pendingVerifier);

                Uri.Builder ub = Uri.parse(authEndpoint).buildUpon()
                        .appendQueryParameter("response_type", "code")
                        .appendQueryParameter("client_id", clientId)
                        .appendQueryParameter("redirect_uri", redirectUri)
                        .appendQueryParameter("scope", SIWC_SCOPES)
                        .appendQueryParameter("resource", SIWC_RESOURCE)
                        .appendQueryParameter("state", pendingState)
                        .appendQueryParameter("nonce", pendingNonce)
                        .appendQueryParameter("code_challenge", challenge)
                        .appendQueryParameter("code_challenge_method", "S256")
                        .appendQueryParameter("ext_agent_host_id", hostId);

                if (DYNAMIC_CLIENT_ID.equals(clientId)) {
                    // First-time dynamic registration requires agent_name_hint
                    ub.appendQueryParameter("agent_name_hint", AGENT_NAME_HINT);
                } else {
                    // Reauthorization omits agent_name_hint and passes retained hints
                    String idTokenHint = existing.optString("id_token", "");
                    if (!idTokenHint.isEmpty()) {
                        ub.appendQueryParameter("id_token_hint", idTokenHint);
                    }
                    String loginHint = existing.optString("account_email", "");
                    if (!loginHint.isEmpty()) {
                        ub.appendQueryParameter("login_hint", loginHint);
                    }
                }

                String authUrl = ub.build().toString();

                existing.put("state", "authorization_required");
                existing.put("last_error", JSONObject.NULL);
                vault.saveAccount(accountKey, existing);

                activeLoopback.listenAsync(new SiwcLoopbackServer.CallbackListener() {
                    @Override
                    public void onCallback(String code, String state, String issuedClientId, String error, String errorDescription) {
                        executor.execute(() -> handleOAuthCallback(code, state, issuedClientId, error, errorDescription));
                    }

                    @Override
                    public void onTimeoutOrError(String message) {
                        try {
                            JSONObject a = vault.loadAccount(pendingAccountKey);
                            a.put("state", "connection_failed");
                            a.put("last_error", message);
                            vault.saveAccount(pendingAccountKey, a);
                            emitStatus(pendingAccountKey);
                        } catch (Exception ignored) {
                            // ignore
                        }
                    }
                });

                // Open official Chrome Custom Tabs (NEVER embedded WebView!)
                Uri parsedAuth = Uri.parse(authUrl);
                getActivity().runOnUiThread(() -> {
                    try {
                        CustomTabsIntent customTabsIntent = new CustomTabsIntent.Builder()
                                .setShowTitle(true)
                                .build();
                        customTabsIntent.launchUrl(getContext(), parsedAuth);
                    } catch (Exception e) {
                        // Fallback to Android system browser if Custom Tabs unavailable
                        Intent viewIntent = new Intent(Intent.ACTION_VIEW, parsedAuth);
                        getContext().startActivity(viewIntent);
                    }
                });

                JSObject res = buildStatusDto(accountKey);
                res.put("authorization_url", authUrl);
                res.put("callback_url", redirectUri);
                call.resolve(res);
            } catch (Exception e) {
                call.reject("Failed to start ChatGPT authorization: " + e.getMessage());
            }
        });
    }

    private void handleOAuthCallback(String code, String state, String callbackClientId, String error, String errorDescription) {
        if (pendingState == null || pendingVerifier == null || pendingRedirectUri == null) {
            JSONObject savedTx = vault.loadPendingAuth();
            if (savedTx != null) {
                if (pendingState == null) pendingState = savedTx.optString("state", null);
                if (pendingNonce == null) pendingNonce = savedTx.optString("nonce", null);
                if (pendingVerifier == null) pendingVerifier = savedTx.optString("verifier", null);
                if (pendingRedirectUri == null) pendingRedirectUri = savedTx.optString("redirect_uri", null);
                if (pendingAccountKey == null) pendingAccountKey = savedTx.optString("account_key", null);
                if (pendingClientId == null) pendingClientId = savedTx.optString("client_id", null);
            }
        }
        String acctKey = pendingAccountKey != null ? pendingAccountKey : vault.getActiveAccountKey();
        try {
            JSONObject acct = vault.loadAccount(acctKey);

            if (pendingState == null || state == null || !MessageDigest.isEqual(
                    pendingState.getBytes(StandardCharsets.UTF_8),
                    state.getBytes(StandardCharsets.UTF_8)
            )) {
                acct.put("state", "connection_failed");
                acct.put("last_error", "OAuth state verification failed (CSRF protection).");
                vault.saveAccount(acctKey, acct);
                emitStatus(acctKey);
                bringAppToFront();
                return;
            }

            if (error != null && !error.isEmpty()) {
                String msg = (errorDescription != null && !errorDescription.isEmpty()) ? errorDescription : error;
                acct.put("state", "connection_failed");
                acct.put("last_error", "Authorization denied: " + msg);
                acct.put("has_plan_usage_scope", false);
                vault.saveAccount(acctKey, acct);
                emitStatus(acctKey);
                bringAppToFront();
                return;
            }

            if (code == null || code.isEmpty()) {
                acct.put("state", "connection_failed");
                acct.put("last_error", "Callback did not include an authorization code.");
                vault.saveAccount(acctKey, acct);
                emitStatus(acctKey);
                bringAppToFront();
                return;
            }

            // Use callback-issued client_id for token exchange (never dynamic_agent_client if OpenAI issued one)
            String exchangeClientId = (callbackClientId != null && !callbackClientId.trim().isEmpty())
                    ? callbackClientId.trim()
                    : pendingClientId;

            JSONObject discovery = discoverMetadata();
            String tokenEndpoint = discovery.getString("token_endpoint");
            String jwksUri = discovery.optString("jwks_uri", "https://auth.openai.com/.well-known/jwks.json");
            String issuer = discovery.optString("issuer", "https://auth.openai.com");

            // OpenAI open-source SIWC requires repeating resource=https://api.openai.com/v1 on every token request
            String form = "grant_type=authorization_code"
                    + "&code=" + URLEncoder.encode(code, "UTF-8")
                    + "&redirect_uri=" + URLEncoder.encode(pendingRedirectUri, "UTF-8")
                    + "&client_id=" + URLEncoder.encode(exchangeClientId, "UTF-8")
                    + "&code_verifier=" + URLEncoder.encode(pendingVerifier, "UTF-8")
                    + "&resource=" + URLEncoder.encode(SIWC_RESOURCE, "UTF-8");

            HttpURLConnection conn = (HttpURLConnection) new URL(tokenEndpoint).openConnection();
            conn.setRequestMethod("POST");
            conn.setConnectTimeout(15000);
            conn.setReadTimeout(15000);
            conn.setDoOutput(true);
            conn.setRequestProperty("Content-Type", "application/x-www-form-urlencoded");
            conn.setRequestProperty("Accept", "application/json");
            try (OutputStream os = conn.getOutputStream()) {
                os.write(form.getBytes(StandardCharsets.UTF_8));
            }

            int statusCode = conn.getResponseCode();
            String respBody = readStream(statusCode >= 200 && statusCode < 300 ? conn.getInputStream() : conn.getErrorStream());
            conn.disconnect();

            if (statusCode < 200 || statusCode >= 300) {
                acct.put("state", "connection_failed");
                acct.put("last_error", "Token exchange failed (HTTP " + statusCode + "): " + respBody.substring(0, Math.min(200, respBody.length())));
                vault.saveAccount(acctKey, acct);
                emitStatus(acctKey);
                bringAppToFront();
                return;
            }

            JSONObject tokenData = new JSONObject(respBody);
            String accessToken = tokenData.optString("access_token", "");
            String refreshToken = tokenData.optString("refresh_token", "");
            String idToken = tokenData.optString("id_token", "");
            long expiresInSec = tokenData.optLong("expires_in", 3600L);
            String scopeStr = tokenData.optString("scope", "");
            String finalClientId = tokenData.optString("client_id", exchangeClientId);

            // Validate OIDC ID token signature (RS256 JWKS), issuer, audience, expiry & nonce
            JSONObject idClaims = null;
            if (!idToken.isEmpty()) {
                idClaims = SiwcOidcValidator.validateIdToken(idToken, jwksUri, issuer, finalClientId, pendingNonce);
            }

            JSONArray scopesArr = new JSONArray();
            boolean hasPlanScope = false;
            for (String s : scopeStr.split("\\s+")) {
                if (!s.isEmpty()) {
                    scopesArr.put(s);
                    if (PLAN_USAGE_SCOPE.equals(s)) hasPlanScope = true;
                }
            }

            String email = idClaims != null ? idClaims.optString("email", null) : null;
            String sub = idClaims != null ? idClaims.optString("sub", null) : null;
            String planType = null;
            if (idClaims != null) {
                JSONObject authNs = idClaims.optJSONObject("https://api.openai.com/auth");
                if (authNs != null) {
                    planType = authNs.optString("chatgpt_plan_type", authNs.optString("plan_type", null));
                }
                if (planType == null) planType = idClaims.optString("plan_type", null);
            }

            acct.put("issued_client_id", finalClientId);
            acct.put("access_token", accessToken);
            if (!refreshToken.isEmpty()) acct.put("refresh_token", refreshToken);
            if (!idToken.isEmpty()) acct.put("id_token", idToken);
            acct.put("expires_at", System.currentTimeMillis() + (expiresInSec * 1000L));
            acct.put("granted_scopes", scopesArr);
            acct.put("has_plan_usage_scope", hasPlanScope);
            if (email != null) acct.put("account_email", email);
            if (sub != null) acct.put("account_sub", sub);
            if (planType != null) acct.put("plan_type", planType.toLowerCase());
            acct.put("state", "connected");
            acct.put("last_error", JSONObject.NULL);
            acct.put("last_verified_at", new java.text.SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", java.util.Locale.US).format(new java.util.Date()));

            vault.saveAccount(acctKey, acct);
        } catch (Exception e) {
            try {
                JSONObject acct = vault.loadAccount(acctKey);
                acct.put("state", "connection_failed");
                acct.put("last_error", e.getMessage() != null ? e.getMessage() : "OAuth callback failed");
                vault.saveAccount(acctKey, acct);
            } catch (Exception ignored) {
                // ignore
            }
        } finally {
            pendingState = null;
            pendingNonce = null;
            pendingVerifier = null;
            pendingRedirectUri = null;
            pendingAccountKey = null;
            pendingClientId = null;
            vault.clearPendingAuth();
            emitStatus(acctKey);
            bringAppToFront();
        }
    }

    private String getValidAccessToken(String accountKey, boolean forceRefresh) throws Exception {
        synchronized (refreshLock) {
            JSONObject acct = vault.loadAccount(accountKey);
            String accessToken = acct.optString("access_token", "");
            long expiresAt = acct.optLong("expires_at", 0L);
            boolean expired = expiresAt > 0 && (System.currentTimeMillis() + 60_000L) >= expiresAt;

            if (!forceRefresh && !accessToken.isEmpty() && !expired) {
                return accessToken;
            }

            String refreshToken = acct.optString("refresh_token", "");
            String clientId = acct.optString("issued_client_id", DYNAMIC_CLIENT_ID);
            if (refreshToken.isEmpty()) {
                acct.put("state", "expired");
                vault.saveAccount(accountKey, acct);
                throw new IllegalStateException("Session expired. Please reconnect your ChatGPT account.");
            }

            JSONObject discovery = discoverMetadata();
            String tokenEndpoint = discovery.getString("token_endpoint");
            String form = "grant_type=refresh_token"
                    + "&refresh_token=" + URLEncoder.encode(refreshToken, "UTF-8")
                    + "&client_id=" + URLEncoder.encode(clientId, "UTF-8")
                    + "&resource=" + URLEncoder.encode(SIWC_RESOURCE, "UTF-8");

            HttpURLConnection conn = (HttpURLConnection) new URL(tokenEndpoint).openConnection();
            conn.setRequestMethod("POST");
            conn.setConnectTimeout(15000);
            conn.setReadTimeout(15000);
            conn.setDoOutput(true);
            conn.setRequestProperty("Content-Type", "application/x-www-form-urlencoded");
            conn.setRequestProperty("Accept", "application/json");
            try (OutputStream os = conn.getOutputStream()) {
                os.write(form.getBytes(StandardCharsets.UTF_8));
            }
            int code = conn.getResponseCode();
            String body = readStream(code >= 200 && code < 300 ? conn.getInputStream() : conn.getErrorStream());
            conn.disconnect();

            if (code < 200 || code >= 300) {
                acct.put("state", "expired");
                acct.put("last_error", "Token refresh failed (HTTP " + code + "). Please reconnect.");
                vault.saveAccount(accountKey, acct);
                throw new IllegalStateException("ChatGPT session expired. Please reconnect.");
            }

            JSONObject td = new JSONObject(body);
            String newAccess = td.getString("access_token");
            String newRefresh = td.optString("refresh_token", refreshToken);
            String newId = td.optString("id_token", "");
            long expiresIn = td.optLong("expires_in", 3600L);

            acct.put("access_token", newAccess);
            acct.put("refresh_token", newRefresh);
            if (!newId.isEmpty()) acct.put("id_token", newId);
            acct.put("expires_at", System.currentTimeMillis() + (expiresIn * 1000L));
            acct.put("state", "connected");
            acct.put("last_error", JSONObject.NULL);
            vault.saveAccount(accountKey, acct);
            return newAccess;
        }
    }

    @PluginMethod
    public void refreshSession(PluginCall call) {
        executor.execute(() -> {
            String key = vault.getActiveAccountKey();
            try {
                getValidAccessToken(key, true);
                emitStatus(key);
                call.resolve(buildStatusDto(key));
            } catch (Exception e) {
                emitStatus(key);
                call.reject(e.getMessage());
            }
        });
    }

    @PluginMethod
    public void verifyConnection(PluginCall call) {
        executor.execute(() -> {
            String key = vault.getActiveAccountKey();
            try {
                String token = getValidAccessToken(key, false);
                HttpURLConnection conn = (HttpURLConnection) new URL(API_BASE + "/models").openConnection();
                conn.setRequestMethod("GET");
                conn.setConnectTimeout(12000);
                conn.setReadTimeout(12000);
                conn.setRequestProperty("Authorization", "Bearer " + token);
                conn.setRequestProperty("Accept", "application/json");
                int code = conn.getResponseCode();
                String body = readStream(code >= 200 && code < 300 ? conn.getInputStream() : conn.getErrorStream());
                conn.disconnect();

                if (code < 200 || code >= 300) {
                    JSObject res = new JSObject();
                    res.put("ok", false);
                    res.put("models", new JSArray());
                    res.put("status", buildStatusDto(key));
                    res.put("error", "OpenAI returned HTTP " + code);
                    call.resolve(res);
                    return;
                }

                JSONObject obj = new JSONObject(body);
                JSONArray data = obj.optJSONArray("data");
                JSArray models = new JSArray();
                if (data != null) {
                    for (int i = 0; i < data.length(); i++) {
                        models.put(data.getJSONObject(i).optString("id"));
                    }
                }
                JSONObject acct = vault.loadAccount(key);
                acct.put("last_verified_at", new java.text.SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", java.util.Locale.US).format(new java.util.Date()));
                vault.saveAccount(key, acct);

                JSObject res = new JSObject();
                res.put("ok", true);
                res.put("models", models);
                res.put("status", buildStatusDto(key));
                call.resolve(res);
            } catch (Exception e) {
                JSObject res = new JSObject();
                res.put("ok", false);
                res.put("models", new JSArray());
                res.put("status", buildStatusDto(key));
                res.put("error", e.getMessage());
                call.resolve(res);
            }
        });
    }

    @PluginMethod
    public void sendChat(PluginCall call) {
        executor.execute(() -> {
            chatAborted = false;
            String key = vault.getActiveAccountKey();
            try {
                JSONObject acct = vault.loadAccount(key);
                if (!acct.optBoolean("has_plan_usage_scope", false)) {
                    call.reject("Plan usage permission (chatgpt.tokens.use.direct) is not granted. Reconnect and approve plan usage.");
                    return;
                }
                String plan = acct.optString("plan_type", "");
                if ("free".equalsIgnoreCase(plan)) {
                    call.reject("ChatGPT Free accounts are ineligible for plan-backed requests. Upgrade to Plus or Pro.");
                    return;
                }

                String token = getValidAccessToken(key, false);
                String model = call.getString("model", "gpt-5");
                String systemPrompt = call.getString("systemPrompt", "You are ZCAE, a helpful, concise executive AI assistant.");
                JSArray messagesArr = call.getArray("messages");

                JSONArray inputItems = new JSONArray();
                if (messagesArr != null) {
                    for (int i = 0; i < messagesArr.length(); i++) {
                        JSONObject m = messagesArr.getJSONObject(i);
                        String role = m.optString("role", "user");
                        String content = m.optString("content", "");
                        if (content.isEmpty()) continue;
                        JSONObject item = new JSONObject();
                        item.put("role", role);
                        JSONArray contentArr = new JSONArray();
                        JSONObject part = new JSONObject();
                        part.put("type", "assistant".equals(role) ? "output_text" : "input_text");
                        part.put("text", content);
                        contentArr.put(part);
                        item.put("content", contentArr);
                        inputItems.put(item);
                    }
                }

                JSONObject payload = new JSONObject();
                payload.put("model", model);
                payload.put("instructions", systemPrompt);
                payload.put("input", inputItems);
                payload.put("store", false); // Required by OpenAI open-source plan-usage terms
                payload.put("stream", true);

                HttpURLConnection conn = (HttpURLConnection) new URL(API_BASE + "/responses").openConnection();
                activeChatConn = conn;
                conn.setRequestMethod("POST");
                conn.setConnectTimeout(15000);
                conn.setReadTimeout(60000);
                conn.setDoOutput(true);
                conn.setRequestProperty("Authorization", "Bearer " + token);
                conn.setRequestProperty("Content-Type", "application/json");
                conn.setRequestProperty("Accept", "text/event-stream");
                try (OutputStream os = conn.getOutputStream()) {
                    os.write(payload.toString().getBytes(StandardCharsets.UTF_8));
                }

                int code = conn.getResponseCode();
                if (code < 200 || code >= 300) {
                    String errBody = readStream(conn.getErrorStream());
                    if (code == 401) {
                        acct.put("state", "expired");
                        vault.saveAccount(key, acct);
                        emitStatus(key);
                        call.reject("ChatGPT session expired or revoked. Please reconnect.");
                    } else if (code == 403) {
                        call.reject("ChatGPT plan access denied (403). Check plan eligibility & ChatGPT app usage limits. ZCAE never falls back to paid API billing.");
                    } else if (code == 429) {
                        call.reject("ChatGPT plan usage limit reached (429). Try again later or switch provider.");
                    } else if (code == 503) {
                        call.reject("ChatGPT direct routing temporarily unavailable (503). Please retry shortly.");
                    } else {
                        call.reject("OpenAI Responses API error (HTTP " + code + "): " + errBody.substring(0, Math.min(200, errBody.length())));
                    }
                    return;
                }

                StringBuilder fullText = new StringBuilder();
                try (BufferedReader br = new BufferedReader(new InputStreamReader(conn.getInputStream(), StandardCharsets.UTF_8))) {
                    String line;
                    while (!chatAborted && (line = br.readLine()) != null) {
                        if (!line.startsWith("data:")) continue;
                        String dataStr = line.substring(5).trim();
                        if (dataStr.isEmpty() || "[DONE]".equals(dataStr)) continue;
                        try {
                            JSONObject evt = new JSONObject(dataStr);
                            String type = evt.optString("type", "");
                            if ("response.output_text.delta".equals(type)) {
                                String delta = evt.optString("delta", "");
                                if (!delta.isEmpty()) {
                                    fullText.append(delta);
                                    JSObject d = new JSObject();
                                    d.put("text", delta);
                                    notifyListeners("chatDelta", d);
                                }
                            } else if ("response.failed".equals(type) || "error".equals(type)) {
                                JSONObject errObj = evt.optJSONObject("error");
                                if (errObj == null && evt.optJSONObject("response") != null) {
                                    errObj = evt.optJSONObject("response").optJSONObject("error");
                                }
                                String msg = errObj != null
                                        ? errObj.optString("message", "OpenAI Responses API stream failed.")
                                        : evt.optString("message", "OpenAI Responses API stream failed.");
                                call.reject(msg);
                                return;
                            }
                        } catch (Exception ignored) {
                            // skip non-JSON keepalive
                        }
                    }
                }

                JSObject res = new JSObject();
                res.put("text", fullText.toString());
                res.put("model", model);
                res.put("provider", "chatgpt_oauth");
                call.resolve(res);
            } catch (Exception e) {
                if (chatAborted) {
                    call.reject("ABORTED");
                } else {
                    call.reject(e.getMessage() != null ? e.getMessage() : "Chat request failed");
                }
            } finally {
                if (activeChatConn != null) {
                    try {
                        activeChatConn.disconnect();
                    } catch (Exception ignored) {
                        // ignore
                    }
                    activeChatConn = null;
                }
            }
        });
    }

    @PluginMethod
    public void abortChat(PluginCall call) {
        chatAborted = true;
        if (activeChatConn != null) {
            try {
                activeChatConn.disconnect();
            } catch (Exception ignored) {
                // ignore
            }
        }
        call.resolve();
    }

    @PluginMethod
    public void switchAccount(PluginCall call) {
        String key = call.getString("accountKey");
        if (key == null || key.isEmpty()) {
            call.reject("accountKey is required");
            return;
        }
        vault.setActiveAccountKey(key);
        emitStatus(key);
        call.resolve(buildStatusDto(key));
    }

    @PluginMethod
    public void disconnect(PluginCall call) {
        executor.execute(() -> {
            String reqKey = call.getString("accountKey");
            String key = (reqKey != null && !reqKey.isEmpty()) ? reqKey : vault.getActiveAccountKey();
            try {
                JSONObject acct = vault.loadAccount(key);
                String refresh = acct.optString("refresh_token", "");
                String clientId = acct.optString("issued_client_id", DYNAMIC_CLIENT_ID);
                if (!refresh.isEmpty()) {
                    try {
                        JSONObject discovery = discoverMetadata();
                        String revokeUrl = discovery.optString("revocation_endpoint", "");
                        if (!revokeUrl.isEmpty()) {
                            String form = "token=" + URLEncoder.encode(refresh, "UTF-8")
                                    + "&token_type_hint=refresh_token"
                                    + "&client_id=" + URLEncoder.encode(clientId, "UTF-8");
                            HttpURLConnection conn = (HttpURLConnection) new URL(revokeUrl).openConnection();
                            conn.setRequestMethod("POST");
                            conn.setConnectTimeout(8000);
                            conn.setReadTimeout(8000);
                            conn.setDoOutput(true);
                            conn.setRequestProperty("Content-Type", "application/x-www-form-urlencoded");
                            try (OutputStream os = conn.getOutputStream()) {
                                os.write(form.getBytes(StandardCharsets.UTF_8));
                            }
                            conn.getResponseCode();
                            conn.disconnect();
                        }
                    } catch (Exception ignored) {
                        // Best-effort revocation
                    }
                }
            } finally {
                vault.clearTokensKeepRegistration(key);
                emitStatus(key);
                call.resolve(buildStatusDto(key));
            }
        });
    }
}
