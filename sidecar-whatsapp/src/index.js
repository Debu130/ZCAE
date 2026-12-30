import express from 'express';
import pino from 'pino';
import { isPlaceholderToken, loadConfig } from './config.js';
import { createSidecarRouter } from './routes/sidecarRoutes.js';
import { RateLimiter } from './services/rateLimiter.js';
import { SendQueue } from './services/sendQueue.js';
import { WhatsAppClient } from './services/whatsappClient.js';

export function createApp(customConfig) {
  const config = customConfig || loadConfig();
  const logger = pino({ level: config.logLevel });
  const startedAtMs = Date.now();

  const rateLimiter = new RateLimiter({
    filePath: config.rateLimitFile,
    perMin: config.rateLimits.perMin,
    perHour: config.rateLimits.perHour,
    perDay: config.rateLimits.perDay,
    jitterMinMs: config.jitterMinMs,
    jitterMaxMs: config.jitterMaxMs,
    logger,
  });

  const sendQueue = new SendQueue({
    getDelayMs: () => rateLimiter.getJitterDelayMs(),
    logger,
  });

  const whatsappClient = new WhatsAppClient({ config, logger });

  const app = express();
  app.disable('x-powered-by');
  app.use(express.json({ limit: '256kb' }));

  app.use(
    '/',
    createSidecarRouter({
      config,
      whatsappClient,
      rateLimiter,
      sendQueue,
      logger,
      startedAtMs,
    }),
  );

  app.use((_req, res) => {
    res.status(404).json({ detail: 'Route not found.', code: 'NOT_FOUND' });
  });

  // eslint-disable-next-line no-unused-vars
  app.use((err, _req, res, _next) => {
    logger.error({ err }, 'Unhandled Express error');
    res.status(400).json({
      detail: err?.type === 'entity.parse.failed' ? 'Invalid JSON payload.' : 'Request error.',
      code: 'BAD_REQUEST',
    });
  });

  return { app, config, logger, whatsappClient, rateLimiter, sendQueue };
}

function main() {
  const { app, config, logger, whatsappClient } = createApp();

  logger.warn({ disclaimer: config.disclaimer }, 'RISK DISCLAIMER: Unofficial WhatsApp Web bridge');

  if (config.enabled && isPlaceholderToken(config.token)) {
    logger.error(
      'WA_SIDECAR_ENABLED=true but WA_SIDECAR_TOKEN is empty or placeholder. All protected endpoints will fail closed with HTTP 503 until configured.',
    );
  }

  const server = app.listen(config.port, config.host, () => {
    logger.info(
      {
        host: config.host,
        port: config.port,
        enabled: config.enabled,
        state: whatsappClient.state,
        limits: config.rateLimits,
        jitterMs: [config.jitterMinMs, config.jitterMaxMs],
      },
      `WhatsApp Baileys sidecar listening on http://${config.host}:${config.port}`,
    );
  });

  let shuttingDown = false;
  const shutdown = async (signal) => {
    if (shuttingDown) return;
    shuttingDown = true;
    logger.info({ signal }, 'Shutting down WhatsApp sidecar gracefully');

    try {
      await whatsappClient.disconnect({ logout: false });
    } catch (err) {
      logger.warn({ err }, 'Error disconnecting WhatsApp client during shutdown');
    }

    server.close(() => {
      logger.info('HTTP server closed');
      process.exit(0);
    });

    setTimeout(() => {
      logger.warn('Forced exit after shutdown timeout');
      process.exit(1);
    }, 5000).unref?.();
  };

  process.on('SIGINT', () => shutdown('SIGINT'));
  process.on('SIGTERM', () => shutdown('SIGTERM'));
}

// Run only when executed directly as entrypoint.
if (process.argv[1] && new URL(`file://${process.argv[1]}`).href === import.meta.url) {
  main();
}
