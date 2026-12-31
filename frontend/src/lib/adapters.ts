import type {
  ActivityEvent,
  AiProviderConfig,
  AiProviderType,
  AnalyticsOverview,
  AppSettings,
  ApprovalCategory,
  ApprovalItem,
  ApprovalStatus,
  AuthStatus,
  ChannelStatusItem,
  ChannelType,
  ConversionRow,
  Currency,
  Deal,
  DealStage,
  Lead,
  LeadEnrichment,
  Message,
  OutreachEngineState,
  PdfIngestionJob,
  RateWarning,
  SalesStrategy,
  ServiceCatalogItem,
  SidecarStatus,
} from '../types/api';

type AnyRecord = Record<string, unknown>;

function asRecord(val: unknown): AnyRecord {
  return val && typeof val === 'object' && !Array.isArray(val) ? (val as AnyRecord) : {};
}

function asArray<T = unknown>(val: unknown): T[] {
  if (Array.isArray(val)) return val as T[];
  if (val && typeof val === 'object' && Array.isArray((val as { items?: unknown }).items)) {
    return (val as { items: T[] }).items;
  }
  return [];
}

function asStr(val: unknown, fallback = ''): string {
  return typeof val === 'string' ? val : val == null ? fallback : String(val);
}

function asOptStr(val: unknown): string | null {
  return typeof val === 'string' && val.length > 0 ? val : null;
}

function asNum(val: unknown, fallback = 0): number {
  const n = typeof val === 'number' ? val : Number(val);
  return Number.isFinite(n) ? n : fallback;
}

function asBool(val: unknown, fallback = false): boolean {
  return typeof val === 'boolean' ? val : fallback;
}

export function normalizeChannel(raw: unknown): ChannelType {
  const s = asStr(raw, 'gmail').toLowerCase();
  if (s === 'whatsapp_wame' || s === 'whatsapp_click') return 'whatsapp_click';
  if (s === 'whatsapp_baileys') return 'whatsapp_baileys';
  if (s === 'linkedin_dm') return 'linkedin_dm';
  if (s === 'instagram_dm') return 'instagram_dm';
  if (s === 'telegram_outreach' || s === 'telegram_stub') return 'telegram_stub';
  if (s === 'android_sms' || s === 'sms_stub') return 'sms_stub';
  return 'gmail';
}

export function normalizeLeadStage(raw: unknown): DealStage {
  const s = asStr(raw, 'new').toLowerCase();
  switch (s) {
    case 'strategized':
    case 'strategy_ready':
      return 'strategy_ready';
    case 'won':
    case 'closed_won':
      return 'closed_won';
    case 'lost':
    case 'closed_lost':
      return 'closed_lost';
    case 'outreach':
    case 'contacted':
      return 'contacted';
    case 'enriched':
    case 'researched':
      return 'enriched';
    case 'replied':
      return 'replied';
    case 'negotiating':
      return 'negotiating';
    case 'meeting_booked':
    case 'meeting_scheduled':
      return 'meeting_booked';
    case 'proposal_sent':
      return 'proposal_sent';
    case 'opted_out':
      return 'opted_out';
    case 'draft':
    case 'new':
    default:
      return 'new';
  }
}

export function toBackendLeadStatus(stage: DealStage): string {
  switch (stage) {
    case 'strategy_ready':
      return 'strategized';
    case 'closed_won':
      return 'won';
    case 'closed_lost':
      return 'lost';
    case 'negotiating':
    case 'proposal_sent':
      return 'replied';
    default:
      return stage;
  }
}

export function adaptAuthStatus(raw: unknown): AuthStatus {
  const r = asRecord(raw);
  const authEnabled =
    typeof r.auth_enabled === 'boolean' ? r.auth_enabled : asBool(r.password_enabled, false);
  const exposeWarning = asBool(r.expose_warning, false);
  const rawUser = r.user && typeof r.user === 'object' ? asRecord(r.user) : null;
  return {
    password_enabled: authEnabled,
    authenticated: asBool(r.authenticated, !authEnabled),
    is_localhost: typeof r.is_localhost === 'boolean' ? r.is_localhost : !exposeWarning,
    expose_warning: exposeWarning,
    allow_registration: typeof r.allow_registration === 'boolean' ? r.allow_registration : false,
    user: rawUser
      ? {
          id: asStr(rawUser.id, ''),
          username: asStr(rawUser.username, 'user'),
          email: asOptStr(rawUser.email),
          role: asStr(rawUser.role, 'user'),
          preferred_ai_provider: asOptStr(rawUser.preferred_ai_provider),
        }
      : null,
    session_expires_at: asOptStr(r.session_expires_at),
  };
}

