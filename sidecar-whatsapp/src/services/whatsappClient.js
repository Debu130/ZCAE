import crypto from 'node:crypto';
import fs from 'node:fs';
import { Boom } from '@hapi/boom';
import QRCode from 'qrcode';

const MAX_RECONNECT_ATTEMPTS = 8;
const BASE_BACKOFF_MS = 2000;
const MAX_BACKOFF_MS = 60000;
const QR_TTL_MS = 60000;

export function normalizeToJid(rawTo) {
  if (typeof rawTo !== 'string') {
    const err = new Error('Recipient "to" must be a non-empty string.');
    err.status = 400;
    err.code = 'INVALID_RECIPIENT';
    throw err;
  }

  const trimmed = rawTo.trim();
  if (!trimmed) {
    const err = new Error('Recipient "to" must not be empty.');
    err.status = 400;
    err.code = 'INVALID_RECIPIENT';
    throw err;
  }

  if (trimmed.endsWith('@s.whatsapp.net') || trimmed.endsWith('@g.us')) {
    return trimmed;
  }

  const digits = trimmed.replace(/\D/g, '');
  if (digits.length < 7 || digits.length > 15) {
    const err = new Error(
      'Recipient phone number must contain between 7 and 15 digits (include country code).',
    );
    err.status = 400;
    err.code = 'INVALID_RECIPIENT';
    throw err;
  }

  return `${digits}@s.whatsapp.net`;
}

function extractPhoneFromJid(jid) {
  if (typeof jid !== 'string') return null;
  const userPart = jid.split('@')[0];
  return userPart ? userPart.split(':')[0] : null;
}

/**
 * Resilient Baileys WhatsApp Web client wrapper.
 * - Uses lazy dynamic import so startup never fails when disabled.
 * - Wraps all socket lifecycle operations in try/catch.
 * - Transitions cleanly to logged_out on DisconnectReason.loggedOut.
 * - Uses capped exponential backoff for transient disconnects.
 */
export class WhatsAppClient {
  constructor({ config, logger }) {
    this.config = config;
    this.logger = logger;

    this.state = config.enabled ? 'disconnected' : 'disabled';
    this.sock = null;
    this.qrDataUrl = null;
    this.qrExpiresAt = null;
    this.pairedPhone = null;
    this.pairedName = null;
    this.reconnectAttempts = 0;
    this.lastError = null;

    this._manualDisconnect = false;
    this._reconnectTimer = null;
    this._connectingPromise = null;
  }

  _clearReconnectTimer() {
    if (this._reconnectTimer) {
      clearTimeout(this._reconnectTimer);
      this._reconnectTimer = null;
    }
  }

  _clearQr() {
    this.qrDataUrl = null;
    this.qrExpiresAt = null;
  }

  _clearAuthDir() {
    try {
      if (fs.existsSync(this.config.authDir)) {
        fs.rmSync(this.config.authDir, { recursive: true, force: true });
      }
    } catch (err) {
      this.logger.warn({ err, authDir: this.config.authDir }, 'Failed to clear WhatsApp auth directory');
    }
  }

  _scheduleReconnect(connectFn) {
    this._clearReconnectTimer();
    if (this._manualDisconnect || !this.config.enabled) return;

    if (this.reconnectAttempts >= MAX_RECONNECT_ATTEMPTS) {
      this.state = 'error';
      this.lastError = `Exceeded maximum reconnect attempts (${MAX_RECONNECT_ATTEMPTS}). Manual reconnect required.`;
      this.logger.error({ attempts: this.reconnectAttempts }, this.lastError);
      return;
    }

    const delayMs = Math.min(
      MAX_BACKOFF_MS,
      BASE_BACKOFF_MS * 2 ** this.reconnectAttempts,
    );
    this.reconnectAttempts += 1;
    this.state = 'connecting';
    this.logger.info(
      { attempt: this.reconnectAttempts, delayMs },
      'Scheduling WhatsApp Web reconnect',
    );

    this._reconnectTimer = setTimeout(() => {
      this._reconnectTimer = null;
      connectFn().catch((err) => {
        this.logger.error({ err }, 'Reconnect attempt failed');
      });
    }, delayMs);
    this._reconnectTimer.unref?.();
  }

