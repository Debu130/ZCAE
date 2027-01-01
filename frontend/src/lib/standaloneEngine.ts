import * as pdfjsLib from 'pdfjs-dist';
import pdfjsWorkerUrl from 'pdfjs-dist/build/pdf.worker.min.mjs?url';
import { getAppConfig, STANDALONE_PROVIDER_META } from './appConfig';

// Configure pdf.js worker locally (no external CDN required offline)
pdfjsLib.GlobalWorkerOptions.workerSrc = pdfjsWorkerUrl;

const DB_KEY = 'zcae_standalone_db_v1';

interface StandaloneService {
  id: number;
  name: string;
  category: string;
  description: string;
  target_price_inr: number;
  floor_price_inr: number;
  target_price_usd: number;
  floor_price_usd: number;
  max_discount_pct: number;
  delivery_days: number;
  pitch_points: string[];
  objection_scripts: Record<string, string>;
  active: boolean;
}

interface StandaloneLead {
  id: number;
  business_name: string;
  contact_name: string | null;
  category: string | null;
  city: string | null;
  email: string | null;
  phone: string | null;
  website: string | null;
  notes: string | null;
  language: string;
  status: string;
  opted_out: boolean;
  source_file: string | null;
  deal_value: number;
  currency: 'INR' | 'USD';
  recommended_service_id: number | null;
  strategy_summary: string | null;
  strategy_pitch: string | null;
  strategy_hook: string | null;
  created_at: string;
  updated_at: string;
}

interface StandaloneMessage {
  id: number;
  lead_id: number;
  direction: 'outbound' | 'inbound';
  channel: string;
  subject: string | null;
  body: string;
  status: string;
  external_url: string | null;
  created_at: string;
}

interface StandaloneApproval {
  id: number;
  lead_id: number;
  message_id: number | null;
  kind: string;
  reason: string;
  channel: string;
  proposed_subject: string | null;
  proposed_body: string;
  status: 'pending' | 'approved' | 'rejected' | 'edited_approved';
  created_at: string;
  resolved_at: string | null;
}

interface StandaloneActivity {
  id: number;
  lead_id: number | null;
  kind: string;
  summary: string;
  created_at: string;
}

interface StandaloneAiRun {
  id: number;
  provider: string;
  model: string;
  task: string;
  lead_id: number | null;
  latency_ms: number;
  success: boolean;
  error: string | null;
  created_at: string;
}

interface StandaloneDb {
  nextId: {
    lead: number;
    service: number;
    message: number;
    approval: number;
    activity: number;
    aiRun: number;
  };
  settings: {
    outreach_paused: boolean;
    daily_send_limit: number;
    baileys_daily_limit: number;
    booking_url: string;
    sender_name: string;
    agency_name: string;
    default_currency: 'INR' | 'USD';
    default_language: string;
  };
  services: StandaloneService[];
  leads: StandaloneLead[];
  messages: StandaloneMessage[];
  approvals: StandaloneApproval[];
  activity: StandaloneActivity[];
  aiRuns: StandaloneAiRun[];
}

const DEFAULT_SERVICES: Omit<StandaloneService, 'id'>[] = [
  {
    name: 'Website Development',
    category: 'web',
    description: 'Fast, mobile-first business websites designed to convert local searches into calls and WhatsApp leads.',
    target_price_inr: 25000,
    floor_price_inr: 15000,
    target_price_usd: 450,
    floor_price_usd: 250,
    max_discount_pct: 20,
    delivery_days: 10,
    pitch_points: ['Mobile-first Google-speed design', 'Direct WhatsApp & call lead capture', 'Basic local SEO included'],
    objection_scripts: {
      'too expensive': 'We can start with a lean 3-page launch site at our starter tier and expand once leads pay for it.',
      'already have website': 'Most local sites lose 60%+ mobile visitors to slow load times. A quick speed & conversion refresh pays back fast.',
    },
    active: true,
  },
  {
    name: 'AI Chatbot Development',
    category: 'ai',
    description: '24/7 WhatsApp & website AI assistant that answers FAQs, qualifies leads, and books appointments automatically.',
    target_price_inr: 30000,
    floor_price_inr: 18000,
    target_price_usd: 550,
    floor_price_usd: 320,
    max_discount_pct: 15,
    delivery_days: 7,
    pitch_points: ['Instant replies even at midnight', 'Captures name, requirement & phone', 'Supports English, Hindi & Hinglish'],
    objection_scripts: {
      'customers prefer humans': 'The bot handles repetitive FAQs instantly and hands hot buyers straight to your team.',
    },
    active: true,
  },
  {
    name: 'AI Automation',
    category: 'automation',
    description: 'Automated lead follow-ups, invoice reminders, review requests, and reporting workflows powered by AI.',
    target_price_inr: 35000,
    floor_price_inr: 20000,
    target_price_usd: 650,
    floor_price_usd: 350,
    max_discount_pct: 15,
    delivery_days: 10,
    pitch_points: ['Zero missed follow-ups', 'Saves 10–15 staff hours weekly', 'Uses free/low-cost tools'],
    objection_scripts: {
      'no time to learn': 'We set it up completely done-for-you with a 15-minute handover walkthrough.',
    },
    active: true,
  },
  {
    name: 'Business Process Automation',
    category: 'automation',
    description: 'Streamline CRM updates, WhatsApp alerts, spreadsheets, and internal approvals end-to-end.',
    target_price_inr: 40000,
    floor_price_inr: 24000,
    target_price_usd: 750,
    floor_price_usd: 450,
    max_discount_pct: 15,
    delivery_days: 14,
    pitch_points: ['Eliminates manual data entry', 'Fewer billing & order errors', 'Scales without extra hiring'],
    objection_scripts: {},
    active: true,
  },
  {
    name: 'Web Applications',
    category: 'software',
    description: 'Custom dashboards, booking portals, inventory trackers, and customer self-service web apps.',
    target_price_inr: 65000,
    floor_price_inr: 40000,
    target_price_usd: 1200,
    floor_price_usd: 750,
    max_discount_pct: 15,
    delivery_days: 21,
    pitch_points: ['Tailored to your exact workflow', 'Works on mobile & desktop', 'Zero expensive SaaS per-seat fees'],
    objection_scripts: {},
    active: true,
  },
  {
    name: 'Software Development',
    category: 'software',
    description: 'End-to-end custom software, APIs, desktop tools, and Android apps built for reliability.',
    target_price_inr: 80000,
    floor_price_inr: 50000,
    target_price_usd: 1500,
    floor_price_usd: 950,
    max_discount_pct: 12,
    delivery_days: 30,
    pitch_points: ['Clean maintainable codebase', 'Full source ownership', 'Milestone-based delivery'],
    objection_scripts: {},
    active: true,
  },
  {
    name: 'Digital Solutions',
    category: 'growth',
    description: 'Google Business Profile optimization, conversion funnels, landing pages, and lead capture kits.',
    target_price_inr: 15000,
    floor_price_inr: 8000,
    target_price_usd: 250,
    floor_price_usd: 150,
    max_discount_pct: 20,
    delivery_days: 5,
    pitch_points: ['Fast ROI within first month', 'Better Google Maps visibility', 'Professional brand presence'],
    objection_scripts: {},
    active: true,
  },
  {
    name: 'Online Monetization Solutions',
    category: 'growth',
    description: 'Digital product stores, payment links, membership flows, and automated checkout funnels.',
    target_price_inr: 28000,
    floor_price_inr: 16000,
    target_price_usd: 500,
    floor_price_usd: 300,
    max_discount_pct: 15,
    delivery_days: 12,
    pitch_points: ['Accept UPI & card payments', 'Automated delivery after payment', 'Built to scale revenue'],
    objection_scripts: {},
    active: true,
  },
];