export function adaptSettingsFromApi(raw: unknown, fallback: AppSettings): AppSettings {
  const r = asRecord(raw);
  // If backend returns nested AppSettings shape directly, merge cleanly.
  if (r.gmail || r.outreach || r.alerts) {
    return {
      gmail: { ...fallback.gmail, ...asRecord(r.gmail) },
      baileys: { ...fallback.baileys, ...asRecord(r.baileys) },
      alerts: { ...fallback.alerts, ...asRecord(r.alerts) },
      booking: { ...fallback.booking, ...asRecord(r.booking) },
      outreach: { ...fallback.outreach, ...asRecord(r.outreach) },
      security: { ...fallback.security, ...asRecord(r.security) },
    };
  }

  const s = asRecord(r.settings);
  const secrets = asRecord(r.secrets);
  const secretMeta = (key: string) => {
    const entry = asRecord(secrets[key]);
    return {
      isSet: asBool(entry.is_set, false),
      hint: asOptStr(entry.hint),
    };
  };

  const gmailAppPw = secretMeta('gmail_app_password');
  const gmailOauthSecret = secretMeta('gmail_oauth_client_secret');
  const gmailOauthRefresh = secretMeta('gmail_oauth_refresh_token');
  const gmailOauthAccess = secretMeta('gmail_oauth_access_token');
  const gmailOauthClientId = secretMeta('gmail_oauth_client_id');
  const telegramToken = secretMeta('telegram_bot_token');
  const telegramChatId = secretMeta('telegram_chat_id');
  const sidecarToken = secretMeta('wa_sidecar_token');
  const gmailAddressMeta = secretMeta('gmail_address');

  const emailToRaw = asStr(s.alerts_email_to, '');
  const recipients = emailToRaw
    ? emailToRaw
        .split(',')
        .map((x) => x.trim())
        .filter(Boolean)
    : fallback.alerts.alert_email_recipients;

  const paused = asBool(s.outreach_paused, false);
  const engineState: OutreachEngineState = paused ? 'paused' : 'running';

  const hasOauth = gmailOauthRefresh.isSet || gmailOauthAccess.isSet;

  return {
    gmail: {
      ...fallback.gmail,
      mode: hasOauth ? 'oauth2' : 'smtp_imap',
      email: asStr(s.gmail_address, gmailAddressMeta.hint || fallback.gmail.email),
      has_app_password: asBool(r.has_app_password, gmailAppPw.isSet),
      app_password_hint: gmailAppPw.hint,
      oauth_client_id: asOptStr(s.gmail_oauth_client_id) || (gmailOauthClientId.isSet ? gmailOauthClientId.hint : null),
      has_oauth_client_secret: gmailOauthSecret.isSet,
      oauth_connected: hasOauth,
    },
    baileys: {
      ...fallback.baileys,
      enabled: asBool(s.baileys_enabled, fallback.baileys.enabled),
      has_sidecar_token: asBool(r.has_sidecar_token, sidecarToken.isSet),
      per_hour_cap: asNum(s.baileys_hourly_limit, fallback.baileys.per_hour_cap),
      daily_cap: asNum(s.baileys_daily_limit, fallback.baileys.daily_cap),
    },
    alerts: {
      ...fallback.alerts,
      telegram_enabled: asBool(s.alerts_telegram_enabled, fallback.alerts.telegram_enabled),
      has_bot_token: asBool(r.has_bot_token, telegramToken.isSet),
      bot_token_hint: telegramToken.hint,
      telegram_chat_id:
        asOptStr(s.telegram_chat_id) || (telegramChatId.isSet ? telegramChatId.hint : fallback.alerts.telegram_chat_id),
      email_enabled: asBool(s.alerts_email_enabled, fallback.alerts.email_enabled),
      alert_email_recipients: recipients,
    },
    booking: {
      ...fallback.booking,
      booking_url: asStr(s.booking_url, fallback.booking.booking_url),
    },
    outreach: {
      ...fallback.outreach,
      engine_state: engineState,
      daily_gmail_cap: asNum(s.daily_send_limit, fallback.outreach.daily_gmail_cap),
      gmail_safe_warning_threshold: asNum(
        s.gmail_daily_warn_threshold,
        fallback.outreach.gmail_safe_warning_threshold
      ),
      deduplicate_email: asBool(s.dedup_enabled, fallback.outreach.deduplicate_email),
      deduplicate_phone: asBool(s.dedup_enabled, fallback.outreach.deduplicate_phone),
    },
    security: {
      ...fallback.security,
    },
  };
}

