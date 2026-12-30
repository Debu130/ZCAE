function defaultSleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/**
 * Single-flight FIFO send queue that enforces a randomized jitter delay
 * between consecutive outbound sends to prevent burst traffic.
 */
export class SendQueue {
  constructor({ getDelayMs = () => 0, sleepFn = defaultSleep, nowFn = () => Date.now(), logger } = {}) {
    this.getDelayMs = getDelayMs;
    this.sleepFn = sleepFn;
    this.nowFn = nowFn;
    this.logger = logger || null;
    this._queue = [];
    this._processing = false;
    this._lastCompletedAt = null;
  }

  get size() {
    return this._queue.length;
  }

  get isProcessing() {
    return this._processing;
  }

  /**
   * Enqueue an async task.
   * @param {() => Promise<T>} taskFn
   * @param {{ skipJitter?: boolean }} [options]
   * @returns {Promise<T>}
   */
  enqueue(taskFn, options = {}) {
    return new Promise((resolve, reject) => {
      this._queue.push({ taskFn, options, resolve, reject });
      this._drain();
    });
  }

  async _drain() {
    if (this._processing) return;
    this._processing = true;

    while (this._queue.length > 0) {
      const item = this._queue.shift();
      try {
        if (!item.options?.skipJitter && this._lastCompletedAt !== null) {
          const targetDelay = Math.max(0, this.getDelayMs());
          const elapsed = Math.max(0, this.nowFn() - this._lastCompletedAt);
          const waitMs = targetDelay - elapsed;
          if (waitMs > 0) {
            if (this.logger) {
              this.logger.debug({ waitMs }, 'Waiting jitter delay before next outbound WhatsApp send');
            }
            await this.sleepFn(waitMs);
          }
        }

        const result = await item.taskFn();
        if (!item.options?.skipJitter) {
          this._lastCompletedAt = this.nowFn();
        }
        item.resolve(result);
      } catch (err) {
        if (!item.options?.skipJitter) {
          this._lastCompletedAt = this.nowFn();
        }
        item.reject(err);
      }
    }

    this._processing = false;
  }
}
