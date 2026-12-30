import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { DISCLAIMER, isPlaceholderToken } from '../src/config.js';
import { tokensMatch } from '../src/middleware/auth.js';
import { RateLimiter, computeJitterMs } from '../src/services/rateLimiter.js';
import { SendQueue } from '../src/services/sendQueue.js';
import { WhatsAppClient, normalizeToJid } from '../src/services/whatsappClient.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, '..');

function makeTempDir() {
  const dir = path.join(rootDir, `.test-tmp-${process.pid}-${Date.now()}`);
  fs.mkdirSync(dir, { recursive: true });
  return dir;
}

async function testRateLimiter(tmpDir) {
  const filePath = path.join(tmpDir, 'rate_limits.json');
  const t0 = Date.now() - 10_000;

  const rl = new RateLimiter({
    filePath,
    perMin: 2,
    perHour: 3,
    perDay: 4,
    jitterMinMs: 100,
    jitterMaxMs: 250,
  });

  // Initial check allowed
  let res = rl.check(t0);
  assert.equal(res.allowed, true);
  assert.equal(res.rateLimits.perMinute.used, 0);

  // Record 2 sends in same minute -> hits perMinute cap
  rl.record(t0 + 1000);
  rl.record(t0 + 2000);
  res = rl.check(t0 + 3000);
  assert.equal(res.allowed, false);
  assert.equal(res.window, 'perMinute');
  assert.equal(res.retryAfterMs, 58_000); // oldest (t0+1000) + 60000 - (t0+3000)

  // Persistence check: reload from disk in a new instance
  const rlReloaded = new RateLimiter({
    filePath,
    perMin: 2,
    perHour: 3,
    perDay: 4,
    jitterMinMs: 100,
    jitterMaxMs: 250,
  });
  const snap = rlReloaded.snapshot(t0 + 3000);
  assert.equal(snap.perMinute.used, 2);
  assert.equal(snap.perHour.used, 2);
  assert.equal(snap.perDay.used, 2);

  // After 61s, perMinute allows 3rd send -> hits perHour cap
  rlReloaded.record(t0 + 62_000);
  res = rlReloaded.check(t0 + 63_000);
  assert.equal(res.allowed, false);
  assert.equal(res.window, 'perHour');

  // After 61m, perHour allows 4th send -> hits perDay cap
  rlReloaded.record(t0 + 3_700_000);
  res = rlReloaded.check(t0 + 3_701_000);
  assert.equal(res.allowed, false);
  assert.equal(res.window, 'perDay');

  // After 26h, all old entries are pruned (latest entry was at t0 + 3_700_000)
  res = rlReloaded.check(t0 + 26 * 3_600_000);
  assert.equal(res.allowed, true);
  assert.equal(res.rateLimits.perDay.used, 0);

  // Jitter helper bounds check
  for (let i = 0; i < 20; i += 1) {
    const j = computeJitterMs(4000, 12000);
    assert.ok(j >= 4000 && j <= 12000, `jitter out of range: ${j}`);
  }
  assert.equal(computeJitterMs(500, 500), 500);

  console.log('PASS: rateLimiter unit checks');
}

async function testSendQueue() {
  const order = [];
  const sleeps = [];
  let fakeNow = 1000;

  const queue = new SendQueue({
    getDelayMs: () => 50,
    sleepFn: async (ms) => {
      sleeps.push(ms);
      fakeNow += ms;
    },
    nowFn: () => fakeNow,
  });

  const p1 = queue.enqueue(async () => {
    order.push('start-1');
    await new Promise((r) => setTimeout(r, 10));
    order.push('end-1');
    return 1;
  });

  const p2 = queue.enqueue(async () => {
    order.push('start-2');
    throw new Error('boom');
  });

  const p3 = queue.enqueue(async () => {
    order.push('start-3');
    return 3;
  });

  assert.equal(await p1, 1);
  await assert.rejects(p2, /boom/);
  assert.equal(await p3, 3);

  assert.deepEqual(order, ['start-1', 'end-1', 'start-2', 'start-3']);
  assert.deepEqual(sleeps, [50, 50]);

  console.log('PASS: sendQueue unit checks');
}