function createEmptyDb(): StandaloneDb {
  return {
    nextId: {
      lead: 1,
      service: DEFAULT_SERVICES.length + 1,
      message: 1,
      approval: 1,
      activity: 1,
      aiRun: 1,
    },
    settings: {
      outreach_paused: false,
      daily_send_limit: 50,
      baileys_daily_limit: 40,
      booking_url: '',
      sender_name: 'ZCAE Executive',
      agency_name: 'Digital Growth Studio',
      default_currency: 'INR',
      default_language: 'English',
    },
    services: DEFAULT_SERVICES.map((svc, idx) => ({ ...svc, id: idx + 1 })),
    leads: [],
    messages: [],
    approvals: [],
    activity: [],
    aiRuns: [],
  };
}

function loadDb(): StandaloneDb {
  try {
    const raw = localStorage.getItem(DB_KEY);
    if (!raw) {
      const fresh = createEmptyDb();
      saveDb(fresh);
      return fresh;
    }
    const parsed = JSON.parse(raw) as StandaloneDb;
    if (!parsed.services || parsed.services.length === 0) {
      parsed.services = DEFAULT_SERVICES.map((svc, idx) => ({ ...svc, id: idx + 1 }));
    }
    return parsed;
  } catch {
    return createEmptyDb();
  }
}

function saveDb(db: StandaloneDb): void {
  try {
    localStorage.setItem(DB_KEY, JSON.stringify(db));
  } catch {
    // ignore storage quota
  }
}

function nowIso(): string {
  return new Date().toISOString();
}

function logActivity(db: StandaloneDb, kind: string, summary: string, leadId: number | null = null) {
  db.activity.unshift({
    id: db.nextId.activity++,
    lead_id: leadId,
    kind,
    summary,
    created_at: nowIso(),
  });
  if (db.activity.length > 100) db.activity = db.activity.slice(0, 100);
}

const OPT_OUT_PATTERNS = [
  /\bstop\b/i,
  /\bunsubscribe\b/i,
  /\bnot interested\b/i,
  /\bdon'?t (?:contact|message|email|call)\b/i,
  /\bremove me\b/i,
  /\bno thanks\b/i,
];

function isOptOutText(text: string): boolean {
  return OPT_OUT_PATTERNS.some((re) => re.test(text));
}

function normalizePhone(raw: string | null | undefined): string {
  if (!raw) return '';
  const digits = raw.replace(/\D/g, '');
  if (digits.length === 10) return `91${digits}`;
  return digits;
}

function buildWaUrl(phone: string | null, text: string): string | null {
  const norm = normalizePhone(phone);
  if (!norm) return null;
  return `https://wa.me/${norm}?text=${encodeURIComponent(text)}`;
}

/** Extract text from a digital PDF on-device using pdfjs-dist */
async function extractLeadsFromPdf(file: File): Promise<Partial<StandaloneLead>[]> {
  const buf = await file.arrayBuffer();
  const pdf = await pdfjsLib.getDocument({ data: buf }).promise;
  let fullText = '';
  const maxPages = Math.min(pdf.numPages, 40);
  for (let i = 1; i <= maxPages; i++) {
    const page = await pdf.getPage(i);
    const content = await page.getTextContent();
    const lines = content.items
      .map((item) => ('str' in item ? item.str : ''))
      .join(' ');
    fullText += `\n${lines}\n`;
  }

  // Split by common separators or double newlines / numbered entries
  const chunks = fullText
    .split(/(?:\n{2,}|\r\n{2,}|(?=\b\d{1,3}[\.)]\s+[A-Z]))/)
    .map((c) => c.replace(/\s+/g, ' ').trim())
    .filter((c) => c.length > 6);

  const emailRe = /[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}/g;
  const phoneRe = /(?:\+?\d{1,3}[\s-]?)?(?:\d{10}|\d{5}[\s-]\d{5}|\d{3}[\s-]\d{3}[\s-]\d{4})/g;
  const urlRe = /https?:\/\/[^\s,;]+|www\.[^\s,;]+/gi;

  const extracted: Partial<StandaloneLead>[] = [];
  for (const chunk of chunks) {
    const emails = chunk.match(emailRe) || [];
    const phones = chunk.match(phoneRe) || [];
    const urls = chunk.match(urlRe) || [];
    if (emails.length === 0 && phones.length === 0) continue;

    // Heuristic business name: text before first email/phone/pipe/comma
    const firstContactIdx = Math.min(
      emails[0] ? chunk.indexOf(emails[0]) : chunk.length,
      phones[0] ? chunk.indexOf(phones[0]) : chunk.length
    );
    let candidateName = chunk
      .slice(0, firstContactIdx)
      .replace(/^\d+[\.)]\s*/, '')
      .replace(/[|\-–—:,]+$/, '')
      .trim();
    if (!candidateName || candidateName.length > 80) {
      candidateName = candidateName.slice(0, 60).trim() || (emails[0] ? emails[0].split('@')[0] : 'Local Business');
    }

    extracted.push({
      business_name: candidateName,
      email: emails[0] || null,
      phone: phones[0] || null,
      website: urls[0] || null,
      notes: chunk.slice(0, 300),
      source_file: file.name,
    });
  }

  // Fallback if entire PDF was one flat blob without separators
  if (extracted.length === 0) {
    const allEmails = Array.from(new Set(fullText.match(emailRe) || []));
    const allPhones = Array.from(new Set(fullText.match(phoneRe) || []));
    const count = Math.max(allEmails.length, allPhones.length);
    for (let i = 0; i < count; i++) {
      const email = allEmails[i] || null;
      const phone = allPhones[i] || null;
      extracted.push({
        business_name: email ? email.split('@')[0].replace(/[._-]/g, ' ') : `Lead ${i + 1}`,
        email,
        phone,
        source_file: file.name,
      });
    }
  }

  return extracted;
}

