import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  Check,
  Copy,
  Loader2,
  Menu,
  MessageSquare,
  Plus,
  RotateCcw,
  Send,
  Sparkles,
  Square,
  Trash2,
  User,
  X,
} from 'lucide-react';
import {
  deleteConversation,
  getAiProviders,
  getChatGptOAuthStatus,
  getConversation,
  listConversations,
  setPreferredAiProvider,
  streamChatMessage,
} from '../api/client';
import { ChatGptConnectCard } from '../components/ai/ChatGptConnectCard';
import { ZcaeLogo } from '../components/ui/ZcaeLogo';
import { useAppConfig } from '../hooks/useAppConfig';
import { useToast } from '../hooks/useToast';
import { copyToClipboardNative } from '../lib/native';
import { cn } from '../lib/cn';
import type {
  AiProviderConfig,
  ChatConversation,
  ChatGptOAuthStatus,
  ChatMessage,
} from '../types/api';

const STARTER_PROMPTS = [
  'Draft a sharp, friendly WhatsApp intro for a local dental clinic offering SEO.',
  'Summarize 3 high-converting follow-up angles when a prospect says "send details".',
  'Help me write a concise objection response for "your pricing is higher than competitors".',
  'Outline a 5-day outreach cadence combining email and WhatsApp without sounding spammy.',
];

