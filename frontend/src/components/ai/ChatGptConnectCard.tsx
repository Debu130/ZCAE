import { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  ExternalLink,
  Link2,
  Loader2,
  RefreshCw,
  ShieldCheck,
  Unlink,
  XCircle,
  Sparkles,
} from 'lucide-react';
import {
  disconnectChatGptOAuth,
  getChatGptOAuthStatus,
  refreshChatGptOAuth,
  startChatGptOAuth,
  verifyChatGptOAuth,
} from '../../api/client';
import { useAppConfig } from '../../hooks/useAppConfig';
import { useToast } from '../../hooks/useToast';
import { openExternalUrl } from '../../lib/native';
import {
  hasNativeChatGpt,
  nativeChatGptCancelAuth,
  onNativeChatGptStateChange,
} from '../../lib/nativeChatGpt';
import { cn } from '../../lib/cn';
import type { ChatGptOAuthState, ChatGptOAuthStatus } from '../../types/api';

interface StateMeta {
  label: string;
  description: string;
  badgeClass: string;
  borderClass: string;
  bgClass: string;
  icon: typeof CheckCircle2;
  iconClass: string;
  spin?: boolean;
}

export const CHATGPT_STATE_META: Record<ChatGptOAuthState, StateMeta> = {
  not_connected: {
    label: 'Not connected',
    description:
      'Connect your existing ChatGPT account with official OpenAI Sign in (OAuth 2.0 + PKCE). No API key required.',
    badgeClass: 'bg-slate-100 text-slate-700 border-slate-200',
    borderClass: 'border-[#E0E2EC]',
    bgClass: 'bg-white',
    icon: Link2,
    iconClass: 'text-[#5F6368]',
  },
  connecting: {
    label: 'Connecting…',
    description: 'Preparing official OpenAI OAuth 2.0 + PKCE authorization request…',
    badgeClass: 'bg-sky-50 text-sky-700 border-sky-200',
    borderClass: 'border-sky-200',
    bgClass: 'bg-sky-50/30',
    icon: Loader2,
    iconClass: 'text-sky-600',
    spin: true,
  },
  authorization_required: {
    label: 'Authorization required',
    description:
      'Complete sign-in and consent on OpenAI’s official authorization page, then return to ZCAE.',
    badgeClass: 'bg-amber-50 text-amber-800 border-amber-200',
    borderClass: 'border-amber-200',
    bgClass: 'bg-amber-50/30',
    icon: ExternalLink,
    iconClass: 'text-amber-600',
  },
  connected: {
    label: 'Connected',
    description:
      'Official ChatGPT session verified. Requests route directly to OpenAI Responses API without API keys.',
    badgeClass: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    borderClass: 'border-emerald-200',
    bgClass: 'bg-emerald-50/20',
    icon: CheckCircle2,
    iconClass: 'text-emerald-600',
  },
  expired: {
    label: 'Expired',
    description:
      'Your access token has expired. Refresh your session or reconnect your ChatGPT account.',
    badgeClass: 'bg-orange-50 text-orange-800 border-orange-200',
    borderClass: 'border-orange-200',
    bgClass: 'bg-orange-50/25',
    icon: Clock,
    iconClass: 'text-orange-600',
  },
  connection_failed: {
    label: 'Connection failed',
    description: 'The authorization or verification check did not succeed. Review the error below and retry.',
    badgeClass: 'bg-rose-50 text-rose-700 border-rose-200',
    borderClass: 'border-rose-200',
    bgClass: 'bg-rose-50/25',
    icon: XCircle,
    iconClass: 'text-rose-600',
  },
  disconnected: {
    label: 'Disconnected',
    description: 'Your ChatGPT session was disconnected and local encrypted tokens were wiped.',
    badgeClass: 'bg-slate-100 text-slate-600 border-slate-200',
    borderClass: 'border-[#E0E2EC]',
    bgClass: 'bg-white',
    icon: Unlink,
    iconClass: 'text-slate-500',
  },
};