export function adaptServiceFromApi(raw: unknown): ServiceCatalogItem {
  const r = asRecord(raw);
  const currency = (asStr(r.currency, 'INR').toUpperCase() === 'USD' ? 'USD' : 'INR') as Currency;
  const targetPrice = asNum(r.target_price, 0);
  const floorPrice = asNum(r.floor_price, 0);
  const deliveryDays = asNum(r.delivery_time_days ?? r.delivery_days, 14);
  const rawScripts = asArray<AnyRecord>(r.objection_scripts);
  const rawValueProps = asArray<string>(r.value_props ?? r.deliverables);

  return {
    id: asStr(r.id),
    name: asStr(r.name),
    category: asStr(r.category, 'custom'),
    is_default: typeof r.is_default === 'boolean' ? r.is_default : !asBool(r.is_custom, false),
    active: typeof r.active === 'boolean' ? r.active : asBool(r.is_active, true),
    description: asStr(r.description),
    target_price_inr:
      r.target_price_inr !== undefined
        ? asNum(r.target_price_inr)
        : currency === 'INR'
          ? targetPrice
          : Math.round(targetPrice * 84),
    floor_price_inr:
      r.floor_price_inr !== undefined
        ? asNum(r.floor_price_inr)
        : currency === 'INR'
          ? floorPrice
          : Math.round(floorPrice * 84),
    target_price_usd:
      r.target_price_usd !== undefined
        ? asNum(r.target_price_usd)
        : currency === 'USD'
          ? targetPrice
          : Math.round(targetPrice / 84),
    floor_price_usd:
      r.floor_price_usd !== undefined
        ? asNum(r.floor_price_usd)
        : currency === 'USD'
          ? floorPrice
          : Math.round(floorPrice / 84),
    max_discount_pct: asNum(r.max_discount_pct, 15),
    delivery_days: deliveryDays,
    delivery_time: asOptStr(r.delivery_time) || `${deliveryDays} days`,
    deliverables: rawValueProps,
    objection_scripts: rawScripts.map((s, idx) => ({
      id: asStr(s.id, `obj_${idx + 1}`),
      objection: asStr(s.objection),
      response: asStr(s.response),
      requires_approval: asBool(s.requires_approval, false),
    })),
    tone_guidance: asStr(r.tone_guidance, 'Consultative, concise, value-focused'),
    language_mode: (asStr(r.language_mode, 'auto_match') as ServiceCatalogItem['language_mode']),
    default_strategies: asArray<string>(r.default_strategies),
    updated_at: asStr(r.updated_at, new Date().toISOString()),
  };
}

export function toBackendServicePayload(item: {
  name: string;
  category: string;
  active: boolean;
  description: string;
  target_price_inr: number;
  floor_price_inr: number;
  max_discount_pct: number;
  delivery_days: number;
  deliverables: string[];
  objection_scripts: { objection: string; response: string }[];
  currency?: Currency;
}): AnyRecord {
  const currency: Currency = item.currency || 'INR';
  return {
    name: item.name,
    category: item.category,
    description: item.description,
    currency,
    target_price: Math.max(0, item.target_price_inr),
    floor_price: Math.max(0, Math.min(item.floor_price_inr, item.target_price_inr)),
    max_discount_pct: Math.max(0, Math.min(100, item.max_discount_pct)),
    delivery_time_days: Math.max(1, item.delivery_days || 14),
    value_props: item.deliverables.filter(Boolean),
    objection_scripts: item.objection_scripts
      .filter((o) => o.objection.trim() && o.response.trim())
      .map((o) => ({ objection: o.objection.trim(), response: o.response.trim() })),
    is_active: item.active,
  };
}

