import crypto from 'node:crypto';
import { isPlaceholderToken } from '../config.js';

function sha256(value) {
  return crypto.createHash('sha256').update(String(value), 'utf8').digest();
}

export function tokensMatch(expected, provided) {
  if (typeof expected !== 'string' || typeof provided !== 'string') return false;
  if (expected.length === 0 || provided.length === 0) return false;
  return crypto.timingSafeEqual(sha256(expected), sha256(provided));
}

/**
 * Fail-closed X-Sidecar-Token authentication middleware.
 * - Returns 503 if WA_SIDECAR_TOKEN is empty or left as a placeholder.
 * - Returns 401 if X-Sidecar-Token header is missing or does not match.
 */
export function requireSidecarAuth(config, logger) {
  return (req, res, next) => {
    if (isPlaceholderToken(config.token)) {
      if (logger) {
        logger.error(
          { path: req.path },
          'Rejecting protected sidecar request: WA_SIDECAR_TOKEN is empty or placeholder',
        );
      }
      return res.status(503).json({
        detail:
          'Sidecar authentication token is not configured. Set a strong random WA_SIDECAR_TOKEN.',
        code: 'SIDECAR_TOKEN_UNCONFIGURED',
      });
    }

    const headerValue = req.get('X-Sidecar-Token');
    if (!headerValue || !tokensMatch(config.token, headerValue.trim())) {
      return res.status(401).json({
        detail: 'Missing or invalid X-Sidecar-Token header.',
        code: 'UNAUTHORIZED',
      });
    }

    return next();
  };
}