function formatDateTime(iso: string | null | undefined): string | null {
  if (!iso) return null;
  try {
    return new Date(iso).toLocaleString(undefined, {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return iso;
  }
}

interface ChatGptConnectCardProps {
  compact?: boolean;
  onStatusChange?: (status: ChatGptOAuthStatus) => void;
  onOpenChat?: () => void;
  onGoToSettings?: () => void;
}

export function ChatGptConnectCard({
  compact = false,
  onStatusChange,
  onOpenChat,
  onGoToSettings,
}: ChatGptConnectCardProps) {
  const { config } = useAppConfig();
  const { toast } = useToast();
  const nativeSiwc = hasNativeChatGpt();
  const isStandalone = config.operatingMode === 'standalone' && !nativeSiwc;

  const [status, setStatus] = useState<ChatGptOAuthStatus | null>(null);
  const [authUrl, setAuthUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyAction, setBusyAction] = useState<'connect' | 'verify' | 'refresh' | 'disconnect' | null>(null);
  const [confirmDisconnect, setConfirmDisconnect] = useState(false);

  const onStatusChangeRef = useRef(onStatusChange);
  useEffect(() => {
    onStatusChangeRef.current = onStatusChange;
  }, [onStatusChange]);

  const loadStatus = useCallback(
    async (silent = false, notifyParent = false) => {
      if (!silent) setLoading(true);
      try {
        const res = await getChatGptOAuthStatus();
        setStatus(res);
        if (notifyParent) {
          onStatusChangeRef.current?.(res);
        }
      } catch (err) {
        if (!silent) {
          toast('Unable to load ChatGPT connection status', {
            description: err instanceof Error ? err.message : undefined,
            variant: 'error',
          });
        }
      } finally {
        if (!silent) setLoading(false);
      }
    },
    [toast]
  );

  useEffect(() => {
    void loadStatus(false, false);
  }, [loadStatus, config.operatingMode]);

  useEffect(() => {
    if (!nativeSiwc) return;
    let active = true;
    let removeFn: (() => Promise<void>) | null = null;
    void onNativeChatGptStateChange((next) => {
      if (!active) return;
      setStatus(next);
      onStatusChangeRef.current?.(next);
    }).then((handle) => {
      if (handle) {
        if (!active) {
          void handle.remove();
        } else {
          removeFn = () => handle.remove();
        }
      }
    });
    return () => {
      active = false;
      if (removeFn) void removeFn();
    };
  }, [nativeSiwc]);

  // Handle OAuth callback query params cleanly without full page reloads
  useEffect(() => {
    const checkCallbackParams = () => {
      const searchParams = new URLSearchParams(window.location.search);
      const hashQueryIdx = window.location.hash.indexOf('?');
      const hashParams =
        hashQueryIdx >= 0
          ? new URLSearchParams(window.location.hash.slice(hashQueryIdx + 1))
          : new URLSearchParams();

      const oauthParam = searchParams.get('oauth') || hashParams.get('oauth');
      if (oauthParam === 'chatgpt' || searchParams.has('chatgpt_oauth')) {
        void loadStatus(true, true).then(() => {
          toast('ChatGPT connection status refreshed', { variant: 'info' });
        });
        // Strip only OAuth params cleanly from URL bar without reload
        searchParams.delete('oauth');
        searchParams.delete('state');
        searchParams.delete('chatgpt_oauth');
        const nextSearch = searchParams.toString();
        const baseHash =
          hashQueryIdx >= 0 ? window.location.hash.slice(0, hashQueryIdx) : window.location.hash;
        const cleanUrl =
          window.location.pathname + (nextSearch ? `?${nextSearch}` : '') + baseHash;
        window.history.replaceState({}, '', cleanUrl);
      }
    };
    checkCallbackParams();
  }, [loadStatus, toast]);

  const handleConnect = async () => {
    if (isStandalone) {
      toast('Switch to Mode A (Connected Backend) to use official ChatGPT OAuth', {
        variant: 'warning',
      });
      onGoToSettings?.();
      return;
    }
    setBusyAction('connect');
    setStatus((prev) =>
      prev ? { ...prev, state: 'connecting', last_error: null } : prev
    );
    try {
      const started = await startChatGptOAuth();
      setAuthUrl(started.authorization_url);
      setStatus((prev) =>
        prev
          ? {
              ...prev,
              state: started.state || 'authorization_required',
              callback_url: started.callback_url || prev.callback_url,
            }
          : prev
      );
      if (started.authorization_url) {
        if (!nativeSiwc) {
          await openExternalUrl(started.authorization_url);
        }
        toast('Opened OpenAI authorization page', {
          description: nativeSiwc
            ? 'Complete sign-in in Chrome Custom Tabs — ZCAE will update automatically.'
            : 'Complete sign-in and approve permissions, then click Check Status.',
          variant: 'info',
        });
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to start ChatGPT authorization.';
      toast('Could not start ChatGPT sign-in', { description: msg, variant: 'error' });
      await loadStatus(true);
    } finally {
      setBusyAction(null);
    }
  };

  const handleVerify = async () => {
    setBusyAction('verify');
    try {
      const res = await verifyChatGptOAuth();
      setStatus(res.status);
      onStatusChange?.(res.status);
      if (res.ok) {
        toast('ChatGPT connection verified', {
          description:
            res.models.length > 0
              ? `${res.models.length} model(s) accessible via official endpoint.`
              : 'Session is active and valid.',
          variant: 'success',
        });
      } else {
        toast('Verification failed', {
          description: res.status.last_error || 'Check connection status and retry.',
          variant: 'warning',
        });
      }
    } catch (err) {
      toast('Verification error', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleRefresh = async () => {
    setBusyAction('refresh');
    try {
      const updated = await refreshChatGptOAuth(true);
      setStatus(updated);
      onStatusChange?.(updated);
      toast(
        updated.state === 'connected' ? 'Session refreshed' : 'Refresh did not restore connection',
        { variant: updated.state === 'connected' ? 'success' : 'warning' }
      );
    } catch (err) {
      toast('Failed to refresh ChatGPT session', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
      await loadStatus(true);
    } finally {
      setBusyAction(null);
    }
  };

  const handleDisconnect = async () => {
    setBusyAction('disconnect');
    try {
      const updated = await disconnectChatGptOAuth();
      setStatus(updated);
      setAuthUrl(null);
      setConfirmDisconnect(false);
      onStatusChange?.(updated);
      toast('ChatGPT disconnected', {
        description: 'Tokens revoked and cleared from encrypted vault.',
        variant: 'info',
      });
    } catch (err) {
      toast('Disconnect failed', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setBusyAction(null);
    }
  };

  if (loading && !status) {
    return (
      <div className="m3-surface border border-[#E0E2EC] p-4 flex items-center gap-2.5 text-xs text-[#5F6368]">
        <Loader2 className="h-4 w-4 animate-spin text-gblue" />
        <span>Checking official ChatGPT connection status…</span>
      </div>
    );
  }

  const effectiveState: ChatGptOAuthState = status?.state || 'not_connected';
  const meta = CHATGPT_STATE_META[effectiveState] || CHATGPT_STATE_META.not_connected;
  const Icon = meta.icon;
  const showPartialScopeWarning =
    (effectiveState === 'connected' || effectiveState === 'authorization_required') &&
    status?.has_plan_usage_scope === false;

  return (
    <div
      className={cn(
        'rounded-2xl border transition-colors',
        compact ? 'p-3.5 sm:p-4' : 'p-4 sm:p-5',
        meta.borderClass,
        meta.bgClass
      )}
    >
      {/* Header Row */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3 min-w-0">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-surface-tonal border border-[#E0E2EC]">
            <Sparkles className="h-5 w-5 text-gblue" />
          </div>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-sm font-semibold text-[#1F1F1F]">
                ChatGPT (Official Sign in)
              </h3>
              <span
                className={cn(
                  'inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium',
                  meta.badgeClass
                )}
              >
                <Icon className={cn('h-3 w-3', meta.iconClass, meta.spin && 'animate-spin')} />
                {meta.label}
              </span>
              {status?.plan_type && (
                <span className="inline-flex items-center rounded-full bg-indigo-50 border border-indigo-200 px-2 py-0.5 text-[10px] font-semibold uppercase text-indigo-700">
                  {status.plan_type}
                </span>
              )}
            </div>
            <p className="mt-1 text-xs text-[#5F6368] leading-relaxed">
              {meta.description}
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={() => void loadStatus(false)}
          disabled={loading || busyAction !== null}
          aria-label="Refresh ChatGPT connection status"
          title="Check status"
          className="inline-flex h-8 w-8 items-center justify-center rounded-full text-[#5F6368] hover:bg-black/5 transition-colors disabled:opacity-50"
        >
          <RefreshCw className={cn('h-3.5 w-3.5', loading && 'animate-spin')} />
        </button>
      </div>

      {/* Connected Account Details */}
      {effectiveState === 'connected' && (
        <div className="mt-3 grid grid-cols-1 sm:grid-cols-3 gap-2 rounded-xl bg-white/80 border border-emerald-100 p-3 text-xs">
          <div>
            <p className="text-[10px] uppercase tracking-wide text-[#5F6368]">Account</p>
            <p className="mt-0.5 font-medium text-[#1F1F1F] truncate">
              {status?.account_email || 'Authenticated ChatGPT user'}
            </p>
          </div>
          <div>
            <p className="text-[10px] uppercase tracking-wide text-[#5F6368]">Plan Usage Scope</p>
            <p
              className={cn(
                'mt-0.5 font-medium flex items-center gap-1',
                status?.has_plan_usage_scope ? 'text-emerald-700' : 'text-amber-700'
              )}
            >
              {status?.has_plan_usage_scope ? (
                <>
                  <ShieldCheck className="h-3.5 w-3.5" /> Granted
                </>
              ) : (
                <>
                  <AlertTriangle className="h-3.5 w-3.5" /> Missing
                </>
              )}
            </p>
          </div>
          <div>
            <p className="text-[10px] uppercase tracking-wide text-[#5F6368]">Session Expires</p>
            <p className="mt-0.5 font-medium text-[#1F1F1F]">
              {formatDateTime(status?.expires_at) || 'Auto-managed'}
            </p>
          </div>
        </div>
      )}

      {/* Partial Consent Warning */}
      {showPartialScopeWarning && (
        <div
          role="alert"
          className="mt-3 flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
          <div>
            <p className="font-semibold">Plan usage permission not granted</p>
            <p className="mt-0.5 leading-relaxed">
              Your sign-in succeeded, but the <code className="font-mono text-[11px]">chatgpt.tokens.use.direct</code>{' '}
              scope was not granted. Reconnect and approve plan usage to send messages in ZCAE.
            </p>
          </div>
        </div>
      )}

      {/* Authorization URL step */}
      {effectiveState === 'authorization_required' && (
        <div className="mt-3 rounded-xl border border-amber-200 bg-white/90 p-3 text-xs text-[#1F1F1F] space-y-2">
          <p className="text-[#5F6368]">
            {status?.callback_url
              ? 'Sign in on OpenAI’s official page. After consenting, OpenAI redirects to your local callback:'
              : 'Complete sign-in in Chrome Custom Tabs, then return to ZCAE. If you closed the tab, tap Restart Sign-In below.'}
          </p>
          {status?.callback_url && (
            <code className="block rounded-lg bg-slate-50 border border-slate-200 px-2.5 py-1.5 font-mono text-[11px] text-slate-700 break-all">
              {status.callback_url}
            </code>
          )}
          <div className="flex flex-wrap items-center gap-2 pt-1">
            {authUrl && (
              <button
                type="button"
                onClick={() => void openExternalUrl(authUrl)}
                className="inline-flex items-center gap-1.5 rounded-full bg-gblue px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-accent-hover transition-colors"
              >
                <ExternalLink className="h-3.5 w-3.5" />
                Open OpenAI Authorization
              </button>
            )}
            <button
              type="button"
              onClick={() => void loadStatus(false)}
              className="inline-flex items-center gap-1.5 rounded-full border border-[#E0E2EC] bg-white px-3.5 py-1.5 text-xs font-medium text-[#1F1F1F] hover:bg-surface-tonal transition-colors"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              I’ve Signed In — Check Status
            </button>
            <button
              type="button"
              disabled={busyAction !== null}
              onClick={() => {
                if (nativeSiwc) {
                  void nativeChatGptCancelAuth().then(() => void handleConnect());
                } else {
                  void handleConnect();
                }
              }}
              className="inline-flex items-center gap-1.5 rounded-full border border-amber-300 bg-amber-50 px-3.5 py-1.5 text-xs font-semibold text-amber-900 hover:bg-amber-100 transition-colors disabled:opacity-50"
            >
              <Link2 className="h-3.5 w-3.5" />
              Restart Sign-In
            </button>
          </div>
        </div>
      )}

      {/* Error Detail */}
      {effectiveState === 'connection_failed' && status?.last_error && (
        <div
          role="alert"
          className="mt-3 flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800"
        >
          <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
          <span className="break-words">{status.last_error}</span>
        </div>
      )}

      {/* Standalone Mode B — clean, honest, step-by-step login guide */}
      {isStandalone && (
        <div className="mt-3 rounded-xl border border-indigo-200/80 bg-gradient-to-br from-indigo-50/80 via-white to-sky-50/80 p-3.5 text-xs text-slate-700 leading-relaxed space-y-2.5">
          <p className="font-semibold text-slate-900">
            How to log in &amp; use ChatGPT in ZCAE:
          </p>
          <ol className="list-decimal pl-4 space-y-1 text-[11.5px] text-slate-700">
            <li>
              <strong>With your ChatGPT account (no API key):</strong> Run <code className="font-mono bg-white/80 px-1 rounded">./start.sh</code> on your PC/laptop (starts <code className="font-mono bg-white/80 px-1 rounded">http://127.0.0.1:8000/auth/callback</code> required by OpenAI OAuth). Open <code className="font-mono bg-white/80 px-1 rounded">http://127.0.0.1:5173</code> → tap <strong>Connect ChatGPT</strong> → sign in with an eligible <strong>Go / Plus / Pro / Business</strong> account.
            </li>
            <li>
              <strong>On this phone without a PC:</strong> OpenAI does not allow standalone APK cookie/WebView logins. Use a free <strong>Gemini / Groq / OpenRouter</strong> key in <strong>Settings</strong> for Auto AI, or flip <strong>Manual AI</strong> on Home to use ChatGPT in 1 tap.
            </li>
          </ol>
          <div className="flex flex-wrap items-center gap-2 pt-0.5">
            {onGoToSettings && (
              <button
                type="button"
                onClick={onGoToSettings}
                className="inline-flex items-center justify-center gap-1.5 rounded-full bg-gradient-to-r from-[#2563EB] to-[#4F46E5] px-4 py-2 text-xs font-semibold text-white shadow-sm hover:opacity-95 transition-opacity"
              >
                <Link2 className="h-3.5 w-3.5" />
                <span>Open Settings (Mode A / Key)</span>
              </button>
            )}
            <button
              type="button"
              onClick={() => void openExternalUrl('https://chatgpt.com/')}
              className="inline-flex items-center justify-center gap-1.5 rounded-full border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 transition-colors"
            >
              <ExternalLink className="h-3.5 w-3.5 text-[#4F46E5]" />
              <span>Open ChatGPT Web</span>
            </button>
          </div>
        </div>
      )}

      {/* Eligibility & Approval Info (Mode A only) */}
      {!compact && status?.eligibility_note && !isStandalone && (
        <div className="mt-3 rounded-xl bg-surface-tonal/70 border border-[#E8EAED] p-3 text-[11px] text-[#5F6368] leading-relaxed">
          <p>{status.eligibility_note}</p>
          {status.approval_url && (
            <button
              type="button"
              onClick={() => void openExternalUrl(status.approval_url!)}
              className="mt-1.5 inline-flex items-center gap-1 font-medium text-gblue hover:underline"
            >
              Multi-tenant SaaS? OpenAI partner approval form
              <ExternalLink className="h-3 w-3" />
            </button>
          )}
        </div>
      )}

      {/* Action Buttons (Mode A only — zero dead buttons in Mode B) */}
      {!isStandalone && (
        <div className="mt-3.5 flex flex-wrap items-center gap-2">
          {(effectiveState === 'not_connected' ||
            effectiveState === 'disconnected' ||
            effectiveState === 'connection_failed' ||
            effectiveState === 'expired') && (
            <button
              type="button"
              disabled={busyAction !== null}
              onClick={() => void handleConnect()}
              className="inline-flex items-center justify-center gap-1.5 rounded-full bg-gradient-to-r from-[#2563EB] to-[#4F46E5] px-4 py-2 text-xs font-semibold text-white shadow-sm hover:opacity-95 transition-opacity disabled:opacity-50"
            >
              {busyAction === 'connect' ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Link2 className="h-3.5 w-3.5" />
              )}
              <span>
                {effectiveState === 'connection_failed'
                  ? 'Retry Connect ChatGPT'
                  : effectiveState === 'expired' || effectiveState === 'disconnected'
                    ? 'Reconnect ChatGPT'
                    : 'Connect ChatGPT'}
              </span>
            </button>
          )}

          {(effectiveState === 'connected' || effectiveState === 'expired') && (
            <button
              type="button"
              disabled={busyAction !== null}
              onClick={() => void handleRefresh()}
              className="inline-flex items-center justify-center gap-1.5 rounded-full border border-[#E0E2EC] bg-white px-3.5 py-2 text-xs font-medium text-[#1F1F1F] hover:bg-surface-tonal transition-colors disabled:opacity-50"
            >
              {busyAction === 'refresh' ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <RefreshCw className="h-3.5 w-3.5" />
              )}
              <span>Refresh</span>
            </button>
          )}

          {effectiveState === 'connected' && (
            <>
              <button
                type="button"
                disabled={busyAction !== null}
                onClick={() => void handleVerify()}
                className="inline-flex items-center justify-center gap-1.5 rounded-full border border-[#E0E2EC] bg-white px-3.5 py-2 text-xs font-medium text-[#1F1F1F] hover:bg-surface-tonal transition-colors disabled:opacity-50"
              >
                {busyAction === 'verify' ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                )}
                <span>Verify</span>
              </button>

              {onOpenChat && status?.has_plan_usage_scope && (
                <button
                  type="button"
                  onClick={onOpenChat}
                  className="inline-flex items-center justify-center gap-1.5 rounded-full bg-gradient-to-r from-emerald-600 to-teal-600 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:opacity-95 transition-opacity"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  <span>Open Chat</span>
                </button>
              )}

              {!confirmDisconnect ? (
                <button
                  type="button"
                  disabled={busyAction !== null}
                  onClick={() => setConfirmDisconnect(true)}
                  className="inline-flex items-center justify-center gap-1.5 rounded-full border border-rose-200 bg-white px-3.5 py-2 text-xs font-medium text-rose-700 hover:bg-rose-50 transition-colors disabled:opacity-50"
                >
                  <Unlink className="h-3.5 w-3.5" />
                  <span>Disconnect</span>
                </button>
              ) : (
                <div className="inline-flex items-center gap-1.5">
                  <button
                    type="button"
                    disabled={busyAction !== null}
                    onClick={() => void handleDisconnect()}
                    className="inline-flex items-center gap-1 rounded-full bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-700"
                  >
                    {busyAction === 'disconnect' ? (
                      <Loader2 className="h-3 w-3 animate-spin" />
                    ) : null}
                    Confirm Disconnect
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirmDisconnect(false)}
                    className="rounded-full px-2.5 py-1.5 text-xs font-medium text-[#5F6368] hover:bg-black/5"
                  >
                    Cancel
                  </button>
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}