export function adaptLeadFromApi(raw: unknown): Lead {
  const r = asRecord(raw);
  const socials = asRecord(r.socials);
  const rawEnrich = asRecord(r.enrichment);
  const deals = asArray<AnyRecord>(r.deals);
  const primaryDeal = deals[0];

  const socialLinks: { platform: string; url: string }[] = [];
  const rawSocialLinks = rawEnrich.social_links;
  if (Array.isArray(rawSocialLinks)) {
    for (const entry of rawSocialLinks) {
      const e = asRecord(entry);
      if (e.url) socialLinks.push({ platform: asStr(e.platform, 'social'), url: asStr(e.url) });
    }
  } else if (rawSocialLinks && typeof rawSocialLinks === 'object') {
    for (const [platform, url] of Object.entries(rawSocialLinks as AnyRecord)) {
      if (typeof url === 'string' && url) socialLinks.push({ platform, url });
    }
  }

  const hasEnrichment = Object.keys(rawEnrich).length > 0;
  const enrichment: LeadEnrichment | null = hasEnrichment
    ? {
        website_url: asOptStr(rawEnrich.website_url ?? rawEnrich.url ?? r.website),
        website_reachable:
          typeof rawEnrich.website_reachable === 'boolean'
            ? rawEnrich.website_reachable
            : typeof rawEnrich.reachable === 'boolean'
              ? rawEnrich.reachable
              : null,
        has_ssl: typeof rawEnrich.has_ssl === 'boolean' ? rawEnrich.has_ssl : null,
        mobile_friendly_hint:
          typeof rawEnrich.mobile_friendly_hint === 'boolean'
            ? rawEnrich.mobile_friendly_hint
            : null,
        social_links: socialLinks,
        detected_signals: asArray<string>(
          rawEnrich.detected_signals ?? rawEnrich.pain_points ?? rawEnrich.signals
        ),
        summary: asOptStr(rawEnrich.summary ?? rawEnrich.title ?? rawEnrich.reason),
        enriched_at: asOptStr(rawEnrich.enriched_at ?? r.updated_at),
      }
    : null;

  let strategy: SalesStrategy | null = null;
  if (primaryDeal && (primaryDeal.strategy_summary || primaryDeal.pitch_angle || primaryDeal.strategy_tag)) {
    strategy = {
      id: asStr(primaryDeal.id),
      strategy_tag: asStr(primaryDeal.strategy_tag, 'value_pitch'),
      primary_service_id: asOptStr(primaryDeal.service_id),
      primary_service_name: asStr(primaryDeal.service_name, 'Matched Service'),
      detected_language: asStr(r.language, 'en'),
      opening_hook: asStr(primaryDeal.pitch_angle ?? primaryDeal.strategy_summary),
      value_propositions: asArray<string>(primaryDeal.pain_points),
      objection_plan: [],
      suggested_channel: 'gmail',
      generated_by_provider: 'ai_hub',
      generated_at: asStr(primaryDeal.updated_at ?? primaryDeal.created_at),
    };
  }

  return {
    id: asStr(r.id),
    business_name: asStr(r.business_name, 'Unnamed Business'),
    contact_name: asOptStr(r.contact_name),
    email: asOptStr(r.email),
    phone: asOptStr(r.phone),
    city: asOptStr(r.city),
    country: asOptStr(r.country),
    website: asOptStr(r.website),
    linkedin_url: asOptStr(r.linkedin_url ?? socials.linkedin),
    instagram_handle: asOptStr(r.instagram_handle ?? socials.instagram),
    source_pdf_job_id: asOptStr(r.source_pdf_job_id ?? r.source_pdf_id),
    stage: normalizeLeadStage(r.stage ?? r.status),
    estimated_value: asNum(r.estimated_value ?? primaryDeal?.quoted_price ?? primaryDeal?.deal_value, 0),
    currency: (asStr(r.currency ?? primaryDeal?.currency, 'INR').toUpperCase() === 'USD'
      ? 'USD'
      : 'INR') as Currency,
    preferred_language: asStr(r.preferred_language ?? r.language, 'en'),
    matched_service_id: asOptStr(r.matched_service_id ?? primaryDeal?.service_id),
    matched_service_name: asOptStr(r.matched_service_name),
    strategy_tag: asOptStr(r.strategy_tag ?? primaryDeal?.strategy_tag),
    notes: asOptStr(r.notes ?? r.raw_text),
    is_duplicate: asBool(r.is_duplicate, false),
    duplicate_of_lead_id: asOptStr(r.duplicate_of_lead_id),
    duplicate_match_field: asOptStr(r.duplicate_match_field),
    is_opted_out: asBool(r.is_opted_out ?? r.do_not_contact, false),
    opt_out_reason: asOptStr(r.opt_out_reason ?? r.dnc_reason),
    enrichment,
    strategy,
    last_contacted_at: asOptStr(r.last_contacted_at),
    created_at: asStr(r.created_at, new Date().toISOString()),
    updated_at: asStr(r.updated_at, new Date().toISOString()),
  };
}