async function testAuthHelpers() {
  assert.equal(isPlaceholderToken(''), true);
  assert.equal(isPlaceholderToken('change-me-to-a-long-random-secret'), true);
  assert.equal(isPlaceholderToken('my-strong-random-token-abcdef123456'), false);

  assert.equal(tokensMatch('secret-1', 'secret-1'), true);
  assert.equal(tokensMatch('secret-1', 'secret-2'), false);
  assert.equal(tokensMatch('secret-1', 'secret-10'), false);
  assert.equal(tokensMatch('', ''), false);

  console.log('PASS: auth helper unit checks');
}

async function testWhatsAppClientHelpers() {
  assert.equal(normalizeToJid('+91 98765-43210'), '919876543210@s.whatsapp.net');
  assert.equal(normalizeToJid('14155552671@s.whatsapp.net'), '14155552671@s.whatsapp.net');
  assert.throws(() => normalizeToJid('123'), /between 7 and 15 digits/);

  const silentLogger = {
    info: () => {},
    warn: () => {},
    error: () => {},
    debug: () => {},
  };
  const client = new WhatsAppClient({
    config: { enabled: true, authDir: '/tmp/unused-auth', disclaimer: DISCLAIMER },
    logger: silentLogger,
  });

  const dry = await client.sendText({ to: '+91 98765 43210', text: 'Hello dry run', dryRun: true });
  assert.equal(dry.sent, true);
  assert.equal(dry.dryRun, true);
  assert.equal(dry.jid, '919876543210@s.whatsapp.net');
  assert.ok(dry.waMessageId.startsWith('dry-run-'));

  await assert.rejects(
    () => client.sendText({ to: '+91 98765 43210', text: 'Live fail', dryRun: false }),
    (err) => err.status === 503 && err.code === 'NOT_CONNECTED',
  );

  console.log('PASS: whatsappClient helper checks');
}

async function waitForHealth(baseUrl, timeoutMs = 5000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    try {
      const res = await fetch(`${baseUrl}/health`);
      if (res.ok) return res;
    } catch {
      // retry until ready
    }
    await new Promise((r) => setTimeout(r, 100));
  }
  throw new Error(`Server at ${baseUrl} did not become healthy within ${timeoutMs}ms`);
}

function stopProcess(child) {
  return new Promise((resolve) => {
    if (child.exitCode !== null || child.killed) {
      resolve();
      return;
    }
    const timer = setTimeout(() => {
      child.kill('SIGKILL');
      resolve();
    }, 3000);
    child.once('exit', () => {
      clearTimeout(timer);
      resolve();
    });
    child.kill('SIGTERM');
  });
}

