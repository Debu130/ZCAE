package com.zcae.app;

import android.util.Base64;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.math.BigInteger;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.KeyFactory;
import java.security.MessageDigest;
import java.security.PublicKey;
import java.security.Signature;
import java.security.spec.RSAPublicKeySpec;

/**
 * OpenID Connect ID token validator for OpenAI Sign in with ChatGPT.
 * Verifies RS256 signature against OpenAI JWKS, issuer, audience, expiration, and nonce.
 */
public class SiwcOidcValidator {
    private static JSONArray cachedJwks = null;
    private static long cachedAtMs = 0L;
    private static final long JWKS_TTL_MS = 60L * 60L * 1000L; // 1 hour

    public static JSONObject decodePayload(String jwt) throws Exception {
        if (jwt == null) throw new IllegalArgumentException("Missing JWT");
        String[] parts = jwt.split("\\.");
        if (parts.length < 2) throw new IllegalArgumentException("Malformed JWT");
        byte[] raw = Base64.decode(parts[1], Base64.URL_SAFE | Base64.NO_WRAP | Base64.NO_PADDING);
        return new JSONObject(new String(raw, StandardCharsets.UTF_8));
    }

    private static JSONObject decodeHeader(String jwt) throws Exception {
        String[] parts = jwt.split("\\.");
        if (parts.length < 2) throw new IllegalArgumentException("Malformed JWT");
        byte[] raw = Base64.decode(parts[0], Base64.URL_SAFE | Base64.NO_WRAP | Base64.NO_PADDING);
        return new JSONObject(new String(raw, StandardCharsets.UTF_8));
    }

    private static synchronized JSONArray fetchJwks(String jwksUri, boolean forceRefresh) throws Exception {
        long now = System.currentTimeMillis();
        if (!forceRefresh && cachedJwks != null && (now - cachedAtMs) < JWKS_TTL_MS) {
            return cachedJwks;
        }
        HttpURLConnection conn = (HttpURLConnection) new URL(jwksUri).openConnection();
        conn.setRequestMethod("GET");
        conn.setConnectTimeout(10000);
        conn.setReadTimeout(10000);
        conn.setRequestProperty("Accept", "application/json");
        int code = conn.getResponseCode();
        if (code < 200 || code >= 300) {
            throw new IllegalStateException("Failed to fetch OpenAI JWKS (HTTP " + code + ")");
        }
        StringBuilder sb = new StringBuilder();
        try (BufferedReader br = new BufferedReader(new InputStreamReader(conn.getInputStream(), StandardCharsets.UTF_8))) {
            String line;
            while ((line = br.readLine()) != null) sb.append(line);
        } finally {
            conn.disconnect();
        }
        JSONObject obj = new JSONObject(sb.toString());
        cachedJwks = obj.getJSONArray("keys");
        cachedAtMs = now;
        return cachedJwks;
    }

    private static PublicKey buildRsaPublicKey(JSONObject jwk) throws Exception {
        byte[] nBytes = Base64.decode(jwk.getString("n"), Base64.URL_SAFE | Base64.NO_WRAP | Base64.NO_PADDING);
        byte[] eBytes = Base64.decode(jwk.getString("e"), Base64.URL_SAFE | Base64.NO_WRAP | Base64.NO_PADDING);
        BigInteger n = new BigInteger(1, nBytes);
        BigInteger e = new BigInteger(1, eBytes);
        return KeyFactory.getInstance("RSA").generatePublic(new RSAPublicKeySpec(n, e));
    }

    private static boolean verifyRs256(String jwt, String jwksUri) throws Exception {
        String[] parts = jwt.split("\\.");
        if (parts.length != 3) return false;
        JSONObject header = decodeHeader(jwt);
        String alg = header.optString("alg", "");
        String kid = header.optString("kid", "");
        if (!"RS256".equals(alg)) {
            throw new SecurityException("Unsupported ID token signing algorithm: " + alg);
        }

        byte[] signedContent = (parts[0] + "." + parts[1]).getBytes(StandardCharsets.US_ASCII);
        byte[] sigBytes = Base64.decode(parts[2], Base64.URL_SAFE | Base64.NO_WRAP | Base64.NO_PADDING);

        for (int attempt = 0; attempt < 2; attempt++) {
            JSONArray keys = fetchJwks(jwksUri, attempt == 1);
            for (int i = 0; i < keys.length(); i++) {
                JSONObject jwk = keys.getJSONObject(i);
                if (!"RSA".equals(jwk.optString("kty", ""))) continue;
                if (!kid.isEmpty() && !kid.equals(jwk.optString("kid", ""))) continue;
                PublicKey pub = buildRsaPublicKey(jwk);
                Signature verifier = Signature.getInstance("SHA256withRSA");
                verifier.initVerify(pub);
                verifier.update(signedContent);
                if (verifier.verify(sigBytes)) {
                    return true;
                }
            }
        }
        return false;
    }

    /**
     * Validate signature, issuer, audience, expiry, and nonce on the OIDC ID token.
     * Returns decoded claims if valid; throws SecurityException otherwise.
     */
    public static JSONObject validateIdToken(
            String idToken,
            String jwksUri,
            String expectedIssuer,
            String expectedClientId,
            String expectedNonce
    ) throws Exception {
        if (!verifyRs256(idToken, jwksUri)) {
            throw new SecurityException("ID token RS256 signature verification failed.");
        }
        JSONObject claims = decodePayload(idToken);

        String iss = claims.optString("iss", "").replaceAll("/+$", "");
        String expIss = expectedIssuer.replaceAll("/+$", "");
        if (!iss.equals(expIss)) {
            throw new SecurityException("ID token issuer mismatch.");
        }

        // aud may be string or array
        boolean audOk = false;
        Object audObj = claims.opt("aud");
        if (audObj instanceof String) {
            audOk = expectedClientId.equals(audObj);
        } else if (audObj instanceof JSONArray) {
            JSONArray arr = (JSONArray) audObj;
            for (int i = 0; i < arr.length(); i++) {
                if (expectedClientId.equals(arr.optString(i))) {
                    audOk = true;
                    break;
                }
            }
        }
        if (!audOk) {
            throw new SecurityException("ID token audience mismatch.");
        }

        long nowSec = System.currentTimeMillis() / 1000L;
        long exp = claims.optLong("exp", 0L);
        if (exp <= 0 || exp + 120L < nowSec) {
            throw new SecurityException("ID token has expired.");
        }

        if (expectedNonce != null && !expectedNonce.isEmpty()) {
            String gotNonce = claims.optString("nonce", "");
            if (!MessageDigest.isEqual(
                    expectedNonce.getBytes(StandardCharsets.UTF_8),
                    gotNonce.getBytes(StandardCharsets.UTF_8)
            )) {
                throw new SecurityException("ID token nonce mismatch.");
            }
        }

        return claims;
    }
}