export function adaptJobFromApi(raw: unknown): PdfIngestionJob {
  const r = asRecord(raw);
  const rawStatus = asStr(r.status, 'queued');
  let status: PdfIngestionJob['status'] = 'queued';
  if (rawStatus === 'running') status = 'parsing';
  else if (rawStatus === 'completed' || rawStatus === 'completed_with_warnings') status = 'completed';
  else if (rawStatus === 'failed') status = 'failed';
  else if (rawStatus === 'parsing' || rawStatus === 'ocr' || rawStatus === 'extracting' || rawStatus === 'deduplicating') {
    status = rawStatus;
  }

  const warnings = asArray<string>(r.warnings);
  return {
    id: asStr(r.id),
    filename: asStr(r.filename, 'leads.pdf'),
    status,
    total_pages: asNum(r.total_pages ?? r.total_items, 0),
    processed_pages: asNum(r.processed_pages ?? r.processed_items, 0),
    extracted_count: asNum(r.extracted_count ?? r.created_leads, 0),
    duplicates_skipped: asNum(r.duplicates_skipped ?? r.duplicate_leads, 0),
    used_ocr: asBool(r.used_ocr, warnings.some((w) => w.toLowerCase().includes('ocr'))),
    error: asOptStr(r.error ?? r.error_message),
    created_at: asStr(r.created_at, new Date().toISOString()),
    completed_at: asOptStr(r.completed_at ?? r.finished_at),
  };
}

export function adaptMessageFromApi(raw: unknown, leadNameMap?: Map<string, string>): Message {
  const r = asRecord(raw);
  const meta = asRecord(r.metadata);
  const leadId = asStr(r.lead_id);
  const rawStatus = asStr(r.status, 'draft');
  const statusMap: Record<string, Message['status']> = {
    draft: 'draft',
    pending_approval: 'queued',
    approved: 'queued',
    queued: 'queued',
    sent: 'sent',
    delivered: 'delivered',
    received: 'received',
    failed: 'failed',
    rejected: 'failed',
  };

  return {
    id: asStr(r.id),
    lead_id: leadId,
    lead_name: asOptStr(r.lead_name) ?? leadNameMap?.get(leadId) ?? null,
    direction: asStr(r.direction, 'outbound') === 'inbound' ? 'inbound' : 'outbound',
    channel: normalizeChannel(r.channel),
    subject: asOptStr(r.subject),
    body: asStr(r.body),
    status: statusMap[rawStatus] || 'draft',
    is_auto_opt_out_trigger: asBool(r.is_auto_opt_out_trigger ?? meta.opt_out_trigger, false),
    is_autonomous: asBool(r.is_autonomous, false),
    sent_at: asOptStr(r.sent_at),
    created_at: asStr(r.created_at, new Date().toISOString()),
  };
}