async function testLiveProcessDisabledMode(tmpDir) {
  const port = 3099;
  const token = 'smoke-test-secret-token-xyz-987654321';
  const baseUrl = `http://127.0.0.1:${port}`;
  const rateLimitFile = path.join(tmpDir, 'live_rate_limits.json');

  const child = spawn(process.execPath, [path.join(rootDir, 'src/index.js')], {
    env: {
      ...process.env,
      WA_SIDECAR_ENABLED: 'false',
      WA_SIDECAR_HOST: '127.0.0.1',
      WA_SIDECAR_PORT: String(port),
      WA_SIDECAR_TOKEN: token,
      WA_RATE_LIMIT_FILE: rateLimitFile,
      WA_LOG_LEVEL: 'silent',
    },
    stdio: 'pipe',
  });

  try {
    const healthRes = await waitForHealth(baseUrl);
    assert.equal(healthRes.status, 200);
    const health = await healthRes.json();
    assert.equal(health.ok, true);
    assert.equal(health.enabled, false);
    assert.equal(health.paired, false);
    assert.equal(health.state, 'disabled');
    assert.equal(typeof health.uptimeMs, 'number');
    assert.ok(health.disclaimer.includes('Unofficial WhatsApp Web'));
    assert.equal('token' in health, false);
    assert.equal('qrDataUrl' in health, false);

    // /status without token -> 401
    const unauthRes = await fetch(`${baseUrl}/status`);
    assert.equal(unauthRes.status, 401);

    // /status with wrong token -> 401
    const wrongRes = await fetch(`${baseUrl}/status`, {
      headers: { 'X-Sidecar-Token': 'wrong-token' },
    });
    assert.equal(wrongRes.status, 401);

    // /status with valid token -> 200
    const statusRes = await fetch(`${baseUrl}/status`, {
      headers: { 'X-Sidecar-Token': token },
    });
    assert.equal(statusRes.status, 200);
    const status = await statusRes.json();
    assert.equal(status.enabled, false);
    assert.equal(status.state, 'disabled');
    assert.equal(status.rateLimits.perMinute.cap, 3);
    assert.equal(status.rateLimits.perHour.cap, 20);
    assert.equal(status.rateLimits.perDay.cap, 80);
    assert.ok(status.disclaimer.includes('Baileys'));

    // /qr with valid token -> 200 available: false
    const qrRes = await fetch(`${baseUrl}/qr`, {
      headers: { 'X-Sidecar-Token': token },
    });
    assert.equal(qrRes.status, 200);
    const qr = await qrRes.json();
    assert.equal(qr.available, false);
    assert.equal(qr.qrDataUrl, null);

    // /connect when disabled -> 403 SIDECAR_DISABLED
    const connectRes = await fetch(`${baseUrl}/connect`, {
      method: 'POST',
      headers: { 'X-Sidecar-Token': token },
    });
    assert.equal(connectRes.status, 403);
    const connectBody = await connectRes.json();
    assert.equal(connectBody.code, 'SIDECAR_DISABLED');

    // /send when disabled -> 403 SIDECAR_DISABLED
    const sendRes = await fetch(`${baseUrl}/send`, {
      method: 'POST',
      headers: {
        'X-Sidecar-Token': token,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ to: '+919876543210', text: 'Hello' }),
    });
    assert.equal(sendRes.status, 403);
    const sendBody = await sendRes.json();
    assert.equal(sendBody.code, 'SIDECAR_DISABLED');

    // /disconnect with valid token -> 200
    const disconnectRes = await fetch(`${baseUrl}/disconnect`, {
      method: 'POST',
      headers: {
        'X-Sidecar-Token': token,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ logout: false }),
    });
    assert.equal(disconnectRes.status, 200);
    const disconnectBody = await disconnectRes.json();
    assert.equal(disconnectBody.state, 'disabled');

    console.log('PASS: live disabled-mode HTTP smoke tests');
  } finally {
    await stopProcess(child);
  }
}

async function testLiveProcessUnconfiguredToken(tmpDir) {
  const port = 3098;
  const baseUrl = `http://127.0.0.1:${port}`;
  const rateLimitFile = path.join(tmpDir, 'unconf_rate_limits.json');

  const child = spawn(process.execPath, [path.join(rootDir, 'src/index.js')], {
    env: {
      ...process.env,
      WA_SIDECAR_ENABLED: 'true',
      WA_SIDECAR_HOST: '127.0.0.1',
      WA_SIDECAR_PORT: String(port),
      WA_SIDECAR_TOKEN: 'change-me-to-a-long-random-secret',
      WA_RATE_LIMIT_FILE: rateLimitFile,
      WA_LOG_LEVEL: 'silent',
    },
    stdio: 'pipe',
  });

  try {
    await waitForHealth(baseUrl);
    const res = await fetch(`${baseUrl}/status`, {
      headers: { 'X-Sidecar-Token': 'change-me-to-a-long-random-secret' },
    });
    assert.equal(res.status, 503);
    const body = await res.json();
    assert.equal(body.code, 'SIDECAR_TOKEN_UNCONFIGURED');

    console.log('PASS: live fail-closed 503 on placeholder token');
  } finally {
    await stopProcess(child);
  }
}

async function main() {
  const tmpDir = makeTempDir();
  try {
    await testRateLimiter(tmpDir);
    await testSendQueue();
    await testAuthHelpers();
    await testWhatsAppClientHelpers();
    await testLiveProcessDisabledMode(tmpDir);
    await testLiveProcessUnconfiguredToken(tmpDir);
    console.log('\nALL SIDECAR CHECKS PASSED');
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true });
  }
}

main().catch((err) => {
  console.error('SMOKE TEST FAILED:', err);
  process.exit(1);
});
