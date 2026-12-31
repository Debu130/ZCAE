export type Currency = 'INR' | 'USD';

export type DealStage =
  | 'new'
  | 'enriched'
  | 'strategy_ready'
  | 'contacted'
  | 'replied'
  | 'negotiating'
  | 'meeting_booked'
  | 'proposal_sent'
  | 'closed_won'
  | 'closed_lost'
  | 'opted_out';

export type ChannelType =
  | 'gmail'
  | 'whatsapp_click'
  | 'whatsapp_baileys'
  | 'linkedin_dm'
  | 'instagram_dm'
  | 'telegram_stub'
  | 'sms_stub';

export type ApprovalCategory =
  | 'initial_outreach'
  | 'pricing_discount'
  | 'contract_proposal'
  | 'escalated_objection';

export type ApprovalStatus = 'pending' | 'approved' | 'edited_approved' | 'sent' | 'rejected' | 'expired';

export type AiProviderType =
  | 'chatgpt_oauth'
  | 'ollama'
  | 'gemini'
  | 'groq'
  | 'openrouter'
  | 'custom_openai'
  | 'openai_compatible'
  | 'manual_handoff';

export type ChatGptOAuthState =
  | 'not_connected'
  | 'connecting'
  | 'authorization_required'
  | 'connected'
  | 'expired'
  | 'connection_failed'
  | 'disconnected';

export type OutreachEngineState = 'running' | 'paused' | 'stopped';

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page?: number;
  page_size?: number;
}

export interface ApiErrorEnvelope {
  detail: string;
  code?: string;
}

export interface HealthResponse {
  status: string;
  version?: string;
  engine_state?: OutreachEngineState;
  db_status?: string;
  db_backend?: string;
  db_journal_mode?: string;
  seeded_services_count?: number;
  tesseract_available?: boolean;
  outreach_paused?: boolean;
  uptime_seconds?: number;
}

export interface UserPublic {
  id: string;
  username: string;
  email?: string | null;
  role: string;
  preferred_ai_provider?: string | null;
}

export interface AuthStatus {
  password_enabled: boolean;
  authenticated: boolean;
  is_localhost: boolean;
  expose_warning?: boolean;
  allow_registration?: boolean;
  user?: UserPublic | null;
  session_expires_at?: string | null;
}

export interface DashboardKpis {
  total_leads: number;
  outreach_sent_total: number;
  outreach_sent_today: number;
  replies_received: number;
  meetings_booked: number;
  deals_closed: number;
  revenue_inr: number;
  revenue_usd: number;
  pending_approvals: number;
}

export interface RateWarning {
  level: 'none' | 'caution' | 'high';
  channel: 'gmail' | 'baileys';
  sent_today: number;
  safe_threshold: number;
  daily_cap: number;
  message: string;
}

export interface ConversionRow {
  key: string;
  label: string;
  leads: number;
  contacted: number;
  replies: number;
  meetings: number;
  deals_won: number;
  reply_rate_pct: number;
  meeting_rate_pct: number;
  close_rate_pct: number;
  revenue_inr: number;
  revenue_usd: number;
}

export interface ActivityEvent {
  id: string;
  type:
    | 'pdf_ingested'
    | 'lead_created'
    | 'strategy_generated'
    | 'approval_created'
    | 'approval_approved'
    | 'approval_rejected'
    | 'message_sent'
    | 'reply_received'
    | 'opt_out_flagged'
    | 'meeting_booked'
    | 'deal_closed'
    | 'rate_warning'
    | 'system';
  summary: string;
  lead_id?: string | null;
  approval_id?: string | null;
  channel?: ChannelType | null;
  created_at: string;
}

export interface AnalyticsOverview {
  kpis: DashboardKpis;
  engine_state: OutreachEngineState;
  rate_warning: RateWarning | null;
  recent_activity: ActivityEvent[];
}

export interface LeadEnrichment {
  website_url?: string | null;
  website_reachable?: boolean | null;
  has_ssl?: boolean | null;
  mobile_friendly_hint?: boolean | null;
  social_links: { platform: string; url: string }[];
  detected_signals: string[];
  summary?: string | null;
  enriched_at?: string | null;
}

export interface SalesStrategy {
  id?: string;
  strategy_tag: string;
  primary_service_id?: string | null;
  primary_service_name: string;
  secondary_service_ids?: string[];
  detected_language: string;
  opening_hook: string;
  value_propositions: string[];
  objection_plan: { objection: string; response: string }[];
  suggested_channel: ChannelType;
  generated_by_provider: string;
  generated_at: string;
}