/** Direct on-device AI call using user's free Gemini / Groq / OpenRouter / Custom API key */
async function callStandaloneAi(
  prompt: string,
  systemPrompt: string,
  task: string,
  leadId: number | null = null,
  providerOverride?: string,
  modelOverride?: string | null
): Promise<{ text: string; provider: string; model: string }> {
  const cfg = getAppConfig();
  const db = loadDb();

  if (cfg.aiBrainMode === 'manual') {
    throw new Error('MANUAL_MODE_ACTIVE');
  }

  const normalizedOverride =
    providerOverride === 'custom_openai' ? 'custom' : providerOverride;
  const provider =
    normalizedOverride &&
    (normalizedOverride === 'gemini' ||
      normalizedOverride === 'groq' ||
      normalizedOverride === 'openrouter' ||
      normalizedOverride === 'custom')
      ? normalizedOverride
      : cfg.standaloneProvider;
  const meta = STANDALONE_PROVIDER_META[provider];
  const model = (modelOverride || '').trim() || cfg.standaloneModel.trim() || meta.defaultModel;
  const apiKey = cfg.standaloneApiKey.trim();

  if (!apiKey && provider !== 'custom') {
    throw new Error(`Add your free ${meta.label} API key in Settings (or switch Home AI toggle to Manual).`);
  }

  const start = performance.now();
  let text = '';
  let ok = false;
  let errMsg: string | null = null;

  try {
    if (provider === 'gemini') {
      const url = `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(
        model
      )}:generateContent?key=${encodeURIComponent(apiKey)}`;
      const res = await fetch(url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          systemInstruction: { parts: [{ text: systemPrompt }] },
          contents: [{ role: 'user', parts: [{ text: prompt }] }],
          generationConfig: { temperature: 0.5 },
        }),
      });
      if (!res.ok) {
        const body = await res.text();
        throw new Error(`Gemini error (${res.status}): ${body.slice(0, 180)}`);
      }
      const data = (await res.json()) as {
        candidates?: Array<{ content?: { parts?: Array<{ text?: string }> } }>;
      };
      text = data.candidates?.[0]?.content?.parts?.[0]?.text?.trim() || '';
    } else {
      const baseUrl =
        provider === 'groq'
          ? 'https://api.groq.com/openai/v1'
          : provider === 'openrouter'
            ? 'https://openrouter.ai/api/v1'
            : cfg.standaloneCustomBaseUrl.trim().replace(/\/+$/, '');
      if (!baseUrl) {
        throw new Error('Configure the Custom OpenAI-compatible base URL in Settings.');
      }
      const headers: Record<string, string> = { 'Content-Type': 'application/json' };
      if (apiKey) headers.Authorization = `Bearer ${apiKey}`;
      const res = await fetch(`${baseUrl}/chat/completions`, {
        method: 'POST',
        headers,
        body: JSON.stringify({
          model,
          messages: [
            { role: 'system', content: systemPrompt },
            { role: 'user', content: prompt },
          ],
          temperature: 0.5,
        }),
      });
      if (!res.ok) {
        const body = await res.text();
        throw new Error(`${meta.label} error (${res.status}): ${body.slice(0, 180)}`);
      }
      const data = (await res.json()) as {
        choices?: Array<{ message?: { content?: string } }>;
      };
      text = data.choices?.[0]?.message?.content?.trim() || '';
    }

    if (!text) throw new Error(`${meta.label} returned an empty response.`);
    ok = true;
    return { text, provider, model };
  } catch (err) {
    errMsg = err instanceof Error ? err.message : String(err);
    throw err;
  } finally {
    db.aiRuns.unshift({
      id: db.nextId.aiRun++,
      provider,
      model,
      task,
      lead_id: leadId,
      latency_ms: Math.round(performance.now() - start),
      success: ok,
      error: errMsg,
      created_at: nowIso(),
    });
    if (db.aiRuns.length > 60) db.aiRuns = db.aiRuns.slice(0, 60);
    saveDb(db);
  }
}

function buildSalesPrompt(lead: StandaloneLead, services: StandaloneService[], goal: string): string {
  const svcList = services
    .filter((s) => s.active)
    .map(
      (s) =>
        `- ${s.name}: target ₹${s.target_price_inr}/$${s.target_price_usd}, floor ₹${s.floor_price_inr}/$${s.floor_price_usd}, max discount ${s.max_discount_pct}%, delivery ${s.delivery_days}d`
    )
    .join('\n');
  return [
    `Goal: ${goal}`,
    `Business: ${lead.business_name}`,
    lead.contact_name ? `Contact: ${lead.contact_name}` : '',
    lead.city ? `City: ${lead.city}` : '',
    lead.category ? `Category: ${lead.category}` : '',
    lead.website ? `Website: ${lead.website}` : '',
    lead.notes ? `Notes: ${lead.notes}` : '',
    `Language: ${lead.language || 'English'} (reply in same language; support Hindi/Hinglish naturally if requested)`,
    `Currency: ${lead.currency || 'INR'}`,
    '',
    'Services & Guardrails (NEVER quote below floor price):',
    svcList,
  ]
    .filter(Boolean)
    .join('\n');
}

function computeOverview(db: StandaloneDb) {
  const totalLeads = db.leads.length;
  const outbound = db.messages.filter((m) => m.direction === 'outbound');
  const todayStr = new Date().toISOString().slice(0, 10);
  const sentToday = outbound.filter((m) => m.created_at.startsWith(todayStr)).length;
  const replies = db.messages.filter((m) => m.direction === 'inbound').length;
  const meetings = db.leads.filter((l) => l.status === 'meeting_scheduled').length;
  const won = db.leads.filter((l) => l.status === 'won');
  const revInr = won
    .filter((l) => l.currency !== 'USD')
    .reduce((acc, l) => acc + (Number(l.deal_value) || 0), 0);
  const revUsd = won
    .filter((l) => l.currency === 'USD')
    .reduce((acc, l) => acc + (Number(l.deal_value) || 0), 0);
  const pendingApprovals = db.approvals.filter((a) => a.status === 'pending').length;

  return {
    total_leads: totalLeads,
    outreach_sent_total: outbound.length,
    outreach_sent_today: sentToday,
    replies_received: replies,
    meetings_booked: meetings,
    deals_closed: won.length,
    revenue_inr: revInr,
    revenue_usd: revUsd,
    pending_approvals: pendingApprovals,
    recent_activity: db.activity.slice(0, 20),
    rate_warning:
      sentToday >= db.settings.daily_send_limit
        ? `Daily outreach limit (${db.settings.daily_send_limit}) reached on-device.`
        : null,
  };
}

