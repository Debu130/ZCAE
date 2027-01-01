import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  CheckCircle2,
  Cpu,
  ExternalLink,
  KeyRound,
  Link2,
  MessageSquarePlus,
  Search,
  Sparkles,
  X,
} from 'lucide-react';
import { getAiProviders, setPreferredAiProvider } from '../../api/client';
import { ChatGptConnectCard } from '../ai/ChatGptConnectCard';
import { useAppConfig } from '../../hooks/useAppConfig';
import { useToast } from '../../hooks/useToast';
import { cn } from '../../lib/cn';
import type { AiProviderConfig, ChatGptOAuthStatus } from '../../types/api';

function getProviderBadge(p: AiProviderConfig, apiOffline?: boolean): {
  label: string;
  className: string;
  keywords: string;
} {
  if (apiOffline) {
    return {
      label: 'Offline',
      className: 'bg-rose-50 text-rose-700 border-rose-200',
      keywords: 'offline unreachable',
    };
  }
  if (p.name === 'chatgpt_oauth') {
    const state = p.connection_state || 'not_connected';
    if (state === 'connected' && p.has_plan_usage_scope !== false) {
      return {
        label: 'Connected',
        className: 'bg-emerald-50 text-emerald-700 border-emerald-200',
        keywords: 'connected ready oauth chatgpt',
      };
    }
    if (state === 'connected' && p.has_plan_usage_scope === false) {
      return {
        label: 'Scope needed',
        className: 'bg-amber-50 text-amber-800 border-amber-200',
        keywords: 'scope warning partial consent',
      };
    }
    if (state === 'expired') {
      return {
        label: 'Expired',
        className: 'bg-orange-50 text-orange-800 border-orange-200',
        keywords: 'expired reconnect',
      };
    }
    if (state === 'authorization_required') {
      return {
        label: 'Auth required',
        className: 'bg-amber-50 text-amber-800 border-amber-200',
        keywords: 'authorization required connecting',
      };
    }
    if (state === 'connection_failed') {
      return {
        label: 'Failed',
        className: 'bg-rose-50 text-rose-700 border-rose-200',
        keywords: 'failed error',
      };
    }
    if (state === 'connecting') {
      return {
        label: 'Connecting…',
        className: 'bg-sky-50 text-sky-700 border-sky-200',
        keywords: 'connecting authorizing oauth',
      };
    }
    if (state === 'disconnected') {
      return {
        label: 'Disconnected',
        className: 'bg-slate-100 text-slate-600 border-slate-200',
        keywords: 'disconnected oauth reconnect',
      };
    }
    return {
      label: 'Not connected',
      className: 'bg-slate-100 text-slate-700 border-slate-200',
      keywords: 'not connected oauth no key',
    };
  }
  if (p.name === 'ollama') {
    return {
      label: p.last_test_ok ? 'Local · Ready' : 'Local',
      className: p.last_test_ok
        ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
        : 'bg-sky-50 text-sky-700 border-sky-200',
      keywords: 'local offline free private no key',
    };
  }
  if (p.name === 'manual_handoff') {
    return {
      label: 'Free · Browser',
      className: 'bg-sky-50 text-sky-700 border-sky-200',
      keywords: 'free manual handoff browser no key',
    };
  }
  if (p.has_api_key || p.configured) {
    return {
      label: 'Key saved',
      className: 'bg-emerald-50 text-emerald-700 border-emerald-200',
      keywords: 'configured ready api key free',
    };
  }
  return {
    label: 'Key needed',
    className: 'bg-amber-50 text-amber-800 border-amber-200',
    keywords: 'key needed unconfigured free',
  };
}

interface AiProviderSearchProps {
  apiOffline?: boolean;
}