  async connect() {
    if (!this.config.enabled) {
      this.state = 'disabled';
      const err = new Error(
        'WhatsApp Baileys sidecar is disabled. Set WA_SIDECAR_ENABLED=true to opt in.',
      );
      err.status = 403;
      err.code = 'SIDECAR_DISABLED';
      throw err;
    }

    if (this.state === 'connected' && this.sock) {
      return this.getStatus();
    }

    if (this._connectingPromise) {
      return this._connectingPromise;
    }

    this._manualDisconnect = false;
    this._clearReconnectTimer();
    this.state = 'connecting';
    this.lastError = null;

    this._connectingPromise = (async () => {
      try {
        fs.mkdirSync(this.config.authDir, { recursive: true, mode: 0o700 });

        // Dynamic import keeps Baileys completely untouched when sidecar is disabled.
        const baileys = await import('@whiskeysockets/baileys');
        const makeWASocket = baileys.default?.default || baileys.default || baileys.makeWASocket;
        const { useMultiFileAuthState, DisconnectReason, fetchLatestBaileysVersion } = baileys;

        if (typeof makeWASocket !== 'function') {
          throw new Error('Could not resolve makeWASocket from @whiskeysockets/baileys');
        }

        const { state: authState, saveCreds } = await useMultiFileAuthState(this.config.authDir);

        let version;
        try {
          if (typeof fetchLatestBaileysVersion === 'function') {
            const latest = await fetchLatestBaileysVersion();
            version = latest?.version;
          }
        } catch (err) {
          this.logger.warn({ err }, 'Could not fetch latest Baileys version; using library default');
        }

        const socketLogger = this.logger.child
          ? this.logger.child({ module: 'baileys' }, { level: 'warn' })
          : undefined;

        const sock = makeWASocket({
          ...(version ? { version } : {}),
          auth: authState,
          printQRInTerminal: false,
          logger: socketLogger,
          markOnlineOnConnect: false,
        });

        this.sock = sock;

        sock.ev.on('creds.update', () => {
          saveCreds().catch((err) => {
            this.logger.warn({ err }, 'Failed to save Baileys credentials');
          });
        });

        sock.ev.on('connection.update', async (update) => {
          const { connection, lastDisconnect, qr } = update || {};

          if (qr) {
            try {
              this.qrDataUrl = await QRCode.toDataURL(qr, { width: 300, margin: 2 });
              this.qrExpiresAt = new Date(Date.now() + QR_TTL_MS).toISOString();
              this.state = 'qr_ready';
              this.logger.info('WhatsApp QR code generated and ready for pairing');
            } catch (err) {
              this.logger.error({ err }, 'Failed to render QR code data URL');
              this.lastError = `Failed to render QR code: ${err.message}`;
            }
          }

          if (connection === 'open') {
            this.state = 'connected';
            this.reconnectAttempts = 0;
            this.lastError = null;
            this._clearQr();
            this.pairedPhone = extractPhoneFromJid(sock.user?.id);
            this.pairedName = sock.user?.name || null;
            this.logger.info(
              { pairedPhone: this.pairedPhone },
              'WhatsApp Web socket connected',
            );
          }

          if (connection === 'close') {
            this.sock = null;
            this._clearQr();

            const rawError = lastDisconnect?.error;
            const statusCode =
              rawError instanceof Boom
                ? rawError.output?.statusCode
                : rawError?.output?.statusCode;

            const isLoggedOut =
              DisconnectReason && statusCode === DisconnectReason.loggedOut;

            if (this._manualDisconnect) {
              this.state = this.config.enabled ? 'disconnected' : 'disabled';
              this.pairedPhone = null;
              this.pairedName = null;
              return;
            }

            if (isLoggedOut) {
              this.state = 'logged_out';
              this.pairedPhone = null;
              this.pairedName = null;
              this.lastError = 'WhatsApp session was logged out. Reconnect and re-scan QR to pair again.';
              this.logger.warn('WhatsApp session logged out; automatic reconnect disabled');
              return;
            }

            this.lastError = rawError?.message || `Connection closed (code: ${statusCode ?? 'unknown'})`;
            this.logger.warn({ statusCode, err: this.lastError }, 'WhatsApp connection closed unexpectedly');
            this._scheduleReconnect(() => this.connect());
          }
        });

        return this.getStatus();
      } catch (err) {
        this.sock = null;
        this._clearQr();
        this.state = 'error';
        this.lastError = err.message || 'Unknown error initializing Baileys client';
        this.logger.error({ err }, 'Failed to initialize WhatsApp Baileys client');
        return this.getStatus();
      } finally {
        this._connectingPromise = null;
      }
    })();

    return this._connectingPromise;
  }

