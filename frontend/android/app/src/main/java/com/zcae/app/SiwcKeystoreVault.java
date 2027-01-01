package com.zcae.app;

import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;

import org.json.JSONArray;
import org.json.JSONObject;

import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/**
 * Hardware-backed Android Keystore credential vault for ZCAE official Sign in with ChatGPT.
 *
 * Security invariants:
 * - Master AES-256-GCM key resides strictly in AndroidKeyStore (never exported).
 * - Fresh 12-byte random IV generated for every encrypted write.
 * - Tokens are NEVER exposed to WebView JavaScript or logged.
 * - ext_agent_host_id uses an opaque urn:uuid:<UUIDv4> generated once per installation.
 */
public class SiwcKeystoreVault {
    private static final String KEYSTORE_PROVIDER = "AndroidKeyStore";
    private static final String KEY_ALIAS = "zcae_siwc_aes_key_v1";
    private static final String TRANSFORMATION = "AES/GCM/NoPadding";
    private static final int GCM_IV_LEN = 12;
    private static final int GCM_TAG_BITS = 128;

    private static final String PREFS_NAME = "zcae_siwc_vault_v1";
    private static final String KEY_HOST_ID = "ext_agent_host_id_enc";
    private static final String KEY_ACTIVE_ACCOUNT = "active_account_key";
    private static final String KEY_ACCOUNTS_INDEX = "accounts_index_json";

    private final SharedPreferences prefs;
    private final SecureRandom random = new SecureRandom();

    public SiwcKeystoreVault(Context context) {
        this.prefs = context.getApplicationContext().getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
    }

