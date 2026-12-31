import { useCallback, useEffect, useState } from 'react';
import {
  Users,
  Send,
  MessageSquare,
  CalendarCheck,
  Trophy,
  ShieldAlert,
  RefreshCw,
} from 'lucide-react';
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