export interface Lead {
  id: string;
  business_name: string;
  contact_name?: string | null;
  email?: string | null;
  phone?: string | null;
  city?: string | null;
  country?: string | null;
  website?: string | null;
  linkedin_url?: string | null;
  instagram_handle?: string | null;
  source_pdf_job_id?: string | null;
  stage: DealStage;
  estimated_value: number;
  currency: Currency;
  preferred_language: string;
  matched_service_id?: string | null;
  matched_service_name?: string | null;
  strategy_tag?: string | null;
  notes?: string | null;
  is_duplicate: boolean;
  duplicate_of_lead_id?: string | null;
  duplicate_match_field?: string | null;
  is_opted_out: boolean;
  opt_out_reason?: string | null;
  enrichment?: LeadEnrichment | null;
  strategy?: SalesStrategy | null;
  last_contacted_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface PdfIngestionJob {
  id: string;
  filename: string;
  status:
    | 'queued'
    | 'parsing'
    | 'ocr'
    | 'extracting'
    | 'deduplicating'
    | 'completed'
    | 'failed';
  total_pages: number;
  processed_pages: number;
  extracted_count: number;
  duplicates_skipped: number;
  used_ocr: boolean;
  error?: string | null;
  created_at: string;
  completed_at?: string | null;
}

export interface ApprovalItem {
  id: string;
  lead_id: string;
  lead_name: string;
  lead_phone?: string | null;
  lead_email?: string | null;
  category: ApprovalCategory;
  status: ApprovalStatus;
  channel: ChannelType;
  subject?: string | null;
  body: string;
  trigger_message?: string | null;
  proposed_price?: number | null;
  currency: Currency;
  target_price?: number | null;
  floor_price?: number | null;
  max_discount_pct?: number | null;
  computed_discount_pct?: number | null;
  below_floor_warning: boolean;
  discount_exceeds_max_warning: boolean;
  wame_url?: string | null;
  handoff_prompt?: string | null;
  rejection_reason?: string | null;
  is_opted_out?: boolean;
  created_at: string;
  updated_at: string;
}

export interface Message {
  id: string;
  lead_id: string;
  lead_name?: string | null;
  direction: 'outbound' | 'inbound';
  channel: ChannelType;
  subject?: string | null;
  body: string;
  status: 'draft' | 'queued' | 'sent' | 'delivered' | 'received' | 'failed';
  is_auto_opt_out_trigger: boolean;
  is_autonomous: boolean;
  sent_at?: string | null;
  created_at: string;
}

export interface ConversationThread {
  lead_id: string;
  lead_name: string;
  stage: DealStage;
  is_opted_out: boolean;
  primary_channel: ChannelType;
  last_message_preview: string;
  last_message_at: string;
  unread_count: number;
  pending_approval_count: number;
}

export interface Deal {
  id: string;
  lead_id: string;
  lead_name?: string;
  service_id?: string | null;
  service_name?: string | null;
  strategy_tag?: string | null;
  stage: DealStage;
  value: number;
  currency: Currency;
  meeting_url?: string | null;
  notes?: string | null;
  closed_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ObjectionScript {
  id: string;
  objection: string;
  response: string;
  requires_approval: boolean;
}

export interface ServiceCatalogItem {
  id: string;
  name: string;
  category: string;
  is_default: boolean;
  active: boolean;
  description: string;
  target_price_inr: number;
  floor_price_inr: number;
  target_price_usd: number;
  floor_price_usd: number;
  max_discount_pct: number;
  delivery_days: number;
  delivery_time?: string | null;
  deliverables: string[];
  objection_scripts: ObjectionScript[];
  tone_guidance: string;
  language_mode: 'auto_match' | 'en' | 'hi' | 'hinglish';
  default_strategies: string[];
  updated_at: string;
}

export interface AiProviderConfig {
  id: string;
  name: string;
  type: AiProviderType;
  label: string;
  enabled: boolean;
  configured?: boolean;
  priority: number;
  base_url?: string | null;
  model: string;
  has_api_key: boolean;
  api_key_hint?: string | null;
  last_test_ok?: boolean | null;
  last_test_latency_ms?: number | null;
  last_test_error?: string | null;
  connection_state?: ChatGptOAuthState | string | null;
  requires_api_key?: boolean;
  requires_approval?: boolean;
  approval_url?: string | null;
  eligibility_note?: string | null;
  has_plan_usage_scope?: boolean | null;
  plan_type?: string | null;
  account_email?: string | null;
  capabilities?: string[];
}

export interface AiProvidersResponse {
  fallback_order: string[];
  preferred_provider: string | null;
  providers: AiProviderConfig[];
}

export interface ChatGptOAuthStatus {
  state: ChatGptOAuthState;
  provider: string;
  configured: boolean;
  mode: string;
  account_email: string | null;
  plan_type: string | null;
  eligible: boolean | null;
  eligibility_note: string | null;
  granted_scopes: string[];
  has_plan_usage_scope: boolean;
  expires_at: string | null;
  earliest_refresh_at: string | null;
  last_verified_at: string | null;
  last_error: string | null;
  requires_approval: boolean;
  approval_url: string | null;
  callback_url: string | null;
  standalone_notice?: boolean;
}

export interface ChatGptOAuthStartResponse {
  state: ChatGptOAuthState;
  status: string;
  authorization_url: string | null;
  callback_url: string | null;
  oauth_state: string | null;
  mode: string;
}

export interface ChatGptOAuthVerifyResponse {
  ok: boolean;
  models: string[];
  status: ChatGptOAuthStatus;
}

export interface ChatConversation {
  id: string;
  user_id: string;
  title: string;
  provider?: string | null;
  model?: string | null;
  system_prompt?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  user_id: string;
  role: 'system' | 'user' | 'assistant' | string;
  content: string;
  provider?: string | null;
  model?: string | null;
  status: 'completed' | 'streaming' | 'failed' | string;
  error_message?: string | null;
  latency_ms?: number | null;
  metadata?: Record<string, unknown>;
  created_at: string;
}

export interface ChatConversationDetail extends ChatConversation {
  messages: ChatMessage[];
}

export interface ChatConversationListResponse {
  items: ChatConversation[];
  total: number;
}

export interface ChatSendRequest {
  conversation_id?: string | null;
  provider?: string | null;
  model?: string | null;
  message: string;
  system_prompt?: string | null;
  retry_message_id?: string | null;
}

export interface ChatSendResponse {
  conversation: ChatConversation;
  user_message: ChatMessage;
  assistant_message: ChatMessage;
  provider: string;
  model: string;
  latency_ms: number;
}

export type ChatStreamEvent =
  | {
      type: 'meta';
      data: {
        conversation_id: string;
        user_message_id: string;
        assistant_message_id: string;
        provider: string;
        model?: string | null;
      };
    }
  | { type: 'delta'; data: { text: string } }
  | {
      type: 'done';
      data: {
        conversation_id: string;
        assistant_message: ChatMessage;
        provider: string;
        model?: string | null;
        latency_ms?: number;
      };
    }
  | {
      type: 'error';
      data: {
        message: string;
        status_code?: number;
        assistant_message_id?: string;
      };
    };

export interface AiRunLog {
  id: string;
  lead_id?: string | null;
  provider: string;
  model?: string | null;
  task: string;
  status: 'ok' | 'fallback' | 'error';
  latency_ms?: number | null;
  error?: string | null;
  created_at: string;
}

export interface ManualHandoffResult {
  prompt: string;
  chatgpt_url: string;
  gemini_url: string;
  task: string;
  lead_id?: string | null;
}

export interface ChannelStatusItem {
  channel: ChannelType;
  label: string;
  mode: 'active' | 'opt_in' | 'phase_2_stub' | 'deferred';
  enabled: boolean;
  connected: boolean;
  status_label: string;
  note?: string | null;
}

export interface SidecarStatus {
  enabled: boolean;
  reachable: boolean;
  state:
    | 'disabled'
    | 'offline'
    | 'disconnected'
    | 'connecting'
    | 'qr_ready'
    | 'connected'
    | 'logged_out'
    | 'error';
  paired_phone?: string | null;
  paired_name?: string | null;
  qr_available: boolean;
  qr_data_url?: string | null;
  qr_expires_at?: string | null;
  rate_limits?: {
    per_minute: { used: number; cap: number };
    per_hour: { used: number; cap: number };
    per_day: { used: number; cap: number };
    jitter_min_ms: number;
    jitter_max_ms: number;
  } | null;
  disclaimer: string;
  last_error?: string | null;
}

export interface AppSettings {
  gmail: {
    mode: 'smtp_imap' | 'oauth2';
    email: string;
    smtp_host: string;
    smtp_port: number;
    imap_host: string;
    imap_port: number;
    has_app_password: boolean;
    app_password_hint?: string | null;
    oauth_client_id?: string | null;
    has_oauth_client_secret: boolean;
    oauth_connected: boolean;
  };
  baileys: {
    enabled: boolean;
    base_url: string;
    has_sidecar_token: boolean;
    per_minute_cap: number;
    per_hour_cap: number;
    daily_cap: number;
    jitter_min_ms: number;
    jitter_max_ms: number;
  };
  alerts: {
    telegram_enabled: boolean;
    has_bot_token: boolean;
    bot_token_hint?: string | null;
    telegram_chat_id?: string | null;
    email_enabled: boolean;
    alert_email_recipients: string[];
    notify_on_new_approval: boolean;
    notify_on_escalation: boolean;
    notify_on_reply: boolean;
    notify_on_rate_warning: boolean;
    notify_daily_summary: boolean;
  };
  booking: {
    booking_url: string;
    provider_label: string;
  };
  outreach: {
    engine_state: OutreachEngineState;
    daily_gmail_cap: number;
    gmail_safe_warning_threshold: number;
    min_delay_seconds: number;
    max_delay_seconds: number;
    working_hours_start: string;
    working_hours_end: string;
    deduplicate_email: boolean;
    deduplicate_phone: boolean;
    auto_opt_out_keywords: string[];
  };
  security: {
    password_enabled: boolean;
    session_ttl_hours: number;
    secrets_encrypted_at_rest: boolean;
  };
}