export function adaptApprovalFromApi(raw: unknown, leadMap?: Map<string, Lead>): ApprovalItem {
  const r = asRecord(raw);
  const payload = asRecord(r.proposed_payload);
  const guardrails = asRecord(payload.guardrails);
  const riskFlags = asArray<string>(r.risk_flags);
  const leadId = asStr(r.lead_id);
  const lead = leadMap?.get(leadId);

  const actionType = asStr(r.action_type ?? r.category, 'initial_outreach');
  let category: ApprovalCategory = 'initial_outreach';
  if (actionType === 'pricing' || actionType === 'discount' || actionType === 'pricing_discount' || actionType === 'guardrail_violation') {
    category = 'pricing_discount';
  } else if (actionType === 'contract' || actionType === 'contract_proposal') {
    category = 'contract_proposal';
  } else if (actionType === 'escalation' || actionType === 'escalated_objection') {
    category = 'escalated_objection';
  }

  const rawStatus = asStr(r.status, 'pending') as ApprovalStatus;
  const belowFloor =
    asBool(r.below_floor_warning, false) ||
    asBool(guardrails.below_floor, false) ||
    riskFlags.some((f) => f.includes('below_floor'));
  const exceedsMax =
    asBool(r.discount_exceeds_max_warning, false) ||
    asBool(guardrails.exceeds_max_discount, false) ||
    riskFlags.some((f) => f.includes('discount'));

  return {
    id: asStr(r.id),
    lead_id: leadId,
    lead_name: asStr(r.lead_name, lead?.business_name || `Lead ${leadId.slice(0, 6)}`),
    lead_phone: asOptStr(r.lead_phone) ?? lead?.phone ?? null,
    lead_email: asOptStr(r.lead_email) ?? lead?.email ?? null,
    category,
    status: rawStatus === 'edited_approved' ? 'approved' : rawStatus,
    channel: normalizeChannel(r.channel ?? payload.channel),
    subject: asOptStr(r.subject ?? payload.subject),
    body: asStr(r.body ?? payload.body),
    trigger_message: asOptStr(r.trigger_message ?? r.reason),
    proposed_price:
      r.proposed_price !== undefined
        ? asNum(r.proposed_price)
        : payload.proposed_price !== undefined && payload.proposed_price !== null
          ? asNum(payload.proposed_price)
          : null,
    currency: (asStr(r.currency ?? payload.currency ?? lead?.currency, 'INR').toUpperCase() === 'USD'
      ? 'USD'
      : 'INR') as Currency,
    target_price:
      r.target_price !== undefined
        ? asNum(r.target_price)
        : guardrails.target_price !== undefined
          ? asNum(guardrails.target_price)
          : null,
    floor_price:
      r.floor_price !== undefined
        ? asNum(r.floor_price)
        : guardrails.floor_price !== undefined
          ? asNum(guardrails.floor_price)
          : null,
    max_discount_pct:
      r.max_discount_pct !== undefined
        ? asNum(r.max_discount_pct)
        : guardrails.max_discount_pct !== undefined
          ? asNum(guardrails.max_discount_pct)
          : null,
    computed_discount_pct:
      r.computed_discount_pct !== undefined
        ? asNum(r.computed_discount_pct)
        : guardrails.discount_pct !== undefined
          ? asNum(guardrails.discount_pct)
          : null,
    below_floor_warning: belowFloor,
    discount_exceeds_max_warning: exceedsMax,
    wame_url: asOptStr(r.wame_url ?? payload.wame_url),
    handoff_prompt: asOptStr(r.handoff_prompt),
    rejection_reason: asOptStr(r.rejection_reason ?? r.decision_note),
    is_opted_out: lead?.is_opted_out ?? false,
    created_at: asStr(r.created_at, new Date().toISOString()),
    updated_at: asStr(r.updated_at ?? r.decided_at ?? r.created_at, new Date().toISOString()),
  };
}

export function adaptAiProvidersFromApi(raw: unknown): AiProviderConfig[] {
  const r = asRecord(raw);
  const fallbackOrder = asArray<string>(r.fallback_order);
  const list = asArray<AnyRecord>(r.providers ?? raw);

  const labelMap: Record<string, string> = {
    chatgpt_oauth: 'ChatGPT (Official Sign in)',
    ollama: 'Ollama (Local Default)',
    gemini: 'Google Gemini (Free Tier)',
    groq: 'Groq (Free Tier)',
    openrouter: 'OpenRouter (:free)',
    custom_openai: 'Custom OpenAI-Compatible',
    openai_compatible: 'Custom OpenAI-Compatible',
    manual_handoff: 'Manual AI Handoff',
  };

  return list.map((p, idx) => {
    const name = asStr(p.name, `provider_${idx}`);
    const orderIdx = fallbackOrder.indexOf(name);
    const type = (
      name === 'custom_openai' ? 'custom_openai' : asStr(p.type ?? name, 'openai_compatible')
    ) as AiProviderType;
    return {
      id: asStr(p.id, name),
      name,
      type,
      label: asStr(p.display_name || p.label, labelMap[name] || name),
      enabled: asBool(p.enabled, true),
      configured: typeof p.configured === 'boolean' ? p.configured : undefined,
      priority: typeof p.priority === 'number' ? p.priority : orderIdx >= 0 ? orderIdx + 1 : idx + 1,
      base_url: asOptStr(p.base_url),
      model: asStr(p.model, ''),
      has_api_key: asBool(p.has_api_key, false),
      api_key_hint: asOptStr(p.api_key_hint),
      last_test_ok: typeof p.last_test_ok === 'boolean' ? p.last_test_ok : null,
      last_test_latency_ms:
        typeof p.last_test_latency_ms === 'number' ? p.last_test_latency_ms : null,
      last_test_error: asOptStr(p.last_test_error ?? p.last_error),
      connection_state: asOptStr(p.connection_state),
      requires_api_key:
        typeof p.requires_api_key === 'boolean'
          ? p.requires_api_key
          : name !== 'chatgpt_oauth' && name !== 'ollama' && name !== 'manual_handoff',
      requires_approval: asBool(p.requires_approval, false),
      approval_url: asOptStr(p.approval_url),
      eligibility_note: asOptStr(p.eligibility_note),
      has_plan_usage_scope:
        typeof p.has_plan_usage_scope === 'boolean' ? p.has_plan_usage_scope : null,
      plan_type: asOptStr(p.plan_type),
      account_email: asOptStr(p.account_email),
      capabilities: asArray<string>(p.capabilities),
    };
  });
}

