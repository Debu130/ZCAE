import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Users,
  Send,
  MessageSquare,
  CalendarCheck,
  Trophy,
  ShieldAlert,
  RefreshCw,
  Sparkles,
} from 'lucide-react';
import { ZcaeLogo } from '../components/ui/ZcaeLogo';
import { RateWarningBanner } from '../components/dashboard/RateWarningBanner';
import { AiBrainSwitch } from '../components/dashboard/AiBrainSwitch';
import { AiProviderSearch } from '../components/dashboard/AiProviderSearch';
import { OutreachControlBar } from '../components/dashboard/OutreachControlBar';
import { KpiCard } from '../components/dashboard/KpiCard';
import { ConversionCharts } from '../components/dashboard/ConversionCharts';
import { ConversionTable } from '../components/dashboard/ConversionTable';
import { ActivityFeed } from '../components/dashboard/ActivityFeed';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '../components/ui/Card';
import { Tabs } from '../components/ui/Tabs';
import { Skeleton } from '../components/ui/Skeleton';
import { Button } from '../components/ui/Button';
import { useToast } from '../hooks/useToast';
import { useAuth } from '../hooks/useAuth';
import { useAppConfig } from '../hooks/useAppConfig';
import { usePolling } from '../hooks/usePolling';
import { api } from '../lib/apiClient';
import {
  adaptAnalyticsOverviewFromApi,
  adaptServiceConversionRow,
  adaptStrategyConversionRow,
} from '../lib/adapters';
import { formatCombinedRevenue } from '../lib/format';
import type {
  AnalyticsOverview,
  ConversionRow,
  OutreachEngineState,
} from '../types/api';

const EMPTY_OVERVIEW: AnalyticsOverview = {
  kpis: {
    total_leads: 0,
    outreach_sent_total: 0,
    outreach_sent_today: 0,
    replies_received: 0,
    meetings_booked: 0,
    deals_closed: 0,
    revenue_inr: 0,
    revenue_usd: 0,
    pending_approvals: 0,
  },
  engine_state: 'paused',
  rate_warning: null,
  recent_activity: [],
};