  async disconnect({ logout = false } = {}) {
    this._manualDisconnect = true;
    this._clearReconnectTimer();
    this._clearQr();

    const activeSock = this.sock;
    this.sock = null;

    if (activeSock) {
      try {
        if (logout && typeof activeSock.logout === 'function') {
          await activeSock.logout();
        } else if (typeof activeSock.end === 'function') {
          activeSock.end(new Error('Manual disconnect'));
        }
      } catch (err) {
        this.logger.warn({ err, logout }, 'Error while closing WhatsApp socket');
      }
    }

    if (logout) {
      this._clearAuthDir();
      this.pairedPhone = null;
      this.pairedName = null;
      this.reconnectAttempts = 0;
    }

    this.state = this.config.enabled ? 'disconnected' : 'disabled';
    this.lastError = null;
    return this.getStatus();
  }

  async sendText({ to, text, leadId = null, messageId = null, dryRun = false }) {
    const jid = normalizeToJid(to);

    if (typeof text !== 'string' || text.trim().length === 0) {
      const err = new Error('Message "text" must be a non-empty string.');
      err.status = 400;
      err.code = 'INVALID_TEXT';
      throw err;
    }

    if (text.length > 4096) {
      const err = new Error('Message "text" exceeds maximum allowed length of 4096 characters.');
      err.status = 400;
      err.code = 'TEXT_TOO_LONG';
      throw err;
    }

    if (dryRun) {
      return {
        sent: true,
        dryRun: true,
        waMessageId: `dry-run-${crypto.randomUUID()}`,
        jid,
        leadId,
        messageId,
      };
    }

    if (this.state !== 'connected' || !this.sock) {
      const err = new Error(`WhatsApp client is not connected (current state: ${this.state}).`);
      err.status = 503;
      err.code = 'NOT_CONNECTED';
      throw err;
    }

    // Verify recipient is registered on WhatsApp before sending.
    let targetJid = jid;
    if (typeof this.sock.onWhatsApp === 'function' && !jid.endsWith('@g.us')) {
      const results = await this.sock.onWhatsApp(jid);
      const match = Array.isArray(results) ? results.find((entry) => entry?.exists) : null;
      if (!match) {
        const err = new Error(`Recipient ${jid} is not registered on WhatsApp.`);
        err.status = 404;
        err.code = 'NOT_ON_WHATSAPP';
        throw err;
      }
      targetJid = match.jid || jid;
    }

    const result = await this.sock.sendMessage(targetJid, { text: text.trim() });
    return {
      sent: true,
      dryRun: false,
      waMessageId: result?.key?.id || null,
      jid: targetJid,
      leadId,
      messageId,
    };
  }

  getStatus() {
    return {
      enabled: this.config.enabled,
      state: this.state,
      paired: this.state === 'connected',
      pairedPhone: this.pairedPhone,
      pairedName: this.pairedName,
      reconnectAttempts: this.reconnectAttempts,
      qrAvailable: Boolean(this.qrDataUrl && this.state === 'qr_ready'),
      lastError: this.lastError,
    };
  }

  getQr() {
    const expired = this.qrExpiresAt && Date.parse(this.qrExpiresAt) < Date.now();
    if (expired) {
      this._clearQr();
    }
    const available = Boolean(this.qrDataUrl && this.state === 'qr_ready');
    return {
      available,
      qrDataUrl: available ? this.qrDataUrl : null,
      expiresAt: available ? this.qrExpiresAt : null,
      state: this.state,
    };
  }
}
