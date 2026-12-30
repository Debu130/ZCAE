import express from 'express';
import { requireSidecarAuth } from '../middleware/auth.js';

export function createSidecarRouter({ config, whatsappClient, rateLimiter, sendQueue, logger, startedAtMs }) {
  const router = express.Router();
  const auth = requireSidecarAuth(config, logger);

  // Unauthenticated health probe — never leaks token or QR data.
  router.get('/health', (_req, res) => {
    const status = whatsappClient.getStatus();
    res.status(200).json({
      ok: true,
      enabled: config.enabled,
      paired: status.paired,
      state: status.state,
      uptimeMs: Math.max(0, Date.now() - startedAtMs),
      disclaimer: config.disclaimer,
    });
  });

  // Protected routes below require X-Sidecar-Token.
  router.get('/status', auth, (_req, res) => {
    const status = whatsappClient.getStatus();
    res.status(200).json({
      enabled: status.enabled,
      state: status.state,
      pairedPhone: status.pairedPhone,
      pairedName: status.pairedName,
      reconnectAttempts: status.reconnectAttempts,
      rateLimits: rateLimiter.snapshot(),
      lastError: status.lastError,
      disclaimer: config.disclaimer,
    });
  });

  router.get('/qr', auth, (_req, res) => {
    res.status(200).json(whatsappClient.getQr());
  });

  router.post('/connect', auth, (_req, res) => {
    if (!config.enabled) {
      return res.status(403).json({
        detail: 'WhatsApp Baileys sidecar is disabled. Set WA_SIDECAR_ENABLED=true to opt in.',
        code: 'SIDECAR_DISABLED',
      });
    }

    // Start asynchronously so the HTTP response returns promptly with 202.
    whatsappClient.connect().catch((err) => {
      logger.error({ err }, 'Unhandled error during background WhatsApp connect');
    });

    return res.status(202).json({
      state: whatsappClient.state,
      disclaimer: config.disclaimer,
    });
  });

  router.post('/disconnect', auth, async (req, res) => {
    const logout = Boolean(req.body?.logout);
    try {
      const status = await whatsappClient.disconnect({ logout });
      return res.status(200).json({ state: status.state });
    } catch (err) {
      logger.error({ err }, 'Error during disconnect');
      return res.status(500).json({
        detail: err.message || 'Failed to disconnect WhatsApp client.',
        code: 'DISCONNECT_ERROR',
      });
    }
  });

  router.post('/send', auth, async (req, res) => {
    if (!config.enabled) {
      return res.status(403).json({
        detail: 'WhatsApp Baileys sidecar is disabled. Set WA_SIDECAR_ENABLED=true to opt in.',
        code: 'SIDECAR_DISABLED',
      });
    }

    const { to, text, leadId = null, messageId = null, dryRun = false } = req.body || {};

    if (!to || typeof to !== 'string' || !text || typeof text !== 'string') {
      return res.status(400).json({
        detail: 'Request body must include non-empty string fields "to" and "text".',
        code: 'INVALID_REQUEST',
      });
    }

    if (!dryRun && whatsappClient.state !== 'connected') {
      return res.status(503).json({
        detail: `WhatsApp client is not connected (current state: ${whatsappClient.state}).`,
        code: 'NOT_CONNECTED',
        state: whatsappClient.state,
      });
    }

    const preCheck = rateLimiter.check();
    if (!preCheck.allowed) {
      return res.status(429).json({
        detail: `Rate limit exceeded (${preCheck.window}). Retry after ${preCheck.retryAfterMs}ms.`,
        code: 'RATE_LIMITED',
        window: preCheck.window,
        retryAfterMs: preCheck.retryAfterMs,
        rateLimits: preCheck.rateLimits,
      });
    }

    try {
      const outcome = await sendQueue.enqueue(
        async () => {
          const check = rateLimiter.check();
          if (!check.allowed) {
            const limitErr = new Error(
              `Rate limit exceeded (${check.window}). Retry after ${check.retryAfterMs}ms.`,
            );
            limitErr.status = 429;
            limitErr.code = 'RATE_LIMITED';
            limitErr.window = check.window;
            limitErr.retryAfterMs = check.retryAfterMs;
            limitErr.rateLimits = check.rateLimits;
            throw limitErr;
          }

          const sendResult = await whatsappClient.sendText({
            to,
            text,
            leadId,
            messageId,
            dryRun: Boolean(dryRun),
          });

          const rateLimits = dryRun ? rateLimiter.snapshot() : rateLimiter.record();
          return {
            sent: sendResult.sent,
            dryRun: sendResult.dryRun,
            waMessageId: sendResult.waMessageId,
            jid: sendResult.jid,
            rateLimits,
          };
        },
        { skipJitter: Boolean(dryRun) },
      );

      return res.status(200).json(outcome);
    } catch (err) {
      const status = Number.isInteger(err.status) ? err.status : 500;
      if (status >= 500) {
        logger.error({ err }, 'Error sending WhatsApp message');
      }
      return res.status(status).json({
        detail: err.message || 'Failed to send WhatsApp message.',
        code: err.code || 'SEND_FAILED',
        ...(err.window ? { window: err.window } : {}),
        ...(typeof err.retryAfterMs === 'number' ? { retryAfterMs: err.retryAfterMs } : {}),
        ...(err.rateLimits ? { rateLimits: err.rateLimits } : {}),
      });
    }
  });

  return router;
}
