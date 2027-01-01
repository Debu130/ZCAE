import { useCallback, useEffect, useState } from 'react';
import { Bell, Cpu, Gauge, Lock, Mail, Smartphone } from 'lucide-react';
import { Tabs } from '../components/ui/Tabs';
import { Skeleton } from '../components/ui/Skeleton';
import { AiHubTab } from '../components/settings/AiHubTab';
import { GmailTab } from '../components/settings/GmailTab';
import { BaileysTab } from '../components/settings/BaileysTab';
import { AlertsBookingTab } from '../components/settings/AlertsBookingTab';
import { OutreachLimitsTab } from '../components/settings/OutreachLimitsTab';
import { SecurityTab } from '../components/settings/SecurityTab';
import { ModeConfigCard } from '../components/settings/ModeConfigCard';
import { useAppConfig } from '../hooks/useAppConfig';
import { api } from '../lib/apiClient';
import { adaptSettingsFromApi } from '../lib/adapters';
import type { AppSettings } from '../types/api';

type SettingsTabKey = 'ai_hub' | 'gmail' | 'baileys' | 'alerts' | 'limits' | 'security';

const DEFAULT_SETTINGS: AppSettings = {
  gmail: {
    mode: 'smtp_imap',
    email: '',
    smtp_host: 'smtp.gmail.com',
    smtp_port: 465,
    imap_host: 'imap.gmail.com',
    imap_port: 993,
    has_app_password: false,
    has_oauth_client_secret: false,
    oauth_connected: false,
  },
  baileys: {
    enabled: false,
    base_url: 'http://127.0.0.1:3001',
    has_sidecar_token: false,
    per_minute_cap: 3,
    per_hour_cap: 20,
    daily_cap: 80,
    jitter_min_ms: 4000,
    jitter_max_ms: 12000,
  },
  alerts: {
    telegram_enabled: false,
    has_bot_token: false,
    telegram_chat_id: '',
    email_enabled: false,
    alert_email_recipients: [],
    notify_on_new_approval: true,
    notify_on_escalation: true,
    notify_on_reply: false,
    notify_on_rate_warning: true,
    notify_daily_summary: false,
  },
  booking: {
    booking_url: '',
    provider_label: 'Cal.com',
  },
  outreach: {
    engine_state: 'paused',
    daily_gmail_cap: 50,
    gmail_safe_warning_threshold: 35,
    min_delay_seconds: 15,
    max_delay_seconds: 45,
    working_hours_start: '09:00',
    working_hours_end: '20:00',
    deduplicate_email: true,
    deduplicate_phone: true,
    auto_opt_out_keywords: ['stop', 'unsubscribe', 'not interested', 'remove me'],
  },
  security: {
    password_enabled: false,
    session_ttl_hours: 24,
    secrets_encrypted_at_rest: true,
  },
};

export function SettingsPage() {
  const { config } = useAppConfig();
  const isStandalone = config.operatingMode === 'standalone';
  const [tab, setTab] = useState<SettingsTabKey>('ai_hub');
  const [settings, setSettings] = useState<AppSettings>(DEFAULT_SETTINGS);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    if (isStandalone) {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const data = await api.get<unknown>('/settings');
      if (data) {
        setSettings(adaptSettingsFromApi(data, DEFAULT_SETTINGS));
      }
    } catch {
      // keep safe defaults while API is offline
    } finally {
      setLoading(false);
    }
  }, [isStandalone]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="space-y-5">
      <ModeConfigCard />

      {!isStandalone && (
        <>
          <Tabs
            variant="underline"
            value={tab}
            onChange={setTab}
            options={[
              { value: 'ai_hub', label: 'AI Hub', icon: <Cpu className="h-3.5 w-3.5" /> },
              { value: 'gmail', label: 'Gmail', icon: <Mail className="h-3.5 w-3.5" /> },
              { value: 'baileys', label: 'Baileys Sidecar', icon: <Smartphone className="h-3.5 w-3.5" /> },
              { value: 'alerts', label: 'Alerts & Booking', icon: <Bell className="h-3.5 w-3.5" /> },
              { value: 'limits', label: 'Outreach Limits', icon: <Gauge className="h-3.5 w-3.5" /> },
              { value: 'security', label: 'Security', icon: <Lock className="h-3.5 w-3.5" /> },
            ]}
          />

          {loading && tab !== 'ai_hub' ? (
            <Skeleton className="h-72 w-full rounded-xl" />
          ) : (
            <>
              {tab === 'ai_hub' && <AiHubTab />}
              {tab === 'gmail' && <GmailTab settings={settings} onSaved={load} />}
              {tab === 'baileys' && <BaileysTab settings={settings} onSaved={load} />}
              {tab === 'alerts' && <AlertsBookingTab settings={settings} onSaved={load} />}
              {tab === 'limits' && <OutreachLimitsTab settings={settings} onSaved={load} />}
              {tab === 'security' && <SecurityTab settings={settings} onSaved={load} />}
            </>
          )}
        </>
      )}
    </div>
  );
}
