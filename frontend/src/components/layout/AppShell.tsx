import { useCallback, useEffect, useState } from 'react';
import { Outlet, useLocation, useNavigate } from 'react-router-dom';
import { AlertTriangle, Menu, WifiOff, Smartphone, Server } from 'lucide-react';
import { Sidebar } from './Sidebar';
import { BottomNav } from './BottomNav';
import { ErrorBoundary } from '../ui/ErrorBoundary';
import { ZcaeLogo } from '../ui/ZcaeLogo';
import { useAuth } from '../../hooks/useAuth';
import { useAppConfig } from '../../hooks/useAppConfig';
import { usePolling } from '../../hooks/usePolling';
import { api } from '../../lib/apiClient';
import { adaptAnalyticsOverviewFromApi } from '../../lib/adapters';
import type { OutreachEngineState } from '../../types/api';

const PAGE_TITLES: Record<string, string> = {
  '/': 'ZCAE',
  '/chat': 'AI Chat',
  '/leads': 'Leads',
  '/approvals': 'Approval Queue',
  '/conversations': 'Inbox',
  '/services': 'Services',
  '/settings': 'Settings',
};

export function AppShell() {
  const { status, apiOffline, logout } = useAuth();
  const { config } = useAppConfig();
  const location = useLocation();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [pendingApprovals, setPendingApprovals] = useState(0);
  const [engineState, setEngineState] = useState<OutreachEngineState>('running');

  const isStandalone = config.operatingMode === 'standalone';

  const fetchShellStatus = useCallback(async () => {
    try {
      const [rawOv, rawSettings] = await Promise.allSettled([
        api.get<unknown>('/analytics/overview', undefined, { skipAuthRedirect: true }),
        api.get<{ settings?: { outreach_paused?: boolean } }>('/settings', undefined, {
          skipAuthRedirect: true,
        }),
      ]);
      const paused =
        rawSettings.status === 'fulfilled'
          ? Boolean(rawSettings.value?.settings?.outreach_paused)
          : false;
      const nextEngine: OutreachEngineState = paused ? 'paused' : 'running';
      setEngineState(nextEngine);
      if (rawOv.status === 'fulfilled' && rawOv.value) {
        const adapted = adaptAnalyticsOverviewFromApi(rawOv.value, nextEngine);
        setPendingApprovals(adapted.kpis.pending_approvals ?? 0);
      }
    } catch {
      // handled silently in shell; individual pages show details
    }
  }, []);

  useEffect(() => {
    void fetchShellStatus();
  }, [fetchShellStatus, location.pathname, config.operatingMode]);

  usePolling(fetchShellStatus, 15000, isStandalone || !apiOffline);

  const pageTitle =
    PAGE_TITLES[location.pathname] ??
    (location.pathname.startsWith('/leads/') ? 'Lead Detail' : 'ZCAE');

  const showSecurityWarning = Boolean(
    !isStandalone && status && !status.is_localhost && !status.password_enabled
  );

  return (
    <div className="min-h-screen bg-canvas">
      {/* Desktop Sidebar & Mobile Drawer */}
      <Sidebar
        pendingApprovals={pendingApprovals}
        engineState={engineState}
        apiOffline={!isStandalone && apiOffline}
        isStandalone={isStandalone}
        passwordEnabled={Boolean(!isStandalone && status?.password_enabled)}
        user={isStandalone ? null : status?.user}
        onLogout={() => void logout()}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />

      <div className="lg:pl-60 flex min-h-screen flex-col">
        {/* Clean Google Material 3 App Bar */}
        <header className="sticky top-0 z-30 border-b border-[#E8EAED] bg-white/95 backdrop-blur-md pt-safe">
          <div className="flex h-14 items-center justify-between px-3 sm:px-4 lg:px-6">
            <div className="flex items-center gap-2 min-w-0">
              <button
                type="button"
                onClick={() => setMobileOpen(true)}
                aria-label="Open navigation menu"
                className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-[#444746] hover:bg-surface-tonal lg:hidden transition-colors"
              >
                <Menu className="h-5 w-5" />
              </button>
              <ZcaeLogo size={28} className="shrink-0 lg:hidden" />
              <h1 className="truncate text-[17px] font-semibold tracking-tight text-[#1F1F1F]">
                {pageTitle}
              </h1>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              <button
                type="button"
                onClick={() => navigate('/settings')}
                className="inline-flex items-center gap-1.5 rounded-full bg-surface-tonal border border-[#E0E2EC] px-2.5 py-1 text-[11px] font-medium text-[#444746] hover:bg-surface-high transition-colors"
              >
                {isStandalone ? (
                  <>
                    <Smartphone className="h-3 w-3 text-gblue" />
                    <span>On-Device</span>
                  </>
                ) : apiOffline ? (
                  <>
                    <Server className="h-3 w-3 text-rose-500" />
                    <span className="text-rose-700">Offline</span>
                  </>
                ) : (
                  <>
                    <Server className="h-3 w-3 text-ggreen" />
                    <span>Connected</span>
                  </>
                )}
              </button>

              <span
                className={`hidden sm:inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-medium ${
                  !isStandalone && apiOffline
                    ? 'bg-rose-50 text-rose-700'
                    : engineState === 'running'
                      ? 'bg-emerald-50 text-emerald-700'
                      : 'bg-amber-50 text-amber-800'
                }`}
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    !isStandalone && apiOffline
                      ? 'bg-rose-500'
                      : engineState === 'running'
                        ? 'bg-emerald-500'
                        : 'bg-amber-500'
                  }`}
                />
                {!isStandalone && apiOffline
                  ? 'Offline'
                  : engineState === 'running'
                    ? 'Active'
                    : 'Paused'}
              </span>
            </div>
          </div>
        </header>

        {!isStandalone && apiOffline && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-800 lg:px-6">
            <div className="flex items-center gap-2">
              <WifiOff className="h-4 w-4 shrink-0 text-rose-600" />
              <span>
                <strong>Mode A backend unreachable.</strong> Connect your server in Settings or switch to Mode B.
              </span>
            </div>
            <button
              type="button"
              onClick={() => navigate('/settings')}
              className="rounded-full bg-white border border-rose-200 px-3 py-1 text-[11px] font-semibold text-rose-700"
            >
              Configure
            </button>
          </div>
        )}

        {showSecurityWarning && !apiOffline && (
          <div className="flex items-center gap-2.5 border-b border-amber-200 bg-amber-50 px-4 py-2 text-xs text-amber-900 lg:px-6">
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600" />
            <span>
              Non-localhost access without password. Enable protection in <strong>Settings</strong>.
            </span>
          </div>
        )}

        <main className="flex-1 p-4 lg:p-6 pb-nav-safe lg:pb-6">
          <div key={location.pathname} className="mx-auto max-w-[1280px] zcae-page-enter">
            <ErrorBoundary>
              <Outlet />
            </ErrorBoundary>
          </div>
        </main>
      </div>

      {/* Mobile Material 3 Bottom Nav */}
      <BottomNav />
    </div>
  );
}