/** Route any /api/* request locally when running in Mode B (Standalone On-Device APK) */
export async function handleStandaloneRequest<T>(
  method: string,
  path: string,
  body?: unknown,
  params?: Record<string, string | number | boolean | undefined | null>
): Promise<T> {
  const cleanPath = path.split('?')[0].replace(/\/+$/, '') || '/';
  const verb = method.toUpperCase();
  const db = loadDb();
  const cfg = getAppConfig();

  // Health & Auth
  if (cleanPath === '/health') {
    return {
      status: 'ok',
      mode: 'standalone',
      version: '1.0.0-zcae',
    } as T;
  }

  if (cleanPath === '/auth/status') {
    return {
      password_enabled: false,
      authenticated: true,
      is_localhost: true,
      mode: 'standalone',
    } as T;
  }

  // Settings
  if (cleanPath === '/settings') {
    if (verb === 'GET') {
      return { settings: db.settings, mode: 'standalone' } as T;
    }
    if (verb === 'PUT' || verb === 'PATCH') {
      const raw = (body as Record<string, unknown>) || {};
      const nested = raw.settings && typeof raw.settings === 'object' ? (raw.settings as Record<string, unknown>) : raw;
      db.settings = { ...db.settings, ...nested };
      saveDb(db);
      return { settings: db.settings } as T;
    }
  }

  if (cleanPath === '/settings/pause' && verb === 'POST') {
    const payload = (body as { paused?: boolean }) || {};
    const paused = Boolean(payload.paused);
    db.settings.outreach_paused = paused;
    logActivity(db, 'system', paused ? 'Outreach paused (on-device)' : 'Outreach resumed (on-device)');
    saveDb(db);
    return { ok: true, outreach_paused: paused } as T;
  }

  if (cleanPath === '/settings/secrets' && (verb === 'PUT' || verb === 'PATCH')) {
    return { ok: true, message: 'Secrets are backend-only. In Mode B, set your AI key under App Mode above.' } as T;
  }

  if (cleanPath === '/settings/alerts/test' && verb === 'POST') {
    return { ok: true, message: 'In-app alerts active on-device. Telegram/Email alerts require Mode A backend.' } as T;
  }

  if (cleanPath === '/outreach/pause' && verb === 'POST') {
    db.settings.outreach_paused = true;
    logActivity(db, 'system', 'Outreach paused (on-device)');
    saveDb(db);
    return { ok: true, outreach_paused: true } as T;
  }

  if (cleanPath === '/outreach/resume' && verb === 'POST') {
    db.settings.outreach_paused = false;
    logActivity(db, 'system', 'Outreach resumed (on-device)');
    saveDb(db);
    return { ok: true, outreach_paused: false } as T;
  }

  // Analytics
  if (cleanPath === '/analytics/overview') {
    return computeOverview(db) as T;
  }
  if (cleanPath === '/analytics/by-service') {
    const rows = db.services.map((svc) => {
      const leads = db.leads.filter((l) => l.recommended_service_id === svc.id);
      const won = leads.filter((l) => l.status === 'won');
      return {
        service_id: svc.id,
        service_name: svc.name,
        leads: leads.length,
        sent: leads.filter((l) => ['contacted', 'replied', 'negotiating', 'meeting_scheduled', 'won'].includes(l.status)).length,
        replies: leads.filter((l) => ['replied', 'negotiating', 'meeting_scheduled', 'won'].includes(l.status)).length,
        meetings: leads.filter((l) => ['meeting_scheduled', 'won'].includes(l.status)).length,
        deals_won: won.length,
        revenue_inr: won.filter((l) => l.currency !== 'USD').reduce((a, b) => a + (b.deal_value || 0), 0),
        revenue_usd: won.filter((l) => l.currency === 'USD').reduce((a, b) => a + (b.deal_value || 0), 0),
      };
    });
    return { items: rows } as T;
  }
  if (cleanPath === '/analytics/by-strategy') {
    return {
      items: [
        {
          strategy: 'Direct Value Pitch',
          leads: db.leads.length,
          sent: db.messages.filter((m) => m.direction === 'outbound').length,
          replies: db.messages.filter((m) => m.direction === 'inbound').length,
          meetings: db.leads.filter((l) => l.status === 'meeting_scheduled').length,
          deals_won: db.leads.filter((l) => l.status === 'won').length,
        },
      ],
    } as T;
  }

  // Services
  if (cleanPath === '/services') {
    if (verb === 'GET') {
      return { items: db.services } as T;
    }
    if (verb === 'POST') {
      const p = (body as Partial<StandaloneService>) || {};
      const item: StandaloneService = {
        id: db.nextId.service++,
        name: p.name || 'New Service',
        category: p.category || 'custom',
        description: p.description || '',
        target_price_inr: Number(p.target_price_inr) || 20000,
        floor_price_inr: Number(p.floor_price_inr) || 12000,
        target_price_usd: Number(p.target_price_usd) || 350,
        floor_price_usd: Number(p.floor_price_usd) || 200,
        max_discount_pct: Number(p.max_discount_pct) || 15,
        delivery_days: Number(p.delivery_days) || 10,
        pitch_points: Array.isArray(p.pitch_points) ? p.pitch_points : [],
        objection_scripts: p.objection_scripts || {},
        active: p.active ?? true,
      };
      db.services.push(item);
      logActivity(db, 'service', `Added service "${item.name}"`);
      saveDb(db);
      return item as T;
    }
  }
  const svcMatch = cleanPath.match(/^\/services\/(\d+)$/);
  if (svcMatch) {
    const id = Number(svcMatch[1]);
    const idx = db.services.findIndex((s) => s.id === id);
    if (idx === -1) throw new Error('Service not found');
    if (verb === 'PUT' || verb === 'PATCH') {
      db.services[idx] = { ...db.services[idx], ...(body as Partial<StandaloneService>), id };
      saveDb(db);
      return db.services[idx] as T;
    }
    if (verb === 'DELETE') {
      db.services.splice(idx, 1);
      saveDb(db);
      return undefined as T;
    }
  }

  // PDF Upload (client-side pdfjs-dist extraction!)
  if (cleanPath === '/leads/upload-pdf' && verb === 'POST') {
    const fd = body as FormData;
    const file = fd?.get?.('file');
    if (!(file instanceof File)) {
      throw new Error('Please choose a valid PDF file.');
    }
    const parsed = await extractLeadsFromPdf(file);
    let added = 0;
    let skipped = 0;
    const existingEmails = new Set(db.leads.map((l) => (l.email || '').toLowerCase()).filter(Boolean));
    const existingPhones = new Set(db.leads.map((l) => normalizePhone(l.phone)).filter(Boolean));

    for (const row of parsed) {
      const em = (row.email || '').toLowerCase();
      const ph = normalizePhone(row.phone);
      if ((em && existingEmails.has(em)) || (ph && existingPhones.has(ph))) {
        skipped++;
        continue;
      }
      const lead: StandaloneLead = {
        id: db.nextId.lead++,
        business_name: row.business_name || 'Local Business',
        contact_name: null,
        category: null,
        city: null,
        email: row.email || null,
        phone: row.phone || null,
        website: row.website || null,
        notes: row.notes || null,
        language: db.settings.default_language || 'English',
        status: 'new',
        opted_out: false,
        source_file: file.name,
        deal_value: 0,
        currency: db.settings.default_currency || 'INR',
        recommended_service_id: db.services[0]?.id ?? null,
        strategy_summary: null,
        strategy_pitch: null,
        strategy_hook: null,
        created_at: nowIso(),
        updated_at: nowIso(),
      };
      db.leads.unshift(lead);
      if (em) existingEmails.add(em);
      if (ph) existingPhones.add(ph);
      added++;
    }
    logActivity(db, 'pdf', `Imported ${added} lead(s) from ${file.name}${skipped ? ` (${skipped} duplicates skipped)` : ''}`);
    saveDb(db);
    return {
      filename: file.name,
      leads_created: added,
      duplicates_skipped: skipped,
      total_extracted: parsed.length,
    } as T;
  }

  // Leads CRUD
  if (cleanPath === '/leads') {
    if (verb === 'GET') {
      const q = String(params?.search || params?.q || '').toLowerCase().trim();
      const st = String(params?.status || '').toLowerCase().trim();
      let items = [...db.leads];
      if (q) {
        items = items.filter((l) =>
          [l.business_name, l.email, l.phone, l.city, l.category].some((f) =>
            (f || '').toLowerCase().includes(q)
          )
        );
      }
      if (st && st !== 'all') {
        items = items.filter((l) => l.status === st);
      }
      return { items, total: items.length } as T;
    }
    if (verb === 'POST') {
      const p = (body as Partial<StandaloneLead>) || {};
      const lead: StandaloneLead = {
        id: db.nextId.lead++,
        business_name: p.business_name || 'New Lead',
        contact_name: p.contact_name || null,
        category: p.category || null,
        city: p.city || null,
        email: p.email || null,
        phone: p.phone || null,
        website: p.website || null,
        notes: p.notes || null,
        language: p.language || db.settings.default_language || 'English',
        status: p.status || 'new',
        opted_out: false,
        source_file: p.source_file || 'manual',
        deal_value: Number(p.deal_value) || 0,
        currency: p.currency || db.settings.default_currency || 'INR',
        recommended_service_id: p.recommended_service_id || db.services[0]?.id || null,
        strategy_summary: null,
        strategy_pitch: null,
        strategy_hook: null,
        created_at: nowIso(),
        updated_at: nowIso(),
      };
      db.leads.unshift(lead);
      logActivity(db, 'lead', `Added lead "${lead.business_name}"`, lead.id);
      saveDb(db);
      return lead as T;
    }
  }

  const leadStrategyMatch = cleanPath.match(/^\/leads\/(\d+)\/(?:strategy|process)$/);
  if (leadStrategyMatch && verb === 'POST') {
    const id = Number(leadStrategyMatch[1]);
    const lead = db.leads.find((l) => l.id === id);
    if (!lead) throw new Error('Lead not found');

    const prompt = buildSalesPrompt(
      lead,
      db.services,
      'Analyze this business and write a crisp, high-converting sales strategy, recommended service, opening hook, and short first WhatsApp/email outreach message.'
    );
    const sys = 'You are ZCAE, a concise, ethical senior sales executive. Never invent fake proof. Match the requested language.';

    if (cfg.aiBrainMode === 'manual') {
      return {
        manual_handoff: true,
        prompt,
        lead_id: lead.id,
        message: 'Manual AI mode is active. Copy this prompt to ChatGPT/Gemini and paste the response.',
      } as T;
    }

    const aiRes = await callStandaloneAi(prompt, sys, 'strategy', lead.id);
    lead.strategy_summary = aiRes.text;
    lead.strategy_pitch = aiRes.text.slice(0, 480);
    lead.strategy_hook = aiRes.text.split('\n').find((line) => line.trim().length > 12) || aiRes.text.slice(0, 140);
    lead.status = lead.status === 'new' ? 'researched' : lead.status;
    lead.updated_at = nowIso();

    // Queue an initial outreach approval draft automatically
    const msgBody = aiRes.text.slice(0, 700);
    const approval: StandaloneApproval = {
      id: db.nextId.approval++,
      lead_id: lead.id,
      message_id: null,
      kind: 'initial_outreach',
      reason: 'Draft-and-approve gate for first outreach',
      channel: lead.phone ? 'whatsapp_click' : 'gmail',
      proposed_subject: `Quick idea for ${lead.business_name}`,
      proposed_body: msgBody,
      status: 'pending',
      created_at: nowIso(),
      resolved_at: null,
    };
    db.approvals.unshift(approval);
    logActivity(db, 'strategy', `AI (${aiRes.provider}) prepared strategy for ${lead.business_name}`, lead.id);
    saveDb(db);
    return { lead, strategy: aiRes.text, approval, provider: aiRes.provider, model: aiRes.model } as T;
  }

  const leadMatch = cleanPath.match(/^\/leads\/(\d+)$/);
  if (leadMatch) {
    const id = Number(leadMatch[1]);
    const idx = db.leads.findIndex((l) => l.id === id);
    if (idx === -1) throw new Error('Lead not found');
    if (verb === 'GET') {
      return {
        ...db.leads[idx],
        messages: db.messages.filter((m) => m.lead_id === id),
        approvals: db.approvals.filter((a) => a.lead_id === id),
      } as T;
    }
    if (verb === 'PUT' || verb === 'PATCH') {
      db.leads[idx] = { ...db.leads[idx], ...(body as Partial<StandaloneLead>), id, updated_at: nowIso() };
      saveDb(db);
      return db.leads[idx] as T;
    }
    if (verb === 'DELETE') {
      db.leads.splice(idx, 1);
      db.messages = db.messages.filter((m) => m.lead_id !== id);
      db.approvals = db.approvals.filter((a) => a.lead_id !== id);
      saveDb(db);
      return undefined as T;
    }
  }

  // Approvals
  if (cleanPath === '/approvals' && verb === 'GET') {
    const status = String(params?.status || '').toLowerCase();
    const items = (status && status !== 'all'
      ? db.approvals.filter((a) => a.status === status)
      : db.approvals
    ).map((a) => {
      const lead = db.leads.find((l) => l.id === a.lead_id);
      return {
        ...a,
        business_name: lead?.business_name || `Lead #${a.lead_id}`,
        email: lead?.email || null,
        phone: lead?.phone || null,
      };
    });
    return { items } as T;
  }

  const approvalAction = cleanPath.match(/^\/approvals\/(\d+)\/(approve|reject|edit-approve)$/);
  if (approvalAction && verb === 'POST') {
    const id = Number(approvalAction[1]);
    const action = approvalAction[2];
    const ap = db.approvals.find((a) => a.id === id);
    if (!ap) throw new Error('Approval not found');
    const lead = db.leads.find((l) => l.id === ap.lead_id);
    const payload = (body as { body?: string; subject?: string }) || {};
    if (action === 'reject') {
      ap.status = 'rejected';
      ap.resolved_at = nowIso();
      logActivity(db, 'approval', `Rejected draft for ${lead?.business_name || 'lead'}`, ap.lead_id);
      saveDb(db);
      return ap as T;
    }
    ap.proposed_body = payload.body ?? ap.proposed_body;
    ap.proposed_subject = payload.subject ?? ap.proposed_subject;
    ap.status = action === 'edit-approve' ? 'edited_approved' : 'approved';
    ap.resolved_at = nowIso();

    const waUrl = ap.channel.includes('whatsapp') ? buildWaUrl(lead?.phone || null, ap.proposed_body) : null;
    const msg: StandaloneMessage = {
      id: db.nextId.message++,
      lead_id: ap.lead_id,
      direction: 'outbound',
      channel: ap.channel,
      subject: ap.proposed_subject,
      body: ap.proposed_body,
      status: 'approved',
      external_url: waUrl,
      created_at: nowIso(),
    };
    db.messages.unshift(msg);
    if (lead && lead.status === 'researched') lead.status = 'contacted';
    logActivity(db, 'approval', `Approved ${ap.channel} message for ${lead?.business_name || 'lead'}`, ap.lead_id);
    saveDb(db);
    return { approval: ap, message: msg, external_url: waUrl } as T;
  }

  const leadOptOutMatch = cleanPath.match(/^\/leads\/(\d+)\/opt-out$/);
  if (leadOptOutMatch && verb === 'POST') {
    const id = Number(leadOptOutMatch[1]);
    const lead = db.leads.find((l) => l.id === id);
    if (!lead) throw new Error('Lead not found');
    lead.opted_out = true;
    lead.status = 'opted_out';
    lead.updated_at = nowIso();
    logActivity(db, 'opt_out', `Opted out ${lead.business_name}`, lead.id);
    saveDb(db);
    return lead as T;
  }

  // Messages / Threads
  if (cleanPath === '/messages' && verb === 'GET') {
    const leadFilter = params?.lead_id ? Number(params.lead_id) : null;
    const items = leadFilter ? db.messages.filter((m) => m.lead_id === leadFilter) : db.messages;
    return { items } as T;
  }

  if (cleanPath === '/messages/threads' || cleanPath === '/conversations') {
    const leadIds = Array.from(new Set(db.messages.map((m) => m.lead_id)));
    const items = leadIds.map((lid) => {
      const lead = db.leads.find((l) => l.id === lid);
      const msgs = db.messages.filter((m) => m.lead_id === lid);
      return {
        lead_id: lid,
        business_name: lead?.business_name || `Lead #${lid}`,
        email: lead?.email || null,
        phone: lead?.phone || null,
        status: lead?.status || 'new',
        opted_out: lead?.opted_out || false,
        last_message: msgs[0] || null,
        message_count: msgs.length,
        messages: msgs,
      };
    });
    return { items } as T;
  }

  if (cleanPath === '/messages/draft' && verb === 'POST') {
    const p = (body as { lead_id: number; channel?: string; body?: string; subject?: string }) || {};
    const lead = db.leads.find((l) => l.id === Number(p.lead_id));
    if (!lead) throw new Error('Lead not found');
    const channel = p.channel || (lead.phone ? 'whatsapp_click' : 'gmail');
    let draftBody = (p.body || '').trim();
    if (!draftBody) {
      if (cfg.standaloneApiKey || cfg.standaloneProvider === 'custom') {
        try {
          const prompt = buildSalesPrompt(
            lead,
            db.services,
            `Write a concise, friendly ${channel} outreach message ready to send. Return ONLY the message text.`
          );
          const aiRes = await callStandaloneAi(
            prompt,
            'You are ZCAE, a concise, professional sales executive.',
            'draft',
            lead.id
          );
          draftBody = aiRes.text.trim();
        } catch {
          // Fall back to deterministic template draft below
        }
      }
      if (!draftBody) {
        draftBody = `Hi ${lead.contact_name || lead.business_name}, I noticed ${lead.business_name}${lead.city ? ` in ${lead.city}` : ''} and would love to share a quick, practical idea to help grow your inquiries online. Open to a brief chat this week?`;
      }
    }
    const waUrl = channel.includes('whatsapp') ? buildWaUrl(lead.phone, draftBody) : null;
    const msg: StandaloneMessage = {
      id: db.nextId.message++,
      lead_id: lead.id,
      direction: 'outbound',
      channel,
      subject: p.subject || `Idea for ${lead.business_name}`,
      body: draftBody,
      status: 'draft',
      external_url: waUrl,
      created_at: nowIso(),
    };
    db.messages.unshift(msg);
    logActivity(db, 'message', `Created ${channel} draft for ${lead.business_name}`, lead.id);
    saveDb(db);
    return { ...msg, message: msg } as T;
  }

  const msgSendMatch = cleanPath.match(/^\/messages\/(\d+)\/send$/);
  if (msgSendMatch && verb === 'POST') {
    const id = Number(msgSendMatch[1]);
    const msg = db.messages.find((m) => m.id === id);
    if (!msg) throw new Error('Message not found');
    const lead = db.leads.find((l) => l.id === msg.lead_id);
    msg.status = 'sent';
    if (msg.channel.includes('whatsapp') && lead?.phone && !msg.external_url) {
      msg.external_url = buildWaUrl(lead.phone, msg.body);
    }
    if (lead && lead.status === 'new') lead.status = 'contacted';
    logActivity(db, 'message', `Marked ${msg.channel} message ready/sent for ${lead?.business_name || 'lead'}`, msg.lead_id);
    saveDb(db);
    return { ...msg, message: msg, external_url: msg.external_url } as T;
  }

  if ((cleanPath === '/messages/inbound' || cleanPath === '/messages/inbound/simulate') && verb === 'POST') {
    const p = (body as { lead_id: number; body: string; channel?: string }) || {};
    const lead = db.leads.find((l) => l.id === Number(p.lead_id));
    if (!lead) throw new Error('Lead not found');
    const msg: StandaloneMessage = {
      id: db.nextId.message++,
      lead_id: lead.id,
      direction: 'inbound',
      channel: p.channel || 'whatsapp_click',
      subject: null,
      body: p.body || '',
      status: 'received',
      external_url: null,
      created_at: nowIso(),
    };
    db.messages.unshift(msg);
    if (isOptOutText(p.body || '')) {
      lead.opted_out = true;
      lead.status = 'opted_out';
      logActivity(db, 'opt_out', `Auto-flagged opt-out for ${lead.business_name}`, lead.id);
    } else if (lead.status === 'new' || lead.status === 'contacted' || lead.status === 'researched') {
      lead.status = 'replied';
      logActivity(db, 'reply', `Logged reply from ${lead.business_name}`, lead.id);
    }
    saveDb(db);
    return { message: msg, opted_out: lead.opted_out } as T;
  }

  // AI Hub endpoints
  if (cleanPath === '/ai/providers') {
    const settingsBag = db.settings as unknown as Record<string, unknown>;
    const storedOrder = Array.isArray(settingsBag.ai_fallback_order)
      ? (settingsBag.ai_fallback_order as string[])
      : [cfg.standaloneProvider === 'custom' ? 'custom_openai' : cfg.standaloneProvider];

    if (verb === 'PUT' || verb === 'PATCH') {
      const p = (body as Record<string, unknown>) || {};
      if (typeof p.preferred_provider === 'string') {
        settingsBag.preferred_ai_provider = p.preferred_provider.trim().toLowerCase() || null;
      }
      if (Array.isArray(p.fallback_order)) {
        settingsBag.ai_fallback_order = p.fallback_order.map((x) => String(x));
      }
      for (const k of [
        'gemini_model',
        'groq_model',
        'openrouter_model',
        'custom_openai_base_url',
        'custom_openai_model',
        'ollama_base_url',
        'ollama_model',
      ]) {
        if (typeof p[k] === 'string') {
          settingsBag[k] = p[k];
        }
      }
      saveDb(db);
    }

    const activeOrder = Array.isArray(settingsBag.ai_fallback_order)
      ? (settingsBag.ai_fallback_order as string[])
      : storedOrder;
    const rawPreferred =
      typeof settingsBag.preferred_ai_provider === 'string' && settingsBag.preferred_ai_provider
        ? settingsBag.preferred_ai_provider
        : null;
    const defaultStandaloneName =
      cfg.standaloneProvider === 'custom' ? 'custom_openai' : cfg.standaloneProvider;
    const preferredProvider =
      rawPreferred && rawPreferred !== 'chatgpt_oauth'
        ? rawPreferred
        : defaultStandaloneName;
    const providerIds = ['gemini', 'groq', 'openrouter', 'custom'] as const;
    const chatgptEntry = {
      name: 'chatgpt_oauth',
      type: 'chatgpt_oauth',
      display_name: 'ChatGPT (Official Sign in)',
      label: 'ChatGPT (Official Sign in)',
      model: 'gpt-5',
      base_url: 'https://api.openai.com/v1',
      configured: false,
      has_api_key: false,
      requires_api_key: false,
      enabled: false,
      priority: 0,
      connection_state: 'not_connected',
      requires_approval: false,
      approval_url: 'https://openai.com/form/sign-in-with-chatgpt-interest/',
      eligibility_note:
        'Official OpenAI Sign in with ChatGPT (OAuth 2.0 + PKCE) requires the connected local backend runtime (Mode A) for encrypted token storage. No API key is ever requested.',
      has_plan_usage_scope: false,
      plan_type: null,
      account_email: null,
      capabilities: ['chat', 'streaming', 'oauth', 'no_api_key'],
      mode: 'on-device',
    };
    const mapped = [
      chatgptEntry,
      ...providerIds.map((id, idx) => {
        const name = id === 'custom' ? 'custom_openai' : id;
        const modelKey = `${name}_model`;
        const baseUrlKey = `${name}_base_url`;
        const orderIdx = activeOrder.indexOf(name);
        return {
          name,
          type: name,
          display_name: STANDALONE_PROVIDER_META[id].label,
          label: STANDALONE_PROVIDER_META[id].label,
          model: String(settingsBag[modelKey] || STANDALONE_PROVIDER_META[id].defaultModel),
          base_url: String(settingsBag[baseUrlKey] || ''),
          configured: id === cfg.standaloneProvider && Boolean(cfg.standaloneApiKey || id === 'custom'),
          has_api_key: id === cfg.standaloneProvider && Boolean(cfg.standaloneApiKey),
          requires_api_key: true,
          enabled: orderIdx >= 0,
          priority: orderIdx >= 0 ? orderIdx + 1 : providerIds.length + idx + 1,
          capabilities: id === 'custom' ? ['chat', 'openai_compatible'] : ['chat', 'free_tier'],
          mode: 'on-device',
        };
      }),
      {
        name: 'manual_handoff',
        type: 'manual_handoff',
        display_name: 'Manual AI Handoff (Browser)',
        label: 'Manual AI Handoff (Browser)',
        model: 'external-browser',
        base_url: null,
        configured: true,
        has_api_key: false,
        requires_api_key: false,
        enabled: true,
        priority: 99,
        capabilities: ['manual', 'free', 'no_api_key'],
        mode: 'on-device',
      },
    ];
    return {
      ok: true,
      mode: 'on-device',
      fallback_order: activeOrder,
      preferred_provider: preferredProvider,
      providers: mapped,
      items: mapped,
    } as T;
  }

  // Honest Mode B responses for Official ChatGPT OAuth (requires Mode A backend vault)
  if (cleanPath.startsWith('/oauth/chatgpt/')) {
    const notice =
      'Official OpenAI Sign in with ChatGPT (OAuth 2.0 + PKCE) requires the connected local backend runtime (Mode A) for encrypted server-side token storage.';
    const statusPayload = {
      state: 'not_connected',
      provider: 'chatgpt',
      configured: false,
      mode: 'standalone',
      account_email: null,
      plan_type: null,
      eligible: null,
      eligibility_note: notice,
      granted_scopes: [],
      has_plan_usage_scope: false,
      expires_at: null,
      earliest_refresh_at: null,
      last_verified_at: null,
      last_error: null,
      requires_approval: false,
      approval_url: 'https://openai.com/form/sign-in-with-chatgpt-interest/',
      callback_url: null,
      standalone_notice: true,
    };
    if (cleanPath === '/oauth/chatgpt/status' || cleanPath === '/oauth/chatgpt/disconnect') {
      return statusPayload as T;
    }
    if (cleanPath === '/oauth/chatgpt/verify') {
      return { ok: false, models: [], status: statusPayload } as T;
    }
    throw new Error(notice);
  }

  // Mode B In-App AI Conversations (stored locally in standalone DB)
  if (cleanPath === '/ai/conversations' || cleanPath.startsWith('/ai/conversations/')) {
    const bag = db as unknown as Record<string, unknown>;
    if (!Array.isArray(bag.aiConversations)) bag.aiConversations = [];
    if (!Array.isArray(bag.aiChatMessages)) bag.aiChatMessages = [];
    const convs = bag.aiConversations as Array<Record<string, unknown>>;
    const msgs = bag.aiChatMessages as Array<Record<string, unknown>>;

    if (cleanPath === '/ai/conversations' && verb === 'GET') {
      const sorted = [...convs].sort((a, b) =>
        String(b.updated_at || '').localeCompare(String(a.updated_at || ''))
      );
      return { items: sorted, total: sorted.length } as T;
    }
    if (cleanPath === '/ai/conversations' && verb === 'POST') {
      const p = (body as Record<string, unknown>) || {};
      const now = nowIso();
      const conv = {
        id: `conv_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
        user_id: 'local-user',
        title: String(p.title || 'New chat').slice(0, 160),
        provider: p.provider ? String(p.provider) : null,
        model: p.model ? String(p.model) : null,
        system_prompt: p.system_prompt ? String(p.system_prompt) : null,
        created_at: now,
        updated_at: now,
      };
      convs.unshift(conv);
      saveDb(db);
      return conv as T;
    }
    const convId = decodeURIComponent(cleanPath.slice('/ai/conversations/'.length));
    const idx = convs.findIndex((c) => c.id === convId);
    if (idx < 0) throw new Error('Conversation not found.');
    if (verb === 'DELETE') {
      convs.splice(idx, 1);
      bag.aiChatMessages = msgs.filter((m) => m.conversation_id !== convId);
      saveDb(db);
      return { ok: true, deleted: true, id: convId } as T;
    }
    const convMsgs = msgs.filter((m) => m.conversation_id === convId);
    return { ...convs[idx], messages: convMsgs } as T;
  }

  if (cleanPath === '/ai/chat' && verb === 'POST') {
    const p = (body as Record<string, unknown>) || {};
    const provider = String(
      p.provider ||
        (db.settings as unknown as Record<string, unknown>).preferred_ai_provider ||
        (cfg.standaloneProvider === 'custom' ? 'custom_openai' : cfg.standaloneProvider)
    );
    const message = String(p.message || '').trim();
    if (!message) throw new Error('Message is required.');

    if (provider === 'chatgpt_oauth') {
      throw new Error(
        'ChatGPT OAuth is not connected in On-Device Mode (Mode B). Switch to Mode A (Connected Backend) in Settings to connect your ChatGPT account officially.'
      );
    }

    const bag = db as unknown as Record<string, unknown>;
    if (!Array.isArray(bag.aiConversations)) bag.aiConversations = [];
    if (!Array.isArray(bag.aiChatMessages)) bag.aiChatMessages = [];
    const convs = bag.aiConversations as Array<Record<string, unknown>>;
    const msgs = bag.aiChatMessages as Array<Record<string, unknown>>;
    const now = nowIso();

    let conv = p.conversation_id ? convs.find((c) => c.id === String(p.conversation_id)) : undefined;
    if (!conv) {
      conv = {
        id: `conv_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`,
        user_id: 'local-user',
        title: message.slice(0, 60) || 'New chat',
        provider,
        model: p.model ? String(p.model) : null,
        system_prompt: p.system_prompt ? String(p.system_prompt) : null,
        created_at: now,
        updated_at: now,
      };
      convs.unshift(conv);
    } else {
      conv.updated_at = now;
      conv.provider = provider;
    }

    const userMsg = {
      id: `msg_u_${Date.now()}`,
      conversation_id: conv.id,
      user_id: 'local-user',
      role: 'user',
      content: message,
      provider,
      model: p.model ? String(p.model) : null,
      status: 'completed',
      created_at: now,
    };
    if (!p.retry_message_id) {
      msgs.push(userMsg);
    }

    const startMs = Date.now();
    let replyText = '';
    if (provider === 'manual_handoff') {
      replyText = `Ready for Manual AI handoff! Copy your prompt and open Gemini or ChatGPT from the Home screen switch, then paste the reply right back into ZCAE.`;
    } else {
      const aiRes = await callStandaloneAi(
        message,
        String(p.system_prompt || 'You are ZCAE, a helpful, concise executive AI assistant.'),
        'chat',
        null,
        provider,
        p.model ? String(p.model) : null
      );
      replyText = aiRes.text;
    }
    const latency = Date.now() - startMs;
    const assistantMsg = {
      id: `msg_a_${Date.now()}`,
      conversation_id: conv.id,
      user_id: 'local-user',
      role: 'assistant',
      content: replyText,
      provider,
      model: p.model ? String(p.model) : cfg.standaloneModel,
      status: 'completed',
      latency_ms: latency,
      created_at: nowIso(),
    };
    msgs.push(assistantMsg);
    saveDb(db);
    return {
      conversation: conv,
      user_message: userMsg,
      assistant_message: assistantMsg,
      provider,
      model: String(assistantMsg.model || ''),
      latency_ms: latency,
    } as T;
  }

  if (cleanPath === '/ai/runs') {
    return { items: db.aiRuns } as T;
  }

  if (cleanPath === '/ai/manual-handoff/import' && verb === 'POST') {
    const p =
      (body as {
        lead_id?: number | string;
        raw_response?: string;
        response?: string;
        text?: string;
        target?: string;
      }) || {};
    const leadId = p.lead_id ? Number(p.lead_id) : null;
    const text = (p.raw_response || p.response || p.text || '').trim();
    if (!leadId || !text) throw new Error('Lead and pasted AI response are required.');
    const lead = db.leads.find((l) => l.id === leadId);
    if (!lead) throw new Error('Lead not found');
    lead.strategy_summary = text;
    lead.strategy_pitch = text.slice(0, 480);
    lead.strategy_hook = text.split('\n').find((line) => line.trim().length > 10) || text.slice(0, 140);
    lead.status = lead.status === 'new' ? 'researched' : lead.status;
    lead.updated_at = nowIso();
    const ap: StandaloneApproval = {
      id: db.nextId.approval++,
      lead_id: lead.id,
      message_id: null,
      kind: 'manual_ai_import',
      reason: `Imported from ${p.target || 'external AI'}`,
      channel: lead.phone ? 'whatsapp_click' : 'gmail',
      proposed_subject: `Quick idea for ${lead.business_name}`,
      proposed_body: text.slice(0, 900),
      status: 'pending',
      created_at: nowIso(),
      resolved_at: null,
    };
    db.approvals.unshift(ap);
    logActivity(db, 'strategy', `Imported Manual AI strategy for ${lead.business_name}`, lead.id);
    saveDb(db);
    return { ok: true, lead, approval: ap } as T;
  }

  if ((cleanPath === '/ai/handoff' || cleanPath === '/ai/manual-handoff/build') && verb === 'POST') {
    const p = (body as { lead_id?: number | string; goal?: string; prompt?: string; task_type?: string }) || {};
    const lead = p.lead_id ? db.leads.find((l) => l.id === Number(p.lead_id)) : undefined;
    const taskType = p.task_type || 'strategy';
    const defaultGoal =
      taskType === 'reply'
        ? 'Write a helpful reply addressing any objections and proposing next steps.'
        : taskType === 'initial_outreach'
          ? 'Write a concise, personalized initial outreach message.'
          : 'Write a persuasive sales strategy and outreach pitch.';
    const prompt =
      p.prompt ||
      (lead
        ? buildSalesPrompt(lead, db.services, p.goal || defaultGoal)
        : 'You are ZCAE, a professional AI sales executive. Help me craft a concise outreach message.');
    return {
      prompt,
      chatgpt_url: 'https://chatgpt.com/',
      gemini_url: 'https://gemini.google.com/app',
      lead_id: lead ? String(lead.id) : null,
      task_type: taskType,
    } as T;
  }

  if (cleanPath === '/ai/generate' && verb === 'POST') {
    const p = (body as { prompt: string; system_prompt?: string; lead_id?: number; task?: string }) || {};
    const aiRes = await callStandaloneAi(
      p.prompt,
      p.system_prompt || 'You are ZCAE, a concise, professional sales executive.',
      p.task || 'draft',
      p.lead_id ?? null
    );
    return { text: aiRes.text, provider: aiRes.provider, model: aiRes.model } as T;
  }

  // Channel status stub for Settings / Conversations UI
  if (cleanPath === '/channels/baileys/status') {
    return {
      enabled: false,
      connected: false,
      status: 'backend_only',
      message: 'Baileys sidecar requires Mode A (Connected Backend). Use wa.me click-to-chat on-device.',
    } as T;
  }

  if (cleanPath === '/channels/status') {
    return {
      gmail: { configured: false, mode: 'mailto_intent' },
      whatsapp_click: { configured: true, mode: 'active' },
      whatsapp_baileys: { configured: false, enabled: false, mode: 'backend_only' },
      telegram_alert: { configured: false, mode: 'backend_only' },
    } as T;
  }

  throw new Error(`Standalone Mode B does not support ${verb} ${cleanPath}. Switch to Mode A (Connected Backend) in Settings.`);
}

/**
 * Concise snapshot of ZCAE's on-device CRM (leads, services, pipeline stages)
 * injected into ChatGPT's instructions so it acts as ZCAE's executive brain.
 */
export function getStandaloneExecutiveContext(): string {
  const db = loadDb();
  const stageCounts: Record<string, number> = {};
  for (const lead of db.leads) {
    const s = String(lead.status || 'new');
    stageCounts[s] = (stageCounts[s] || 0) + 1;
  }
  const activeServices = db.services
    .filter((s) => s.active)
    .slice(0, 8)
    .map((s) => s.name);
  const topLeads = db.leads.slice(0, 5).map((l) => {
    const bits = [l.business_name, l.category, l.city, `status:${l.status}`].filter(Boolean);
    return `- ${bits.join(' | ')}`;
  });

  const lines = [
    'You are ZCAE (Zero-Cost AI Executive), an autonomous sales & deal-closing assistant inside the ZCAE app.',
    `On-device CRM snapshot: ${db.leads.length} lead(s), ${db.approvals.length} approval item(s), stages=${JSON.stringify(stageCounts)}.`,
  ];
  if (activeServices.length > 0) {
    lines.push(`Services we offer: ${activeServices.join(', ')}.`);
  }
  if (topLeads.length > 0) {
    lines.push('Recent leads:\n' + topLeads.join('\n'));
  }
  lines.push(
    'Be concise, professional, and actionable. Help draft WhatsApp/email outreach, handle objections, plan follow-ups, and close deals. Never fabricate client facts.'
  );
  return lines.join('\n');
}

export function getStandaloneConversationMessages(
  conversationId?: string | null
): Array<{ role: 'user' | 'assistant' | 'system'; content: string }> {
  if (!conversationId) return [];
  const db = loadDb();
  const bag = db as unknown as Record<string, unknown>;
  const msgs = Array.isArray(bag.aiChatMessages)
    ? (bag.aiChatMessages as Array<Record<string, unknown>>)
    : [];
  return msgs
    .filter((m) => m.conversation_id === conversationId)
    .slice(-16)
    .map((m) => ({
      role: (m.role === 'assistant' || m.role === 'system' ? m.role : 'user') as
        | 'user'
        | 'assistant'
        | 'system',
      content: String(m.content || ''),
    }))
    .filter((m) => m.content.trim().length > 0);
}

export function recordStandaloneChatTurn(opts: {
  conversationId: string;
  userMessageId: string;
  assistantMessageId: string;
  userText: string;
  assistantText: string;
  provider: string;
  model: string;
  systemPrompt?: string | null;
}) {
  const db = loadDb();
  const bag = db as unknown as Record<string, unknown>;
  if (!Array.isArray(bag.aiConversations)) bag.aiConversations = [];
  if (!Array.isArray(bag.aiChatMessages)) bag.aiChatMessages = [];
  const convs = bag.aiConversations as Array<Record<string, unknown>>;
  const msgs = bag.aiChatMessages as Array<Record<string, unknown>>;
  const now = nowIso();

  let conv = convs.find((c) => c.id === opts.conversationId);
  if (!conv) {
    conv = {
      id: opts.conversationId,
      user_id: 'local-user',
      title: opts.userText.slice(0, 60) || 'New chat',
      provider: opts.provider,
      model: opts.model,
      system_prompt: opts.systemPrompt || null,
      created_at: now,
      updated_at: now,
    };
    convs.unshift(conv);
  } else {
    conv.updated_at = now;
    conv.provider = opts.provider;
    conv.model = opts.model;
  }

  const userMsg = {
    id: opts.userMessageId,
    conversation_id: opts.conversationId,
    user_id: 'local-user',
    role: 'user',
    content: opts.userText,
    provider: opts.provider,
    model: opts.model,
    status: 'completed',
    created_at: now,
  };
  const assistantMsg = {
    id: opts.assistantMessageId,
    conversation_id: opts.conversationId,
    user_id: 'local-user',
    role: 'assistant',
    content: opts.assistantText,
    provider: opts.provider,
    model: opts.model,
    status: 'completed',
    created_at: now,
  };
  msgs.push(userMsg, assistantMsg);
  saveDb(db);
  return { conv, userMsg, assistantMsg };
}