export function DashboardPage() {
  const { toast } = useToast();
  const { apiOffline } = useAuth();
  const [overview, setOverview] = useState<AnalyticsOverview>(EMPTY_OVERVIEW);
  const [byService, setByService] = useState<ConversionRow[]>([]);
  const [byStrategy, setByStrategy] = useState<ConversionRow[]>([]);
  const [dailyGmailCap, setDailyGmailCap] = useState(50);
  const [dailyBaileysCap, setDailyBaileysCap] = useState(80);
  const [mode, setMode] = useState<'service' | 'strategy'>('service');
  const [loading, setLoading] = useState(true);
  const [controlBusy, setControlBusy] = useState(false);

  const loadData = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const [ov, srv, strat, settings] = await Promise.allSettled([
        api.get<unknown>('/analytics/overview'),
        api.get<unknown>('/analytics/by-service'),
        api.get<unknown>('/analytics/by-strategy'),
        api.get<unknown>('/settings'),
      ]);

      let engineState: OutreachEngineState = 'running';
      if (settings.status === 'fulfilled' && settings.value) {
        const raw = settings.value as {
          settings?: {
            outreach_paused?: boolean;
            daily_send_limit?: number;
            baileys_daily_limit?: number;
          };
          outreach?: { daily_gmail_cap?: number; engine_state?: OutreachEngineState };
          baileys?: { daily_cap?: number };
        };
        const flat = raw.settings;
        if (flat) {
          engineState = flat.outreach_paused ? 'paused' : 'running';
          setDailyGmailCap(flat.daily_send_limit ?? 100);
          setDailyBaileysCap(flat.baileys_daily_limit ?? 60);
        } else {
          engineState = raw.outreach?.engine_state ?? 'running';
          setDailyGmailCap(raw.outreach?.daily_gmail_cap ?? 50);
          setDailyBaileysCap(raw.baileys?.daily_cap ?? 80);
        }
      }

      if (ov.status === 'fulfilled' && ov.value) {
        const adapted = adaptAnalyticsOverviewFromApi(ov.value, engineState);
        setOverview({
          ...EMPTY_OVERVIEW,
          ...adapted,
          kpis: { ...EMPTY_OVERVIEW.kpis, ...(adapted.kpis || {}) },
          recent_activity: adapted.recent_activity || [],
        });
      }
      if (srv.status === 'fulfilled' && srv.value) {
        const list = Array.isArray(srv.value)
          ? srv.value
          : (srv.value as { items?: unknown[] }).items || [];
        setByService(list.map(adaptServiceConversionRow));
      }
      if (strat.status === 'fulfilled' && strat.value) {
        const list = Array.isArray(strat.value)
          ? strat.value
          : (strat.value as { items?: unknown[] }).items || [];
        setByStrategy(list.map(adaptStrategyConversionRow));
      }
    } finally {
      if (!silent) setLoading(false);
    }
  }, []);

  const { config } = useAppConfig();
  useEffect(() => {
    void loadData(false);
  }, [loadData, config.operatingMode]);

  usePolling(() => loadData(true), 20000);

  const handleEngineState = async (next: OutreachEngineState) => {
    setControlBusy(true);
    try {
      await api.post('/settings/pause', {
        paused: next !== 'running',
        reason: next === 'stopped' ? 'Stopped from dashboard' : next === 'paused' ? 'Paused from dashboard' : 'Resumed from dashboard',
      });
      setOverview((prev) => ({ ...prev, engine_state: next }));
      toast(`Outreach engine set to ${next}`, { variant: 'success' });
    } catch (err) {
      toast('Failed to update engine state', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setControlBusy(false);
    }
  };

  const handleUpdateCaps = async (gmailCap: number, baileysCap: number) => {
    setControlBusy(true);
    try {
      await api.put('/settings', {
        settings: {
          daily_send_limit: gmailCap,
          baileys_daily_limit: baileysCap,
        },
      });
      setDailyGmailCap(gmailCap);
      setDailyBaileysCap(baileysCap);
      toast('Daily caps updated', { variant: 'success' });
    } catch (err) {
      toast('Failed to save caps', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setControlBusy(false);
    }
  };

  const activeRows = mode === 'service' ? byService : byStrategy;
  const kpis = overview.kpis;
  const isStandalone = config.operatingMode === 'standalone';

  return (
    <div className="space-y-4 sm:space-y-5">
      {/* Vibrant Executive Hero Card */}
      <div className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-[#1E40AF] via-[#4F46E5] to-[#7C3AED] p-5 text-white shadow-[0_10px_30px_rgba(79,70,229,0.22)]">
        <div className="pointer-events-none absolute -right-10 -top-10 h-40 w-40 rounded-full bg-white/15 blur-2xl" />
        <div className="pointer-events-none absolute -bottom-12 left-1/3 h-36 w-36 rounded-full bg-sky-300/20 blur-2xl" />
        <div className="relative flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3.5 min-w-0">
            <ZcaeLogo size={46} className="shrink-0 ring-2 ring-white/40 shadow-lg" />
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-lg font-bold tracking-tight text-white">ZCAE Executive</h2>
                <span className="inline-flex items-center rounded-full bg-white/20 backdrop-blur-sm px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-white">
                  {isStandalone ? 'On-Device' : 'Connected'}
                </span>
              </div>
              <p className="mt-0.5 text-xs text-indigo-100/95">
                Zero-cost AI sales brain, outreach &amp; deal tracking in one smooth workspace.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <Link
              to="/chat"
              className="inline-flex items-center gap-1.5 rounded-full bg-white px-4 py-2 text-xs font-semibold text-[#3730A3] shadow-sm hover:bg-indigo-50 transition-colors"
            >
              <Sparkles className="h-3.5 w-3.5 text-[#4F46E5]" />
              <span>AI Chat</span>
            </Link>
            <Link
              to="/leads"
              className="inline-flex items-center gap-1.5 rounded-full bg-white/15 border border-white/30 backdrop-blur-sm px-4 py-2 text-xs font-semibold text-white hover:bg-white/25 transition-colors"
            >
              <Users className="h-3.5 w-3.5" />
              <span>Leads</span>
            </Link>
          </div>
        </div>
      </div>

      <AiBrainSwitch />
      <AiProviderSearch apiOffline={!isStandalone && apiOffline} />
      <RateWarningBanner warning={overview.rate_warning} />

      <OutreachControlBar
        engineState={overview.engine_state}
        dailyGmailCap={dailyGmailCap}
        dailyBaileysCap={dailyBaileysCap}
        sentToday={kpis.outreach_sent_today}
        busy={controlBusy}
        onChangeState={handleEngineState}
        onUpdateCaps={handleUpdateCaps}
      />

      {/* 6 KPI Cards */}
      {loading ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
          {Array.from({ length: 6 }).map((_, idx) => (
            <Skeleton key={idx} className="h-[116px] rounded-xl" />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
          <KpiCard
            label="Total Leads"
            value={kpis.total_leads.toLocaleString()}
            sublabel={isStandalone ? 'On-Device CRM' : 'In SQLite CRM'}
            icon={<Users className="h-4 w-4" />}
            accent="slate"
            to="/leads"
          />
          <KpiCard
            label="Outreach Sent"
            value={kpis.outreach_sent_total.toLocaleString()}
            sublabel={`${kpis.outreach_sent_today} sent today`}
            icon={<Send className="h-4 w-4" />}
            accent="sky"
            to="/conversations"
          />
          <KpiCard
            label="Replies Received"
            value={kpis.replies_received.toLocaleString()}
            sublabel="All channels"
            icon={<MessageSquare className="h-4 w-4" />}
            accent="indigo"
            to="/conversations"
          />
          <KpiCard
            label="Meetings Booked"
            value={kpis.meetings_booked.toLocaleString()}
            sublabel="Cal.com / GCal"
            icon={<CalendarCheck className="h-4 w-4" />}
            accent="indigo"
            to="/leads"
          />
          <KpiCard
            label="Deals Closed"
            value={kpis.deals_closed.toLocaleString()}
            sublabel={formatCombinedRevenue(kpis.revenue_inr, kpis.revenue_usd)}
            icon={<Trophy className="h-4 w-4" />}
            accent="emerald"
            to="/leads"
          />
          <KpiCard
            label="Pending Approvals"
            value={kpis.pending_approvals.toLocaleString()}
            sublabel={kpis.pending_approvals > 0 ? 'Needs review' : 'All clear'}
            icon={<ShieldAlert className="h-4 w-4" />}
            accent={kpis.pending_approvals > 0 ? 'amber' : 'slate'}
            to="/approvals"
          />
        </div>
      )}

      {/* Conversion Tracking & Activity Feed */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader className="flex-wrap">
            <div>
              <CardTitle>Conversion Tracking</CardTitle>
              <CardDescription>
                Real reply, meeting, and close rates computed from CRM outcomes.
              </CardDescription>
            </div>
            <div className="flex items-center gap-2">
              <Tabs
                value={mode}
                onChange={setMode}
                options={[
                  { value: 'service', label: 'Per Service' },
                  { value: 'strategy', label: 'Per Strategy' },
                ]}
              />
              <Button
                variant="ghost"
                size="sm"
                onClick={() => void loadData(false)}
                title="Refresh metrics"
                aria-label="Refresh metrics"
              >
                <RefreshCw className="h-3.5 w-3.5" />
              </Button>
            </div>
          </CardHeader>
          <CardContent className="space-y-5">
            <ConversionCharts rows={activeRows} />
            <ConversionTable rows={activeRows} mode={mode} />
          </CardContent>
        </Card>

        <Card className="flex flex-col">
          <CardHeader>
            <div>
              <CardTitle>Recent Activity</CardTitle>
              <CardDescription>Latest outreach & pipeline events</CardDescription>
            </div>
          </CardHeader>
          <CardContent className="flex-1 max-h-[520px] overflow-y-auto">
            <ActivityFeed events={overview.recent_activity} />
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
