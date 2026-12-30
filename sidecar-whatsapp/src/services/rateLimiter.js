import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';

const MINUTE_MS = 60 * 1000;
const HOUR_MS = 60 * 60 * 1000;
const DAY_MS = 24 * 60 * 60 * 1000;

export function computeJitterMs(minMs, maxMs) {
  const lo = Math.max(0, Math.floor(minMs));
  const hi = Math.max(lo, Math.floor(maxMs));
  if (hi === lo) return lo;
  return crypto.randomInt(lo, hi + 1);
}

/**
 * Persisted sliding-window rate limiter enforcing minute, hour, and day caps.
 */
export class RateLimiter {
  constructor({ filePath, perMin = 3, perHour = 20, perDay = 80, jitterMinMs = 4000, jitterMaxMs = 12000, logger } = {}) {
    this.filePath = filePath ? path.resolve(filePath) : null;
    this.limits = { perMin, perHour, perDay };
    this.jitterMinMs = Math.max(0, jitterMinMs);
    this.jitterMaxMs = Math.max(this.jitterMinMs, jitterMaxMs);
    this.logger = logger || null;
    this.timestamps = [];
    this._load();
  }

  _load() {
    if (!this.filePath) return;
    try {
      if (!fs.existsSync(this.filePath)) return;
      const raw = fs.readFileSync(this.filePath, 'utf8');
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed?.timestamps)) {
        this.timestamps = parsed.timestamps
          .filter((ts) => typeof ts === 'number' && Number.isFinite(ts))
          .sort((a, b) => a - b);
        this._prune(Date.now());
      }
    } catch (err) {
      if (this.logger) {
        this.logger.warn({ err, filePath: this.filePath }, 'Failed to load rate limit state; starting fresh');
      }
      this.timestamps = [];
    }
  }

  _persist() {
    if (!this.filePath) return;
    const dir = path.dirname(this.filePath);
    try {
      fs.mkdirSync(dir, { recursive: true, mode: 0o700 });
      const tmpPath = `${this.filePath}.tmp.${process.pid}`;
      const payload = JSON.stringify({ timestamps: this.timestamps }, null, 2);
      fs.writeFileSync(tmpPath, payload, { encoding: 'utf8', mode: 0o600 });
      fs.renameSync(tmpPath, this.filePath);
    } catch (err) {
      if (this.logger) {
        this.logger.warn({ err, filePath: this.filePath }, 'Failed to persist rate limit state');
      }
    }
  }

  _prune(now) {
    const cutoff = now - DAY_MS;
    if (this.timestamps.length === 0) return;
    this.timestamps = this.timestamps.filter((ts) => ts > cutoff && ts <= now + 5000);
  }

  _windowTimestamps(now, windowMs) {
    const cutoff = now - windowMs;
    return this.timestamps.filter((ts) => ts > cutoff);
  }

  snapshot(now = Date.now()) {
    this._prune(now);
    const inMin = this._windowTimestamps(now, MINUTE_MS);
    const inHour = this._windowTimestamps(now, HOUR_MS);
    const inDay = this._windowTimestamps(now, DAY_MS);

    return {
      perMinute: { used: inMin.length, cap: this.limits.perMin },
      perHour: { used: inHour.length, cap: this.limits.perHour },
      perDay: { used: inDay.length, cap: this.limits.perDay },
      jitterMinMs: this.jitterMinMs,
      jitterMaxMs: this.jitterMaxMs,
    };
  }

  check(now = Date.now()) {
    this._prune(now);

    const windows = [
      { name: 'perMinute', windowMs: MINUTE_MS, cap: this.limits.perMin },
      { name: 'perHour', windowMs: HOUR_MS, cap: this.limits.perHour },
      { name: 'perDay', windowMs: DAY_MS, cap: this.limits.perDay },
    ];

    let blocked = null;
    for (const w of windows) {
      const entries = this._windowTimestamps(now, w.windowMs);
      if (entries.length >= w.cap) {
        const oldest = entries[0];
        const retryAfterMs = Math.max(1, oldest + w.windowMs - now);
        if (!blocked || retryAfterMs > blocked.retryAfterMs) {
          blocked = { window: w.name, retryAfterMs };
        }
      }
    }

    const rateLimits = this.snapshot(now);
    if (blocked) {
      return {
        allowed: false,
        window: blocked.window,
        retryAfterMs: blocked.retryAfterMs,
        rateLimits,
      };
    }

    return {
      allowed: true,
      window: null,
      retryAfterMs: 0,
      rateLimits,
    };
  }

  record(now = Date.now()) {
    this._prune(now);
    this.timestamps.push(now);
    this.timestamps.sort((a, b) => a - b);
    this._persist();
    return this.snapshot(now);
  }

  getJitterDelayMs() {
    return computeJitterMs(this.jitterMinMs, this.jitterMaxMs);
  }
}
