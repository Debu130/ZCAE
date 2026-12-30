import path from 'node:path';
import dotenv from 'dotenv';

dotenv.config();

export const DISCLAIMER =
  'Unofficial WhatsApp Web bridge via Baileys. Using automated messaging carries a risk of temporary or permanent WhatsApp account restriction/ban. Official click-to-chat (wa.me) links remain the recommended zero-risk default.';

const PLACEHOLDER_TOKENS = new Set([
  '',
  'change-me',
  'change-me-to-a-long-random-secret',
  'your-secret-token',
  'placeholder',
  'example-token',
]);

function parseBool(value, fallback = false) {
  if (typeof value !== 'string') return fallback;
  const normalized = value.trim().toLowerCase();
  if (['true', '1', 'yes', 'on'].includes(normalized)) return true;
  if (['false', '0', 'no', 'off'].includes(normalized)) return false;
  return fallback;
}

function parsePositiveInt(value, fallback) {
  const parsed = Number.parseInt(String(value ?? ''), 10);
  if (!Number.isFinite(parsed) || parsed < 1) return fallback;
  return parsed;
}

function parseNonNegativeInt(value, fallback) {
  const parsed = Number.parseInt(String(value ?? ''), 10);
  if (!Number.isFinite(parsed) || parsed < 0) return fallback;
  return parsed;
}

export function isPlaceholderToken(token) {
  if (typeof token !== 'string') return true;
  const trimmed = token.trim();
  if (trimmed.length === 0) return true;
  return PLACEHOLDER_TOKENS.has(trimmed.toLowerCase());
}

export function loadConfig(env = process.env) {
  const enabled = parseBool(env.WA_SIDECAR_ENABLED, false);
  const host = (env.WA_SIDECAR_HOST || '127.0.0.1').trim();
  const port = parsePositiveInt(env.WA_SIDECAR_PORT, 3001);
  const token = typeof env.WA_SIDECAR_TOKEN === 'string' ? env.WA_SIDECAR_TOKEN.trim() : '';

  const authDir = path.resolve(env.WA_AUTH_DIR || './data/auth_state');
  const rateLimitFile = path.resolve(env.WA_RATE_LIMIT_FILE || './data/rate_limits.json');

  const perMin = parsePositiveInt(env.WA_LIMIT_PER_MIN, 3);
  const perHour = parsePositiveInt(env.WA_LIMIT_PER_HOUR, 20);
  const perDay = parsePositiveInt(env.WA_LIMIT_PER_DAY, 80);

  const jitterMinMs = parseNonNegativeInt(env.WA_JITTER_MIN_MS, 4000);
  const rawJitterMaxMs = parseNonNegativeInt(env.WA_JITTER_MAX_MS, 12000);
  const jitterMaxMs = Math.max(jitterMinMs, rawJitterMaxMs);

  const logLevel = (env.WA_LOG_LEVEL || 'info').trim();

  return {
    enabled,
    host,
    port,
    token,
    authDir,
    rateLimitFile,
    rateLimits: {
      perMin,
      perHour,
      perDay,
    },
    jitterMinMs,
    jitterMaxMs,
    logLevel,
    disclaimer: DISCLAIMER,
  };
}
