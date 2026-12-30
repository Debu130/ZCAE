-- Zero-Cost AI Executive — Initial SQLite Schema (001_init.sql)
-- All timestamps are ISO-8601 UTC strings; all PKs are UUIDv4 TEXT for cloud-sync portability.

CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS secrets (
    key TEXT PRIMARY KEY,
    ciphertext TEXT NOT NULL,
    hint TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS services (
    id TEXT PRIMARY KEY,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    currency TEXT NOT NULL DEFAULT 'INR' CHECK(currency IN ('INR', 'USD')),
    target_price REAL NOT NULL DEFAULT 0,
    floor_price REAL NOT NULL DEFAULT 0,
    max_discount_pct REAL NOT NULL DEFAULT 15 CHECK(max_discount_pct >= 0 AND max_discount_pct <= 100),
    delivery_time_days INTEGER NOT NULL DEFAULT 14 CHECK(delivery_time_days >= 1),
    value_props_json TEXT NOT NULL DEFAULT '[]',
    faq_json TEXT NOT NULL DEFAULT '[]',
    objection_scripts_json TEXT NOT NULL DEFAULT '[]',
    is_active INTEGER NOT NULL DEFAULT 1,
    is_custom INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS leads (
    id TEXT PRIMARY KEY,
    business_name TEXT NOT NULL,
    contact_name TEXT,
    email TEXT,
    email_normalized TEXT,
    phone TEXT,
    phone_normalized TEXT,
    website TEXT,
    socials_json TEXT NOT NULL DEFAULT '{}',
    city TEXT,
    category TEXT,
    language TEXT NOT NULL DEFAULT 'en',
    language_override INTEGER NOT NULL DEFAULT 0,
    source_pdf_id TEXT,
    raw_text TEXT,
    enrichment_json TEXT NOT NULL DEFAULT '{}',
    enrichment_status TEXT NOT NULL DEFAULT 'none',
    dedup_hash TEXT,
    do_not_contact INTEGER NOT NULL DEFAULT 0,
    dnc_reason TEXT,
    dnc_at TEXT,
    status TEXT NOT NULL DEFAULT 'new' CHECK(
        status IN (
            'new', 'enriched', 'strategized', 'contacted', 'replied',
            'meeting_booked', 'won', 'lost', 'opted_out'
        )
    ),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS lead_jobs (
    id TEXT PRIMARY KEY,
    job_type TEXT NOT NULL CHECK(job_type IN ('pdf_import', 'enrich', 'strategize')),
    filename TEXT,
    file_path TEXT,
    status TEXT NOT NULL DEFAULT 'queued' CHECK(
        status IN ('queued', 'running', 'completed', 'completed_with_warnings', 'failed')
    ),
    total_items INTEGER NOT NULL DEFAULT 0,
    processed_items INTEGER NOT NULL DEFAULT 0,
    created_leads INTEGER NOT NULL DEFAULT 0,
    duplicate_leads INTEGER NOT NULL DEFAULT 0,
    warnings_json TEXT NOT NULL DEFAULT '[]',
    error_message TEXT,
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT
);

CREATE TABLE IF NOT EXISTS deals (
    id TEXT PRIMARY KEY,
    lead_id TEXT NOT NULL,
    service_id TEXT,
    strategy_tag TEXT,
    strategy_summary TEXT,
    pain_points_json TEXT NOT NULL DEFAULT '[]',
    pitch_angle TEXT,
    stage TEXT NOT NULL DEFAULT 'draft' CHECK(
        stage IN (
            'draft', 'outreach', 'replied', 'negotiating', 'meeting_booked',
            'proposal_sent', 'closed_won', 'closed_lost', 'opted_out'
        )
    ),
    currency TEXT NOT NULL DEFAULT 'INR' CHECK(currency IN ('INR', 'USD')),
    quoted_price REAL,
    discount_pct REAL,
    deal_value REAL,
    booking_url_sent INTEGER NOT NULL DEFAULT 0,
    next_followup_at TEXT,
    followup_count INTEGER NOT NULL DEFAULT 0,
    max_followups INTEGER NOT NULL DEFAULT 3,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (lead_id) REFERENCES leads(id) ON DELETE CASCADE,
    FOREIGN KEY (service_id) REFERENCES services(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id TEXT PRIMARY KEY,
    lead_id TEXT NOT NULL,
    deal_id TEXT,
    channel TEXT NOT NULL CHECK(
        channel IN (
            'gmail', 'whatsapp_click', 'whatsapp_baileys',
            'linkedin_dm', 'instagram_dm', 'telegram_stub', 'sms_stub'
        )
    ),
    direction TEXT NOT NULL CHECK(direction IN ('outbound', 'inbound')),
    status TEXT NOT NULL DEFAULT 'draft' CHECK(
        status IN (
            'draft', 'pending_approval', 'approved', 'sent',
            'delivered', 'failed', 'received', 'rejected'
        )
    ),
    subject TEXT,
    body TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT 'en',
    external_message_id TEXT,
    thread_id TEXT,
    in_reply_to TEXT,
    intent TEXT,
    is_autonomous INTEGER NOT NULL DEFAULT 0,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    error_message TEXT,
    sent_at TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (lead_id) REFERENCES leads(id) ON DELETE CASCADE,
    FOREIGN KEY (deal_id) REFERENCES deals(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS approval_queue (
    id TEXT PRIMARY KEY,
    lead_id TEXT NOT NULL,
    deal_id TEXT,
    message_id TEXT,
    action_type TEXT NOT NULL CHECK(
        action_type IN (
            'initial_outreach', 'pricing', 'discount', 'contract',
            'escalation', 'guardrail_violation', 'manual_handoff'
        )
    ),
    reason TEXT NOT NULL,
    risk_flags_json TEXT NOT NULL DEFAULT '[]',
    proposed_payload_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'pending' CHECK(
        status IN ('pending', 'approved', 'edited_approved', 'rejected', 'expired')
    ),
    decision_note TEXT,
    decided_at TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (lead_id) REFERENCES leads(id) ON DELETE CASCADE,
    FOREIGN KEY (deal_id) REFERENCES deals(id) ON DELETE SET NULL,
    FOREIGN KEY (message_id) REFERENCES messages(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS ai_runs (
    id TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    task_type TEXT NOT NULL CHECK(
        task_type IN ('extract', 'strategy', 'reply', 'classify', 'manual_handoff')
    ),
    lead_id TEXT,
    status TEXT NOT NULL CHECK(status IN ('success', 'fallback', 'failed')),
    latency_ms INTEGER NOT NULL DEFAULT 0,
    prompt_tokens_est INTEGER NOT NULL DEFAULT 0,
    completion_tokens_est INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS outreach_events (
    id TEXT PRIMARY KEY,
    event_type TEXT NOT NULL CHECK(
        event_type IN ('send', 'reply', 'meeting', 'close_won', 'close_lost', 'opt_out', 'rate_warning')
    ),
    channel TEXT,
    service_id TEXT,
    strategy_tag TEXT,
    lead_id TEXT,
    deal_id TEXT,
    value REAL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id TEXT PRIMARY KEY,
    actor TEXT NOT NULL CHECK(actor IN ('user', 'system', 'worker')),
    action TEXT NOT NULL,
    entity_type TEXT,
    entity_id TEXT,
    details_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_leads_email_norm ON leads(email_normalized) WHERE email_normalized IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_leads_phone_norm ON leads(phone_normalized) WHERE phone_normalized IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_leads_status_dnc ON leads(status, do_not_contact);
CREATE INDEX IF NOT EXISTS idx_jobs_status_created ON lead_jobs(status, created_at);
CREATE INDEX IF NOT EXISTS idx_deals_next_followup ON deals(next_followup_at, stage);
CREATE INDEX IF NOT EXISTS idx_messages_lead_created ON messages(lead_id, created_at);
CREATE INDEX IF NOT EXISTS idx_messages_ext_id ON messages(external_message_id);
CREATE INDEX IF NOT EXISTS idx_approvals_status_created ON approval_queue(status, created_at);
CREATE INDEX IF NOT EXISTS idx_outreach_events_date_type ON outreach_events(event_type, channel, created_at);

-- Seed 8 Default Service Categories
INSERT OR IGNORE INTO services (
    id, slug, name, category, description, currency, target_price, floor_price,
    max_discount_pct, delivery_time_days, value_props_json, faq_json,
    objection_scripts_json, is_active, is_custom, created_at, updated_at
) VALUES
(
    '00000000-0000-4000-8000-000000000001',
    'website-development',
    'Website Development',
    'Website Development',
    'Fast, mobile-first business websites with SEO fundamentals, lead capture forms, and WhatsApp/call CTAs designed to turn local visitors into paying customers.',
    'INR',
    25000,
    18000,
    15,
    10,
    '["Mobile-first responsive design built for local & global search","Direct WhatsApp, call, and inquiry form integration","Fast load speed with SSL-ready deployment on free/low-cost hosting","Basic on-page SEO and Google Business integration"]',
    '[{"q":"How long does a business website take?","a":"Standard business websites launch in 7 to 10 days including revisions and mobile testing."},{"q":"Do I have to pay monthly maintenance?","a":"No mandatory monthly fee — we deploy on reliable low-cost or free-tier hosting and hand over full access."}]',
    '[{"objection":"Too expensive","response":"We can phase the launch starting with a high-converting 5-page core site that pays for itself with just 2–3 new customer inquiries."},{"objection":"We already get customers from Instagram/WhatsApp","response":"A website gives those leads a trusted storefront on Google so buyers who search before messaging convert faster."}]',
    1, 0, '2026-12-30T00:00:00+00:00', '2026-12-30T00:00:00+00:00'
),
(
    '00000000-0000-4000-8000-000000000002',
    'ai-chatbot-development',
    'AI Chatbot Development',
    'AI Chatbot Development',
    '24/7 AI sales and support chatbots for websites and WhatsApp that answer FAQs, qualify leads, capture contact details, and book appointments automatically.',
    'INR',
    35000,
    24000,
    15,
    12,
    '["Instant 24/7 replies so leads never bounce to competitors","Trained on your exact catalog, pricing FAQs, and policies","Automatic lead qualification and booking link handoff","Runs on free/low-cost AI APIs or local models"]',
    '[{"q":"Will the chatbot give wrong answers about pricing?","a":"No — we restrict it with deterministic rules and your approved FAQ knowledge base, escalating unusual quotes to you."},{"q":"Can it reply in Hindi or Hinglish?","a":"Yes, it automatically matches English, Hindi, or Hinglish based on how your customer writes."}]',
    '[{"objection":"My customers prefer talking to a human","response":"The bot handles repetitive questions like timing, location, and pricing instantly, then hands hot buyers straight to you."},{"objection":"Not sure we have enough inquiries yet","response":"Even 1–2 missed evening inquiries per week cost more than setting up an automated responder once."}]',
    1, 0, '2026-12-30T00:00:00+00:00', '2026-12-30T00:00:00+00:00'
),
(
    '00000000-0000-4000-8000-000000000003',
    'ai-automation',
    'AI Automation',
    'AI Automation',
    'End-to-end AI workflows for lead follow-ups, email triage, document extraction, content repurposing, and smart CRM updates using zero/low-cost automation stacks.',
    'INR',
    40000,
    28000,
    15,
    14,
    '["Eliminates repetitive manual copy-paste and follow-up work","Smart AI triage for emails, PDFs, and customer requests","Zero vendor lock-in using Python, open-source tools, and free-tier APIs","Clear audit trail and human approval gates for sensitive steps"]',
    '[{"q":"Do we need expensive monthly SaaS subscriptions?","a":"We prioritize self-hosted, open-source, and free-tier integrations to keep recurring costs near zero."},{"q":"What if the AI makes a mistake on a sensitive action?","a":"We add approval checkpoints so routine tasks run automatically while critical actions wait for your click."}]',
    '[{"objection":"We already have staff doing this manually","response":"AI automation lets your team focus on closing sales and serving clients instead of losing 2–3 hours daily to admin work."},{"objection":"Sounds too technical to maintain","response":"You get a simple dashboard with pause/resume buttons and plain-English alerts — no coding required."}]',
    1, 0, '2026-12-30T00:00:00+00:00', '2026-12-30T00:00:00+00:00'
),
(
    '00000000-0000-4000-8000-000000000004',
    'business-process-automation',
    'Business Process Automation',
    'Business Process Automation',
    'Automate invoicing, order tracking, inventory alerts, onboarding checklists, and spreadsheet-to-CRM reporting to cut operational errors and save hours every week.',
    'INR',
    45000,
    30000,
    15,
    16,
    '["Replaces error-prone spreadsheets with reliable automated pipelines","Automated payment reminders, invoices, and status notifications","Real-time operational visibility across orders and tasks","Built to scale cleanly as your business grows"]',
    '[{"q":"Can this work with our existing Google Sheets and Gmail?","a":"Yes, we connect directly with Google Workspace tools, email, and standard CSV/PDF exports."},{"q":"Will this disrupt our current operations?","a":"We run the new workflow alongside your existing process first and switch over only after testing."}]',
    '[{"objection":"We are not ready to change our whole system","response":"We start with one high-friction bottleneck like invoicing or lead tracking, prove ROI in two weeks, and expand only if you want to."},{"objection":"Can we do this next quarter?","response":"Starting a lightweight pilot now saves hours every week immediately — I can share a simple 1-page scope with zero obligation."}]',
    1, 0, '2026-12-30T00:00:00+00:00', '2026-12-30T00:00:00+00:00'
),
(
    '00000000-0000-4000-8000-000000000005',
    'web-applications',
    'Web Applications',
    'Web Applications',
    'Custom full-stack web apps including booking portals, client dashboards, B2B ordering systems, and internal CRMs built with fast modern frameworks.',
    'USD',
    1800,
    1200,
    15,
    28,
    '["Custom workflows tailored to your exact business model","Role-based access, secure authentication, and clean UI","API-ready architecture supporting mobile browsers and integrations","Full source-code ownership with documentation"]',
    '[{"q":"Can we start with an MVP and add features later?","a":"Yes, we scope a lean v1 MVP first so you can validate with real users before investing in phase two."},{"q":"Is it mobile friendly?","a":"Every web app we build is responsive across desktop, tablet, and mobile browsers."}]',
    '[{"objection":"Budget is tight for a custom app","response":"We can ship the core MVP workflow first to stay within budget and keep advanced analytics or extras for phase two."},{"objection":"Off-the-shelf software is cheaper","response":"Off-the-shelf tools charge per-seat forever and still miss key workflows. A focused custom app removes monthly bloat and fits your team."}]',
    1, 0, '2026-12-30T00:00:00+00:00', '2026-12-30T00:00:00+00:00'
),
(
    '00000000-0000-4000-8000-000000000006',
    'software-development',
    'Software Development',
    'Software Development',
    'Custom backend APIs, data pipelines, desktop utilities, and third-party integrations engineered for reliability, security, and maintainability.',
    'USD',
    2200,
    1500,
    15,
    30,
    '["Clean, tested architecture built for long-term maintainability","Secure authentication, encryption at rest, and API hardening","Automated deployment scripts and clear handover docs","Flexible milestone-based delivery"]',
    '[{"q":"Do we own the source code?","a":"Yes, 100% of the repository, documentation, and deployment configs belong to you upon completion."},{"q":"How do you handle changes during development?","a":"We work in clear weekly milestones so you can review progress early and adjust priorities without surprises."}]',
    '[{"objection":"We had a bad experience with a developer before","response":"We work with transparent weekly demos, automated tests, and milestone billing so you only pay as verified deliverables ship."},{"objection":"Need to discuss with my co-founder first","response":"Happy to put together a concise technical summary and milestone timeline you can review together — what date works for a quick follow-up?"}]',
    1, 0, '2026-12-30T00:00:00+00:00', '2026-12-30T00:00:00+00:00'
),
(
    '00000000-0000-4000-8000-000000000007',
    'digital-solutions',
    'Digital Solutions',
    'Digital Solutions',
    'Complete digital growth bundles combining Google Business optimization, landing pages, CRM setup, analytics tracking, and lead-capture funnels.',
    'INR',
    20000,
    14000,
    15,
    10,
    '["Unified digital presence across Google Search, Maps, and web","Conversion-tracked landing pages and inquiry funnels","Automated lead logging so no prospect falls through the cracks","Practical, no-fluff setup built for measurable ROI"]',
    '[{"q":"Is this suitable for a small local shop or clinic?","a":"Yes, it is specifically designed for local businesses that want more inbound calls and walk-ins without big agency retainers."},{"q":"How will we measure results?","a":"We set up simple inquiry and conversion tracking so you see exact calls, clicks, and form leads each month."}]',
    '[{"objection":"We tried digital marketing before and saw no results","response":"Most agencies sell likes and impressions. We fix the foundation — search visibility, fast landing pages, and instant lead follow-up."}]',
    1, 0, '2026-12-30T00:00:00+00:00', '2026-12-30T00:00:00+00:00'
),
(
    '00000000-0000-4000-8000-000000000008',
    'online-monetization',
    'Other Online Monetization Services',
    'Online Monetization',
    'Digital product funnels, membership/payment setup, newsletter monetization, affiliate/SEO landing systems, and automated upsell sequences to grow online revenue.',
    'USD',
    900,
    600,
    20,
    14,
    '["Turn existing traffic or audience into recurring digital revenue","Zero/low-fee checkout, booking, and digital delivery setup","Automated email follow-up sequences for abandoned inquiries","Clear revenue and conversion attribution per funnel"]',
    '[{"q":"Do I need a huge audience to start monetizing online?","a":"No — a focused high-ticket offer, consultation funnel, or paid booking link converts well even with modest traffic."},{"q":"Can you integrate payment links and booking calendars?","a":"Yes, we connect standard payment links, Google Calendar/Cal.com free tiers, and automated confirmation emails."}]',
    '[{"objection":"Not sure what digital product or offer to sell first","response":"We start by auditing your highest-margin existing service and packaging it into a simple online booking or paid-consultation funnel."}]',
    1, 0, '2026-12-30T00:00:00+00:00', '2026-12-30T00:00:00+00:00'
);