export function adaptChannelsStatusFromApi(raw: unknown): ChannelStatusItem[] {
  const r = asRecord(raw);
  const list = asArray<AnyRecord>(r.channels ?? raw);
  const labelMap: Record<ChannelType, string> = {
    gmail: 'Gmail',
    whatsapp_click: 'WhatsApp (wa.me)',
    whatsapp_baileys: 'WhatsApp (Baileys)',
    linkedin_dm: 'LinkedIn DM',
    instagram_dm: 'Instagram DM',
    telegram_stub: 'Telegram Outreach',
    sms_stub: 'Android SMS Gateway',
  };

  return list.map((c) => {
    const channel = normalizeChannel(c.channel ?? c.name);
    const modeRaw = asStr(c.mode, 'active');
    let mode: ChannelStatusItem['mode'] = 'active';
    if (modeRaw === 'opt_in_sidecar' || modeRaw === 'opt_in') mode = 'opt_in';
    else if (modeRaw === 'stub' || modeRaw === 'phase_2_stub') mode = 'phase_2_stub';
    else if (modeRaw === 'deferred') mode = 'deferred';

    return {
      channel,
      label: asStr(c.label, labelMap[channel]),
      mode,
      enabled: asBool(c.enabled, false),
      connected: typeof c.connected === 'boolean' ? c.connected : asBool(c.configured, false),
      status_label: asStr(c.status_label ?? c.status, 'unknown'),
      note: asOptStr(c.note),
    };
  });
}

export function adaptAnalyticsOverviewFromApi(
  raw: unknown,
  engineState: OutreachEngineState = 'running'
): AnalyticsOverview {
  const r = asRecord(raw);
  if (r.kpis && typeof r.kpis === 'object') {
    return {
      kpis: asRecord(r.kpis) as unknown as AnalyticsOverview['kpis'],
      engine_state: (asStr(r.engine_state, engineState) as OutreachEngineState),
      rate_warning: (r.rate_warning as RateWarning | null) ?? null,
      recent_activity: asArray<ActivityEvent>(r.recent_activity),
    };
  }

  const gmailSent = asNum(r.gmail_sends_today, 0);
  const warnThreshold = asNum(r.gmail_daily_warn_threshold, 40);
  const dailyCap = asNum(r.daily_send_limit, 100);
  const warnMsg = asOptStr(r.rate_warning);

  let rateWarning: RateWarning | null = null;
  if (warnMsg) {
    rateWarning = {
      level: gmailSent >= dailyCap ? 'high' : 'caution',
      channel: 'gmail',
      sent_today: gmailSent,
      safe_threshold: warnThreshold,
      daily_cap: dailyCap,
      message: warnMsg,
    };
  }

  return {
    kpis: {
      total_leads: asNum(r.total_leads, 0),
      outreach_sent_total: asNum(r.sent_count, 0),
      outreach_sent_today: asNum(r.sends_today, 0),
      replies_received: asNum(r.reply_count, 0),
      meetings_booked: asNum(r.meeting_count, 0),
      deals_closed: asNum(r.close_won_count, 0),
      revenue_inr: asNum(r.revenue_inr, 0),
      revenue_usd: asNum(r.revenue_usd, 0),
      pending_approvals: asNum(r.pending_approvals, 0),
    },
    engine_state: engineState,
    rate_warning: rateWarning,
    recent_activity: [],
  };
}