function formatTime(iso?: string | null): string {
  if (!iso) return '';
  try {
    return new Date(iso).toLocaleTimeString(undefined, {
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return '';
  }
}

function CodeBlock({ code, lang }: { code: string; lang: string }) {
  const [copied, setCopied] = useState(false);
  const handleCopy = async () => {
    const ok = await copyToClipboardNative(code);
    if (ok) {
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    }
  };
  return (
    <div className="my-2 overflow-hidden rounded-xl border border-slate-700/60 bg-slate-900 text-slate-100">
      <div className="flex items-center justify-between border-b border-slate-700/60 bg-slate-800/80 px-3 py-1.5 text-[11px] text-slate-300">
        <span className="font-mono">{lang || 'code'}</span>
        <button
          type="button"
          onClick={() => void handleCopy()}
          aria-label="Copy code block"
          className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 hover:bg-white/10 transition-colors"
        >
          {copied ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
          <span>{copied ? 'Copied' : 'Copy'}</span>
        </button>
      </div>
      <pre className="overflow-x-auto p-3 text-xs leading-relaxed font-mono">
        <code>{code}</code>
      </pre>
    </div>
  );
}

/** Safe, dependency-free formatter for inline code, bold, paragraphs, lists, and fenced code blocks. */
function MessageContent({ content }: { content: string }) {
  const segments = useMemo(() => {
    const out: Array<{ type: 'text' | 'code'; lang?: string; value: string }> = [];
    const fenceRegex = /```([\w+-]*)\n?([\s\S]*?)```/g;
    let lastIdx = 0;
    let match: RegExpExecArray | null;
    while ((match = fenceRegex.exec(content)) !== null) {
      if (match.index > lastIdx) {
        out.push({ type: 'text', value: content.slice(lastIdx, match.index) });
      }
      out.push({ type: 'code', lang: match[1] || '', value: match[2].replace(/\n$/, '') });
      lastIdx = fenceRegex.lastIndex;
    }
    if (lastIdx < content.length) {
      out.push({ type: 'text', value: content.slice(lastIdx) });
    }
    return out;
  }, [content]);

  const renderInline = (text: string) => {
    const parts = text.split(/(`[^`]+`)/g);
    return parts.map((part, i) => {
      if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
        return (
          <code
            key={i}
            className="rounded bg-black/[0.06] px-1 py-0.5 font-mono text-[0.9em]"
          >
            {part.slice(1, -1)}
          </code>
        );
      }
      return <span key={i}>{part}</span>;
    });
  };

  return (
    <div className="space-y-2 text-[13.5px] leading-relaxed break-words">
      {segments.map((seg, idx) => {
        if (seg.type === 'code') {
          return <CodeBlock key={idx} code={seg.value} lang={seg.lang || ''} />;
        }
        const blocks = seg.value.split(/\n{2,}/).filter((b) => b.trim().length > 0);
        return blocks.map((block, bIdx) => {
          const lines = block.split('\n');
          const isBullet = lines.every((l) => /^\s*[-*•]\s+/.test(l));
          if (isBullet) {
            return (
              <ul key={`${idx}-${bIdx}`} className="list-disc pl-5 space-y-1">
                {lines.map((l, lIdx) => (
                  <li key={lIdx}>{renderInline(l.replace(/^\s*[-*•]\s+/, ''))}</li>
                ))}
              </ul>
            );
          }
          const isOrdered = lines.every((l) => /^\s*\d+[.)]\s+/.test(l));
          if (isOrdered) {
            return (
              <ol key={`${idx}-${bIdx}`} className="list-decimal pl-5 space-y-1">
                {lines.map((l, lIdx) => (
                  <li key={lIdx}>{renderInline(l.replace(/^\s*\d+[.)]\s+/, ''))}</li>
                ))}
              </ol>
            );
          }
          return (
            <p key={`${idx}-${bIdx}`} className="whitespace-pre-wrap">
              {renderInline(block)}
            </p>
          );
        });
      })}
    </div>
  );
}

export function ChatPage() {
  const { config } = useAppConfig();
  const { toast } = useToast();
  const navigate = useNavigate();

  const [conversations, setConversations] = useState<ChatConversation[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [providers, setProviders] = useState<AiProviderConfig[]>([]);
  const [selectedProvider, setSelectedProvider] = useState<string>('ollama');
  const [selectedModel, setSelectedModel] = useState<string>('');
  const [chatGptStatus, setChatGptStatus] = useState<ChatGptOAuthStatus | null>(null);

  const [loadingList, setLoadingList] = useState(true);
  const [loadingThread, setLoadingThread] = useState(false);
  const [sending, setSending] = useState(false);
  const [input, setInput] = useState('');
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  const scrollToBottom = useCallback((instant = false) => {
    messagesEndRef.current?.scrollIntoView({ behavior: instant ? 'auto' : 'smooth' });
  }, []);

  const loadBootstrap = useCallback(async () => {
    setLoadingList(true);
    try {
      const [provRes, convRes, oauthRes] = await Promise.allSettled([
        getAiProviders(),
        listConversations(50, 0),
        getChatGptOAuthStatus(),
      ]);

      if (provRes.status === 'fulfilled') {
        const list = provRes.value.providers;
        setProviders(list);
        const preferred =
          provRes.value.preferred_provider ||
          list.find((p) => p.enabled)?.name ||
          list[0]?.name ||
          'manual_handoff';
        setSelectedProvider(preferred);
        const found = list.find((p) => p.name === preferred);
        setSelectedModel(found?.model || '');
      }
      if (convRes.status === 'fulfilled') {
        setConversations(convRes.value.items);
      }
      if (oauthRes.status === 'fulfilled') {
        setChatGptStatus(oauthRes.value);
      }
    } finally {
      setLoadingList(false);
    }
  }, []);

  useEffect(() => {
    void loadBootstrap();
    return () => abortRef.current?.abort();
  }, [loadBootstrap, config.operatingMode]);

  useEffect(() => {
    if (!mobileDrawerOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMobileDrawerOpen(false);
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [mobileDrawerOpen]);

  useEffect(() => {
    scrollToBottom(false);
  }, [messages.length, sending, scrollToBottom]);

  // Auto-resize composer textarea
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 168)}px`;
  }, [input]);

  const openConversation = async (convId: string) => {
    abortRef.current?.abort();
    setSending(false);
    setActiveId(convId);
    setMobileDrawerOpen(false);
    setLoadingThread(true);
    try {
      const detail = await getConversation(convId);
      setMessages(detail.messages || []);
      if (detail.provider) setSelectedProvider(detail.provider);
      if (detail.model) setSelectedModel(detail.model);
    } catch (err) {
      toast('Failed to load conversation', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setLoadingThread(false);
    }
  };

  const handleNewChat = () => {
    abortRef.current?.abort();
    setSending(false);
    setActiveId(null);
    setMessages([]);
    setMobileDrawerOpen(false);
    textareaRef.current?.focus();
  };

  const handleDelete = async (convId: string) => {
    try {
      await deleteConversation(convId);
      setConversations((prev) => prev.filter((c) => c.id !== convId));
      if (activeId === convId) {
        setActiveId(null);
        setMessages([]);
      }
      setConfirmDeleteId(null);
      toast('Conversation deleted', { variant: 'info' });
    } catch (err) {
      toast('Delete failed', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    }
  };

  const handleProviderChange = async (providerName: string) => {
    setSelectedProvider(providerName);
    const meta = providers.find((p) => p.name === providerName);
    setSelectedModel(meta?.model || '');
    try {
      await setPreferredAiProvider(providerName);
    } catch {
      // keep local selection for this turn
    }
  };

  const chatGptBlocked =
    selectedProvider === 'chatgpt_oauth' &&
    (!chatGptStatus ||
      chatGptStatus.state !== 'connected' ||
      !chatGptStatus.has_plan_usage_scope);

  const sendMessage = async (textOverride?: string, retryAssistantId?: string) => {
    const text = (textOverride ?? input).trim();
    if (!text || sending) return;

    if (chatGptBlocked) {
      toast('Connect ChatGPT first to chat using your account', { variant: 'warning' });
      return;
    }

    if (!retryAssistantId) {
      setInput('');
    }
    setSending(true);

    const tempUserId = `temp_u_${Date.now()}`;
    const tempAssistantId = retryAssistantId || `temp_a_${Date.now()}`;
    const now = new Date().toISOString();

    if (!retryAssistantId) {
      setMessages((prev) => [
        ...prev,
        {
          id: tempUserId,
          conversation_id: activeId || 'pending',
          user_id: 'me',
          role: 'user',
          content: text,
          provider: selectedProvider,
          model: selectedModel || null,
          status: 'completed',
          created_at: now,
        },
        {
          id: tempAssistantId,
          conversation_id: activeId || 'pending',
          user_id: 'me',
          role: 'assistant',
          content: '',
          provider: selectedProvider,
          model: selectedModel || null,
          status: 'streaming',
          created_at: now,
        },
      ]);
    } else {
      setMessages((prev) =>
        prev.map((m) =>
          m.id === retryAssistantId
            ? { ...m, content: '', status: 'streaming', error_message: null }
            : m
        )
      );
    }

    const controller = new AbortController();
    abortRef.current = controller;
    let activeAssistantId = tempAssistantId;
    let resolvedConvId = activeId;

    try {
      await streamChatMessage(
        {
          conversation_id: activeId,
          provider: selectedProvider,
          model: selectedModel.trim() || null,
          message: text,
          retry_message_id: retryAssistantId || null,
        },
        (evt) => {
          if (evt.type === 'meta') {
            resolvedConvId = evt.data.conversation_id;
            if (!activeId) setActiveId(evt.data.conversation_id);
            const serverAssistantId = evt.data.assistant_message_id;
            const serverUserId = evt.data.user_message_id;
            setMessages((prev) =>
              prev.map((m) => {
                if (m.id === tempUserId) {
                  return { ...m, id: serverUserId, conversation_id: evt.data.conversation_id };
                }
                if (m.id === activeAssistantId) {
                  return { ...m, id: serverAssistantId, conversation_id: evt.data.conversation_id };
                }
                return m;
              })
            );
            activeAssistantId = serverAssistantId;
          } else if (evt.type === 'delta') {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === activeAssistantId
                  ? { ...m, content: m.content + evt.data.text, status: 'streaming' }
                  : m
              )
            );
          } else if (evt.type === 'done') {
            const finalMsg = evt.data.assistant_message;
            setMessages((prev) =>
              prev.map((m) => (m.id === activeAssistantId ? finalMsg : m))
            );
          } else if (evt.type === 'error') {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === activeAssistantId
                  ? { ...m, status: 'failed', error_message: evt.data.message }
                  : m
              )
            );
          }
        },
        controller.signal
      );

      // Refresh sidebar conversation list so new titles / timestamps appear
      const refreshed = await listConversations(50, 0).catch(() => null);
      if (refreshed) {
        setConversations(refreshed.items);
      } else if (resolvedConvId) {
        void loadBootstrap();
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Failed to send message';
      setMessages((prev) =>
        prev.map((m) =>
          m.id === activeAssistantId ? { ...m, status: 'failed', error_message: msg } : m
        )
      );
      toast('Chat error', { description: msg, variant: 'error' });
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
        setSending(false);
      }
    }
  };

  const handleStop = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setSending(false);
    setMessages((prev) =>
      prev.map((m) => (m.status === 'streaming' ? { ...m, status: 'completed' } : m))
    );
  };

  const handleRetry = (failedAssistantMsg: ChatMessage) => {
    const idx = messages.findIndex((m) => m.id === failedAssistantMsg.id);
    const prevUserMsg = [...messages.slice(0, idx)].reverse().find((m) => m.role === 'user');
    if (!prevUserMsg) return;
    void sendMessage(prevUserMsg.content, failedAssistantMsg.id);
  };

  const handleComposerKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      void sendMessage();
    }
  };

  const activeProviderMeta = providers.find((p) => p.name === selectedProvider);

  const sidebarContent = (
    <div className="flex h-full flex-col bg-white border-r border-[#E8EAED]">
      <div className="flex items-center justify-between gap-2 border-b border-[#E8EAED] p-3">
        <button
          type="button"
          onClick={handleNewChat}
          className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-full bg-gblue px-3.5 py-2 text-xs font-semibold text-white hover:bg-accent-hover transition-colors"
        >
          <Plus className="h-3.5 w-3.5" />
          <span>New Chat</span>
        </button>
        <button
          type="button"
          onClick={() => setMobileDrawerOpen(false)}
          aria-label="Close conversation list"
          className="rounded-lg p-1.5 text-[#5F6368] hover:bg-surface-tonal lg:hidden"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto p-2 space-y-1">
        {loadingList ? (
          <div className="p-4 text-center text-xs text-[#5F6368]">
            <Loader2 className="mx-auto mb-1.5 h-4 w-4 animate-spin text-gblue" />
            Loading chats…
          </div>
        ) : conversations.length === 0 ? (
          <div className="p-4 text-center text-xs text-[#5F6368]">
            No conversations yet. Start a new chat to talk directly with your AI brain.
          </div>
        ) : (
          conversations.map((conv) => {
            const isActive = conv.id === activeId;
            return (
              <div
                key={conv.id}
                className={cn(
                  'group flex items-center gap-1 rounded-xl px-2.5 py-2 transition-colors',
                  isActive
                    ? 'bg-accent-light text-accent-ink'
                    : 'text-[#1F1F1F] hover:bg-surface-tonal'
                )}
              >
                <button
                  type="button"
                  onClick={() => void openConversation(conv.id)}
                  className="flex min-w-0 flex-1 items-center gap-2 text-left"
                >
                  <MessageSquare className="h-3.5 w-3.5 shrink-0 opacity-70" />
                  <span className="truncate text-xs font-medium">{conv.title || 'New chat'}</span>
                </button>
                {confirmDeleteId === conv.id ? (
                  <div className="flex items-center gap-1 shrink-0">
                    <button
                      type="button"
                      onClick={() => void handleDelete(conv.id)}
                      className="rounded bg-rose-600 px-1.5 py-0.5 text-[10px] font-semibold text-white"
                    >
                      Del
                    </button>
                    <button
                      type="button"
                      onClick={() => setConfirmDeleteId(null)}
                      aria-label="Cancel delete"
                      className="rounded p-0.5 text-[#5F6368] hover:bg-black/10"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={() => setConfirmDeleteId(conv.id)}
                    aria-label={`Delete conversation ${conv.title}`}
                    className="rounded p-1 text-[#5F6368] opacity-60 hover:opacity-100 hover:bg-black/5 hover:text-rose-600 lg:opacity-0 lg:group-hover:opacity-100 transition-opacity"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
            );
          })
        )}
      </div>
    </div>
  );

  return (
    <div className="flex h-[calc(100vh-8.75rem)] lg:h-[calc(100vh-6.25rem)] min-h-[480px] overflow-hidden rounded-3xl border border-[#E0E2EC] bg-white shadow-sm">
      {/* Desktop collapsible sidebar */}
      {sidebarOpen && <aside className="hidden w-64 shrink-0 lg:block">{sidebarContent}</aside>}

      {/* Mobile slide-over drawer */}
      {mobileDrawerOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden" role="dialog" aria-modal="true" aria-label="Conversations">
          <div
            className="fixed inset-0 bg-slate-900/40 backdrop-blur-[1px]"
            onClick={() => setMobileDrawerOpen(false)}
          />
          <div className="relative z-10 h-full w-72 max-w-[85vw] shadow-xl">{sidebarContent}</div>
        </div>
      )}

      {/* Main Chat Pane */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Chat Header */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E8EAED] bg-[#F8F9FA]/80 px-3 py-2.5 sm:px-4">
          <div className="flex items-center gap-2 min-w-0">
            <button
              type="button"
              onClick={() => setMobileDrawerOpen(true)}
              aria-label="Open conversations"
              className="rounded-lg p-1.5 text-[#5F6368] hover:bg-black/5 lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <button
              type="button"
              onClick={() => setSidebarOpen((v) => !v)}
              aria-label={sidebarOpen ? 'Hide conversation sidebar' : 'Show conversation sidebar'}
              className="hidden rounded-lg p-1.5 text-[#5F6368] hover:bg-black/5 lg:inline-flex"
            >
              <Menu className="h-4 w-4" />
            </button>

            <select
              value={selectedProvider}
              onChange={(e) => void handleProviderChange(e.target.value)}
              aria-label="Select AI Brain provider"
              className="h-8 max-w-[200px] rounded-full border border-[#E0E2EC] bg-white px-3 text-xs font-semibold text-[#1F1F1F] focus:border-gblue focus:outline-none focus:ring-2 focus:ring-gblue/20"
            >
              {providers.map((p) => (
                <option key={p.name} value={p.name}>
                  {p.label}
                </option>
              ))}
            </select>

            {selectedProvider !== 'manual_handoff' && (
              <input
                type="text"
                value={selectedModel}
                onChange={(e) => setSelectedModel(e.target.value)}
                aria-label="Model name"
                placeholder={activeProviderMeta?.model || 'Default model'}
                className="hidden sm:block h-8 w-36 md:w-44 rounded-full border border-[#E0E2EC] bg-white px-3 font-mono text-[11px] text-[#444746] focus:border-gblue focus:outline-none focus:ring-2 focus:ring-gblue/20"
              />
            )}
          </div>

          <div className="flex items-center gap-2">
            {selectedProvider === 'chatgpt_oauth' && (
              <span
                className={cn(
                  'inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-medium',
                  !chatGptBlocked
                    ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                    : 'border-amber-200 bg-amber-50 text-amber-800'
                )}
              >
                <span
                  className={cn(
                    'h-1.5 w-1.5 rounded-full',
                    !chatGptBlocked ? 'bg-emerald-500' : 'bg-amber-500'
                  )}
                />
                {!chatGptBlocked ? 'Connected' : 'Setup needed'}
              </span>
            )}
            <button
              type="button"
              onClick={handleNewChat}
              className="inline-flex items-center gap-1 rounded-full border border-[#E0E2EC] bg-white px-2.5 py-1 text-[11px] font-medium text-[#1F1F1F] hover:bg-surface-tonal lg:hidden"
            >
              <Plus className="h-3 w-3" /> New
            </button>
          </div>
        </div>

        {/* Message Thread */}
        <div className="flex-1 overflow-y-auto px-3 py-4 sm:px-5 space-y-4 bg-canvas/40">
          {chatGptBlocked && (
            <div className="mx-auto max-w-2xl space-y-2.5">
              <ChatGptConnectCard
                compact
                onStatusChange={setChatGptStatus}
                onGoToSettings={() => navigate('/settings')}
              />
              <div className="flex flex-wrap items-center justify-center gap-2 pt-0.5">
                <button
                  type="button"
                  onClick={() => void handleProviderChange('gemini')}
                  className="inline-flex items-center gap-1.5 rounded-full bg-gradient-to-r from-[#2563EB] to-[#4F46E5] px-3.5 py-1.5 text-xs font-semibold text-white shadow-sm hover:opacity-95 transition-opacity"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  <span>Use Gemini Instead</span>
                </button>
                <button
                  type="button"
                  onClick={() => void handleProviderChange('manual_handoff')}
                  className="inline-flex items-center gap-1.5 rounded-full border border-[#E0E2EC] bg-white px-3.5 py-1.5 text-xs font-medium text-[#1F1F1F] hover:bg-surface-tonal transition-colors"
                >
                  <span>Use Manual Handoff</span>
                </button>
              </div>
            </div>
          )}

          {loadingThread ? (
            <div className="flex h-40 items-center justify-center gap-2 text-xs text-[#5F6368]">
              <Loader2 className="h-4 w-4 animate-spin text-gblue" />
              Loading messages…
            </div>
          ) : messages.length === 0 ? (
            <div className="mx-auto flex max-w-2xl flex-col items-center justify-center py-8 text-center">
              <ZcaeLogo size={52} className="mb-3" />
              <h2 className="text-lg font-semibold text-[#1F1F1F]">
                Ask your AI brain anything
              </h2>
              <p className="mt-1 max-w-md text-xs text-[#5F6368] leading-relaxed">
                Chat directly inside ZCAE using{' '}
                <strong>{activeProviderMeta?.label || selectedProvider}</strong>. Your
                conversation history stays isolated to your account.
              </p>
              <div className="mt-6 grid w-full grid-cols-1 gap-2 sm:grid-cols-2">
                {STARTER_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    onClick={() => void sendMessage(prompt)}
                    disabled={chatGptBlocked || sending}
                    className="rounded-2xl border border-[#E0E2EC] bg-white p-3.5 text-left text-xs text-[#1F1F1F] hover:border-gblue hover:bg-accent-subtle/30 transition-all disabled:opacity-50"
                  >
                    <Sparkles className="mb-1.5 h-3.5 w-3.5 text-gblue" />
                    <span className="leading-snug block">{prompt}</span>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="mx-auto max-w-3xl space-y-4">
              {messages.map((msg) => {
                const isUser = msg.role === 'user';
                const isStreaming = msg.status === 'streaming';
                const isFailed = msg.status === 'failed';
                return (
                  <div
                    key={msg.id}
                    className={cn(
                      'flex items-start gap-2.5',
                      isUser ? 'justify-end' : 'justify-start'
                    )}
                  >
                    {!isUser && (
                      <div className="mt-0.5 shrink-0">
                        <ZcaeLogo size={28} />
                      </div>
                    )}

                    <div
                      className={cn(
                        'max-w-[85%] sm:max-w-[78%] rounded-2xl px-4 py-3',
                        isUser
                          ? 'bg-gblue text-white rounded-tr-sm'
                          : isFailed
                            ? 'bg-rose-50 border border-rose-200 text-rose-900 rounded-tl-sm'
                            : 'bg-white border border-[#E0E2EC] text-[#1F1F1F] rounded-tl-sm shadow-sm'
                      )}
                    >
                      {msg.content ? (
                        <MessageContent content={msg.content} />
                      ) : isStreaming ? (
                        <div className="flex items-center gap-2 text-xs text-[#5F6368]">
                          <Loader2 className="h-3.5 w-3.5 animate-spin text-gblue" />
                          <span>Thinking…</span>
                        </div>
                      ) : null}

                      {isFailed && (
                        <div className="mt-2 flex flex-wrap items-center justify-between gap-2 border-t border-rose-200/70 pt-2 text-xs text-rose-700">
                          <span className="flex items-center gap-1.5">
                            <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                            {msg.error_message || 'Generation failed.'}
                          </span>
                          <button
                            type="button"
                            onClick={() => handleRetry(msg)}
                            disabled={sending}
                            className="inline-flex items-center gap-1 rounded-full bg-white border border-rose-200 px-2.5 py-1 text-[11px] font-semibold text-rose-700 hover:bg-rose-100"
                          >
                            <RotateCcw className="h-3 w-3" /> Retry
                          </button>
                        </div>
                      )}

                      <div
                        className={cn(
                          'mt-1.5 flex items-center gap-2 text-[10px]',
                          isUser ? 'text-white/75 justify-end' : 'text-[#5F6368]'
                        )}
                      >
                        {formatTime(msg.created_at) && <span>{formatTime(msg.created_at)}</span>}
                        {!isUser && msg.model && <span className="font-mono">{msg.model}</span>}
                        {!isUser && typeof msg.latency_ms === 'number' && msg.latency_ms > 0 && (
                          <span>{(msg.latency_ms / 1000).toFixed(1)}s</span>
                        )}
                      </div>
                    </div>

                    {isUser && (
                      <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-surface-tonal border border-[#E0E2EC] text-[#444746]">
                        <User className="h-3.5 w-3.5" />
                      </div>
                    )}
                  </div>
                );
              })}
              <div ref={messagesEndRef} />
            </div>
          )}
        </div>

        {/* Composer */}
        <div className="border-t border-[#E8EAED] bg-white p-3 sm:p-4">
          <div className="mx-auto flex max-w-3xl items-end gap-2 rounded-3xl border border-[#E0E2EC] bg-surface-tonal/60 px-3 py-2 focus-within:border-gblue focus-within:bg-white focus-within:ring-2 focus-within:ring-gblue/20 transition-all">
            <textarea
              ref={textareaRef}
              rows={1}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleComposerKeyDown}
              disabled={chatGptBlocked}
              placeholder={
                chatGptBlocked
                  ? 'Connect ChatGPT above to start chatting…'
                  : `Message ${activeProviderMeta?.label || selectedProvider}… (Enter to send, Shift+Enter for new line)`
              }
              aria-label="Chat message"
              className="max-h-40 min-h-[24px] flex-1 resize-none bg-transparent py-1.5 text-sm text-[#1F1F1F] placeholder:text-[#5F6368] focus:outline-none disabled:cursor-not-allowed"
            />
            {sending ? (
              <button
                type="button"
                onClick={handleStop}
                aria-label="Stop generating"
                className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-rose-600 text-white hover:bg-rose-700 transition-colors"
              >
                <Square className="h-3.5 w-3.5 fill-current" />
              </button>
            ) : (
              <button
                type="button"
                onClick={() => void sendMessage()}
                disabled={!input.trim() || chatGptBlocked}
                aria-label="Send message"
                className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-gradient-to-r from-[#2563EB] to-[#4F46E5] text-white shadow-sm hover:opacity-95 transition-all disabled:opacity-40 disabled:cursor-not-allowed"
              >
                <Send className="h-4 w-4" />
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