export function AiProviderSearch({ apiOffline = false }: AiProviderSearchProps) {
  const { config } = useAppConfig();
  const { toast } = useToast();
  const navigate = useNavigate();

  const [providers, setProviders] = useState<AiProviderConfig[]>([]);
  const [preferred, setPreferred] = useState<string | null>(null);
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [selecting, setSelecting] = useState<string | null>(null);
  const [showChatGptCard, setShowChatGptCard] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const data = await getAiProviders();
      setProviders(data.providers);
      setPreferred(data.preferred_provider);
    } catch {
      setProviders([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load, config.operatingMode]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return providers;
    return providers.filter((p) => {
      const badge = getProviderBadge(p, apiOffline);
      const haystack = [
        p.name,
        p.label,
        p.model,
        ...(p.capabilities || []),
        badge.label,
        badge.keywords,
      ]
        .join(' ')
        .toLowerCase();
      return haystack.includes(q);
    });
  }, [providers, query, apiOffline]);

  const handleSelect = async (providerName: string, label: string) => {
    setSelecting(providerName);
    try {
      const res = await setPreferredAiProvider(providerName);
      setProviders(res.providers);
      setPreferred(res.preferred_provider);
      toast(`${label} set as active AI brain`, { variant: 'success' });
      if (providerName === 'chatgpt_oauth') {
        setShowChatGptCard(true);
      }
    } catch (err) {
      toast('Failed to update active AI brain', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setSelecting(null);
    }
  };

  const handleChatGptStatusUpdate = useCallback((st: ChatGptOAuthStatus) => {
    setProviders((prev) =>
      prev.map((p) =>
        p.name === 'chatgpt_oauth'
          ? {
              ...p,
              connection_state: st.state,
              has_plan_usage_scope: st.has_plan_usage_scope,
              plan_type: st.plan_type,
              account_email: st.account_email,
              configured: st.state === 'connected',
            }
          : p
      )
    );
  }, []);

  const chatGptProvider = providers.find((p) => p.name === 'chatgpt_oauth');
  const chatGptConnected =
    chatGptProvider?.connection_state === 'connected' &&
    chatGptProvider?.has_plan_usage_scope !== false;

  return (
    <div className="m3-surface p-4 sm:p-5 space-y-3.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold text-[#1F1F1F]">AI Brain &amp; Provider Search</h2>
          <p className="text-[11px] text-[#5F6368]">
            Search providers, choose your active AI brain, or connect ChatGPT without an API key.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setShowChatGptCard((v) => !v)}
            className={cn(
              'inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-semibold transition-colors',
              chatGptConnected
                ? 'border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-100'
                : 'border-[#E0E2EC] bg-surface-tonal text-[#1F1F1F] hover:bg-surface-high'
            )}
          >
            {chatGptConnected ? (
              <CheckCircle2 className="h-3.5 w-3.5" />
            ) : (
              <Link2 className="h-3.5 w-3.5 text-gblue" />
            )}
            <span>{chatGptConnected ? 'ChatGPT Connected' : 'Connect ChatGPT'}</span>
          </button>
          <button
            type="button"
            onClick={() => navigate('/chat')}
            className="inline-flex items-center gap-1.5 rounded-full bg-gblue px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-accent-hover transition-colors"
          >
            <MessageSquarePlus className="h-3.5 w-3.5" />
            <span>Open Chat</span>
          </button>
        </div>
      </div>

      {/* Instant Search Bar */}
      <div className="relative">
        <Search
          className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#5F6368]"
          aria-hidden="true"
        />
        <input
          type="search"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search AI providers (ChatGPT, Ollama, Gemini, Groq, OpenRouter, local, free)..."
          aria-label="Search AI providers"
          className="h-10 w-full rounded-full border border-[#E0E2EC] bg-surface-tonal pl-10 pr-9 text-xs sm:text-sm text-[#1F1F1F] placeholder:text-[#5F6368] focus:border-gblue focus:bg-white focus:outline-none focus:ring-2 focus:ring-gblue/20 transition-all"
        />
        {query && (
          <button
            type="button"
            onClick={() => setQuery('')}
            aria-label="Clear provider search"
            className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded-full p-1 text-[#5F6368] hover:bg-black/5"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        )}
      </div>

      {/* Expandable ChatGPT Connect Card */}
      {showChatGptCard && (
        <ChatGptConnectCard
          compact
          onStatusChange={handleChatGptStatusUpdate}
          onOpenChat={() => navigate('/chat')}
          onGoToSettings={() => navigate('/settings')}
        />
      )}

      {/* Provider Grid */}
      {loading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-20 animate-pulse rounded-2xl bg-surface-tonal" />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-[#E0E2EC] p-5 text-center text-xs text-[#5F6368] space-y-2">
          {query.trim() ? (
            <>
              <p>
                No providers match “<strong>{query}</strong>”.{' '}
                <button
                  type="button"
                  onClick={() => setQuery('')}
                  className="font-semibold text-gblue hover:underline"
                >
                  Clear filter
                </button>
              </p>
            </>
          ) : (
            <>
              <p>No AI providers loaded. Check your connection mode or tap Retry.</p>
              <div className="flex items-center justify-center gap-3">
                <button
                  type="button"
                  onClick={() => void load()}
                  className="font-semibold text-gblue hover:underline"
                >
                  Retry
                </button>
                <button
                  type="button"
                  onClick={() => navigate('/settings')}
                  className="font-semibold text-[#5F6368] hover:text-[#1F1F1F]"
                >
                  Open Settings
                </button>
              </div>
            </>
          )}
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
          {filtered.map((p) => {
            const badge = getProviderBadge(p, apiOffline);
            const isActive = preferred === p.name;
            const isChatGpt = p.name === 'chatgpt_oauth';
            const isLocal = p.name === 'ollama';
            const isManual = p.name === 'manual_handoff';
            const ProviderIcon = isChatGpt
              ? Sparkles
              : isLocal
                ? Cpu
                : isManual
                  ? ExternalLink
                  : KeyRound;

            return (
              <div
                key={p.name}
                className={cn(
                  'group flex flex-col justify-between gap-2.5 rounded-2xl border p-3.5 transition-all',
                  isActive
                    ? 'border-gblue bg-accent-subtle/40 ring-1 ring-gblue/20'
                    : 'border-[#E0E2EC] bg-white hover:border-[#C4C7D0] hover:shadow-sm'
                )}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-start gap-2.5 min-w-0">
                    <div
                      className={cn(
                        'flex h-8 w-8 shrink-0 items-center justify-center rounded-xl',
                        isActive ? 'bg-gblue text-white' : 'bg-surface-tonal text-[#444746]'
                      )}
                    >
                      <ProviderIcon className="h-4 w-4" />
                    </div>
                    <div className="min-w-0">
                      <p className="truncate text-xs font-semibold text-[#1F1F1F]">{p.label}</p>
                      <p className="truncate text-[11px] text-[#5F6368] font-mono">
                        {p.model || p.name}
                      </p>
                    </div>
                  </div>
                  <span
                    className={cn(
                      'shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-medium',
                      badge.className
                    )}
                  >
                    {badge.label}
                  </span>
                </div>

                <div className="flex items-center justify-between gap-2 pt-0.5">
                  <button
                    type="button"
                    disabled={selecting === p.name}
                    onClick={() => void handleSelect(p.name, p.label)}
                    className={cn(
                      'inline-flex items-center gap-1 rounded-full px-3 py-1 text-[11px] font-semibold transition-colors',
                      isActive
                        ? 'bg-gblue text-white'
                        : 'bg-surface-tonal text-[#1F1F1F] hover:bg-accent-light hover:text-accent-ink'
                    )}
                  >
                    {isActive ? 'Active Brain' : 'Select Brain'}
                  </button>

                  {isChatGpt ? (
                    <button
                      type="button"
                      onClick={() => setShowChatGptCard(true)}
                      className="text-[11px] font-medium text-gblue hover:underline"
                    >
                      {chatGptConnected ? 'Manage' : 'Connect'}
                    </button>
                  ) : !isManual ? (
                    <button
                      type="button"
                      onClick={() => navigate('/settings')}
                      className="text-[11px] font-medium text-[#5F6368] hover:text-[#1F1F1F]"
                    >
                      Configure
                    </button>
                  ) : (
                    <button
                      type="button"
                      onClick={() => navigate('/chat')}
                      className="text-[11px] font-medium text-gblue hover:underline"
                    >
                      Use in Chat
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