export function adaptServiceConversionRow(raw: unknown): ConversionRow {
  const r = asRecord(raw);
  const sent = asNum(r.sent_count ?? r.contacted, 0);
  return {
    key: asStr(r.key ?? r.service_id ?? r.service_slug),
    label: asStr(r.label ?? r.service_name, 'Unknown Service'),
    leads: asNum(r.leads ?? sent, 0),
    contacted: sent,
    replies: asNum(r.reply_count ?? r.replies, 0),
    meetings: asNum(r.meeting_count ?? r.meetings, 0),
    deals_won: asNum(r.close_won_count ?? r.deals_won, 0),
    reply_rate_pct: asNum(r.reply_rate_pct, 0),
    meeting_rate_pct: asNum(r.meeting_rate_pct, 0),
    close_rate_pct: asNum(r.close_rate_pct, 0),
    revenue_inr: asNum(r.revenue_inr ?? r.revenue, 0),
    revenue_usd: asNum(r.revenue_usd, 0),
  };
}

export function adaptStrategyConversionRow(raw: unknown): ConversionRow {
  const r = asRecord(raw);
  const sent = asNum(r.sent_count ?? r.contacted, 0);
  const tag = asStr(r.strategy_tag ?? r.key, 'default');
  const ch = asOptStr(r.channel);
  return {
    key: ch ? `${tag}_${ch}` : tag,
    label: asStr(r.label, ch ? `${tag} (${ch})` : tag),
    leads: asNum(r.leads ?? sent, 0),
    contacted: sent,
    replies: asNum(r.reply_count ?? r.replies, 0),
    meetings: asNum(r.meeting_count ?? r.meetings, 0),
    deals_won: asNum(r.close_won_count ?? r.deals_won, 0),
    reply_rate_pct: asNum(r.reply_rate_pct, 0),
    meeting_rate_pct: asNum(r.meeting_rate_pct, 0),
    close_rate_pct: asNum(r.close_rate_pct, 0),
    revenue_inr: asNum(r.revenue_inr ?? r.revenue, 0),
    revenue_usd: asNum(r.revenue_usd, 0),
  };
}

export function adaptDealFromApi(raw: unknown): Deal {
  const r = asRecord(raw);
  return {
    id: asStr(r.id),
    lead_id: asStr(r.lead_id),
    lead_name: asOptStr(r.lead_name) ?? undefined,
    service_id: asOptStr(r.service_id),
    service_name: asOptStr(r.service_name),
    strategy_tag: asOptStr(r.strategy_tag),
    stage: normalizeLeadStage(r.stage),
    value: asNum(r.value ?? r.deal_value ?? r.quoted_price, 0),
    currency: (asStr(r.currency, 'INR').toUpperCase() === 'USD' ? 'USD' : 'INR') as Currency,
    meeting_url: asOptStr(r.meeting_url),
    notes: asOptStr(r.notes ?? r.strategy_summary),
    closed_at: asOptStr(r.closed_at),
    created_at: asStr(r.created_at, new Date().toISOString()),
    updated_at: asStr(r.updated_at, new Date().toISOString()),
  };
}

export function adaptSidecarStatusFromApi(raw: unknown): SidecarStatus {
  const r = asRecord(raw);
  return {
    enabled: asBool(r.enabled, false),
    reachable: asBool(r.reachable, false),
    state: asStr(r.state, 'disabled') as SidecarStatus['state'],
    paired_phone: asOptStr(r.paired_phone),
    paired_name: asOptStr(r.paired_name),
    qr_available: asBool(r.qr_available, false),
    qr_data_url: asOptStr(r.qr_data_url),
    qr_expires_at: asOptStr(r.qr_expires_at),
    rate_limits: (r.rate_limits as SidecarStatus['rate_limits']) ?? null,
    disclaimer: asStr(
      r.disclaimer,
      'Baileys is an opt-in unofficial WhatsApp Web bridge and carries account ban risk.'
    ),
    last_error: asOptStr(r.last_error),
  };
}