    private SecretKey getOrCreateKey() throws Exception {
        KeyStore ks = KeyStore.getInstance(KEYSTORE_PROVIDER);
        ks.load(null);
        if (ks.containsAlias(KEY_ALIAS)) {
            KeyStore.Entry entry = ks.getEntry(KEY_ALIAS, null);
            if (entry instanceof KeyStore.SecretKeyEntry) {
                return ((KeyStore.SecretKeyEntry) entry).getSecretKey();
            }
        }
        KeyGenerator kg = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, KEYSTORE_PROVIDER);
        KeyGenParameterSpec spec = new KeyGenParameterSpec.Builder(
                KEY_ALIAS,
                KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT
        )
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .setRandomizedEncryptionRequired(true)
                .build();
        kg.init(spec);
        return kg.generateKey();
    }

    public String encrypt(String plaintext) throws Exception {
        if (plaintext == null) return null;
        Cipher cipher = Cipher.getInstance(TRANSFORMATION);
        cipher.init(Cipher.ENCRYPT_MODE, getOrCreateKey());
        byte[] iv = cipher.getIV();
        byte[] ct = cipher.doFinal(plaintext.getBytes(StandardCharsets.UTF_8));
        byte[] combined = new byte[iv.length + ct.length];
        System.arraycopy(iv, 0, combined, 0, iv.length);
        System.arraycopy(ct, 0, combined, iv.length, ct.length);
        return Base64.encodeToString(combined, Base64.NO_WRAP);
    }

    public String decrypt(String encoded) throws Exception {
        if (encoded == null || encoded.isEmpty()) return null;
        byte[] combined = Base64.decode(encoded, Base64.NO_WRAP);
        if (combined.length <= GCM_IV_LEN) return null;
        byte[] iv = new byte[GCM_IV_LEN];
        byte[] ct = new byte[combined.length - GCM_IV_LEN];
        System.arraycopy(combined, 0, iv, 0, GCM_IV_LEN);
        System.arraycopy(combined, GCM_IV_LEN, ct, 0, ct.length);
        Cipher cipher = Cipher.getInstance(TRANSFORMATION);
        cipher.init(Cipher.DECRYPT_MODE, getOrCreateKey(), new GCMParameterSpec(GCM_TAG_BITS, iv));
        return new String(cipher.doFinal(ct), StandardCharsets.UTF_8);
    }

    /** Generate once per installation and persist an opaque urn:uuid:<UUIDv4> host identifier. */
    public synchronized String getOrCreateHostId() {
        try {
            String enc = prefs.getString(KEY_HOST_ID, null);
            if (enc != null && !enc.isEmpty()) {
                String existing = decrypt(enc);
                if (existing != null && existing.startsWith("urn:uuid:")) {
                    return existing;
                }
            }
            String hostId = "urn:uuid:" + UUID.randomUUID().toString();
            prefs.edit().putString(KEY_HOST_ID, encrypt(hostId)).apply();
            return hostId;
        } catch (Exception e) {
            // Fallback in case Keystore entry was invalidated by device security change
            String hostId = "urn:uuid:" + UUID.randomUUID().toString();
            try {
                prefs.edit().putString(KEY_HOST_ID, encrypt(hostId)).apply();
            } catch (Exception ignored) {
                // ignore
            }
            return hostId;
        }
    }

    private String accountPrefKey(String accountKey) {
        return "acct_" + Base64.encodeToString(accountKey.getBytes(StandardCharsets.UTF_8), Base64.URL_SAFE | Base64.NO_WRAP | Base64.NO_PADDING);
    }

    public synchronized String getActiveAccountKey() {
        return prefs.getString(KEY_ACTIVE_ACCOUNT, "default");
    }

    public synchronized void setActiveAccountKey(String accountKey) {
        prefs.edit().putString(KEY_ACTIVE_ACCOUNT, accountKey == null || accountKey.isEmpty() ? "default" : accountKey).apply();
    }

    public synchronized List<String> listAccountKeys() {
        List<String> list = new ArrayList<>();
        String raw = prefs.getString(KEY_ACCOUNTS_INDEX, "[]");
        try {
            JSONArray arr = new JSONArray(raw);
            for (int i = 0; i < arr.length(); i++) {
                String k = arr.optString(i, null);
                if (k != null && !k.isEmpty()) list.add(k);
            }
        } catch (Exception ignored) {
            // return empty
        }
        return list;
    }

    public synchronized JSONObject loadAccount(String accountKey) {
        try {
            String enc = prefs.getString(accountPrefKey(accountKey), null);
            if (enc == null || enc.isEmpty()) return new JSONObject();
            String json = decrypt(enc);
            return json == null ? new JSONObject() : new JSONObject(json);
        } catch (Exception e) {
            return new JSONObject();
        }
    }

    public synchronized void saveAccount(String accountKey, JSONObject data) throws Exception {
        String enc = encrypt(data.toString());
        List<String> index = listAccountKeys();
        if (!index.contains(accountKey)) {
            index.add(accountKey);
        }
        JSONArray arr = new JSONArray(index);
        prefs.edit()
                .putString(accountPrefKey(accountKey), enc)
                .putString(KEY_ACCOUNTS_INDEX, arr.toString())
                .putString(KEY_ACTIVE_ACCOUNT, accountKey)
                .apply();
    }

    /**
     * Wipe access/refresh/id tokens on disconnect while preserving issued client_id,
     * account mapping, and ext_agent_host_id for smooth reauthorization per OpenAI spec.
     */
    public synchronized void clearTokensKeepRegistration(String accountKey) {
        try {
            JSONObject acct = loadAccount(accountKey);
            acct.remove("access_token");
            acct.remove("refresh_token");
            acct.remove("id_token");
            acct.remove("expires_at");
            acct.put("state", "disconnected");
            acct.put("has_plan_usage_scope", false);
            acct.put("granted_scopes", new JSONArray());
            acct.put("last_error", JSONObject.NULL);
            saveAccount(accountKey, acct);
        } catch (Exception ignored) {
            // ignore
        }
    }

    public synchronized void savePendingAuth(JSONObject pending) {
        try {
            prefs.edit().putString("pending_oauth_tx_enc", encrypt(pending.toString())).apply();
        } catch (Exception ignored) {
            // ignore
        }
    }

    public synchronized JSONObject loadPendingAuth() {
        try {
            String enc = prefs.getString("pending_oauth_tx_enc", null);
            if (enc == null || enc.isEmpty()) return null;
            String json = decrypt(enc);
            return json == null ? null : new JSONObject(json);
        } catch (Exception e) {
            return null;
        }
    }

    public synchronized void clearPendingAuth() {
        prefs.edit().remove("pending_oauth_tx_enc").apply();
    }

    public String randomBase64Url(int byteLen) {
        byte[] bytes = new byte[byteLen];
        random.nextBytes(bytes);
        return Base64.encodeToString(bytes, Base64.URL_SAFE | Base64.NO_WRAP | Base64.NO_PADDING);
    }
}
