import { api, ApiClientError, getStoredBearerToken } from '../lib/apiClient';
import { getAppConfig, resolveApiBaseUrl } from '../lib/appConfig';
import { adaptAiProvidersFromApi, adaptAuthStatus } from '../lib/adapters';
import {
  hasNativeChatGpt,
  nativeChatGptAbortChat,
  nativeChatGptDisconnect,
  nativeChatGptGetStatus,
  nativeChatGptRefresh,
  nativeChatGptSendChat,
  nativeChatGptStartAuth,
  nativeChatGptVerify,
} from '../lib/nativeChatGpt';
import {
  getStandaloneConversationMessages,
  getStandaloneExecutiveContext,
  recordStandaloneChatTurn,
} from '../lib/standaloneEngine';
import type {
  AiProvidersResponse,
  AuthStatus,
  ChatConversation,
  ChatConversationDetail,
  ChatConversationListResponse,
  ChatGptOAuthStartResponse,
  ChatGptOAuthStatus,
  ChatGptOAuthVerifyResponse,
  ChatSendRequest,
  ChatSendResponse,
  ChatStreamEvent,
  UserPublic,
} from '../types/api';

export const STANDALONE_CHATGPT_NOTICE =
  'Official OpenAI Sign in with ChatGPT (OAuth 2.0 + PKCE) requires the connected local backend runtime (Mode A) for encrypted server-side token storage. Switch to Mode A in Settings to connect your ChatGPT account without an API key.';

export function getStandaloneChatGptStatus(): ChatGptOAuthStatus {
  return {
    state: 'not_connected',
    provider: 'chatgpt',
    configured: false,
    mode: 'standalone',
    account_email: null,
    plan_type: null,
    eligible: null,
    eligibility_note: STANDALONE_CHATGPT_NOTICE,
    granted_scopes: [],
    has_plan_usage_scope: false,
    expires_at: null,
    earliest_refresh_at: null,
    last_verified_at: null,
    last_error: null,
    requires_approval: false,
    approval_url: 'https://openai.com/form/sign-in-with-chatgpt-interest/',
    callback_url: null,
    standalone_notice: true,
  };
}

// ---------------------------------------------------------------------------
// Auth
// ---------------------------------------------------------------------------

export interface LoginPayload {
  password: string;
  username?: string;
  email?: string;
}

export interface RegisterPayload {
  username: string;
  email?: string;
  password: string;
}

export interface AuthSessionResponse {
  authenticated: boolean;
  access_token?: string;
  expires_at?: number;
  user?: UserPublic | null;
}

export async function getAuthStatus(): Promise<AuthStatus> {
  const data = await api.get<unknown>('/auth/status', undefined, { skipAuthRedirect: true });
  return adaptAuthStatus(data);
}

export async function loginAccount(payload: LoginPayload): Promise<AuthSessionResponse> {
  const body: Record<string, string> = { password: payload.password };
  if (payload.username?.trim()) body.username = payload.username.trim();
  if (payload.email?.trim()) body.email = payload.email.trim();
  return api.post<AuthSessionResponse>('/auth/login', body, { skipAuthRedirect: true });
}

export async function registerAccount(payload: RegisterPayload): Promise<AuthSessionResponse> {
  const body: Record<string, string> = {
    username: payload.username.trim(),
    password: payload.password,
  };
  if (payload.email?.trim()) body.email = payload.email.trim();
  return api.post<AuthSessionResponse>('/auth/register', body, { skipAuthRedirect: true });
}

// ---------------------------------------------------------------------------
// ChatGPT Official OAuth (SIWC)
// ---------------------------------------------------------------------------

function shouldUseNativeChatGpt(): boolean {
  if (!hasNativeChatGpt()) return false;
  const cfg = getAppConfig();
  return cfg.operatingMode === 'standalone' || !cfg.backendUrl.trim();
}

export async function getChatGptOAuthStatus(): Promise<ChatGptOAuthStatus> {
  if (shouldUseNativeChatGpt()) {
    return nativeChatGptGetStatus();
  }
  if (getAppConfig().operatingMode === 'standalone') {
    return getStandaloneChatGptStatus();
  }
  return api.get<ChatGptOAuthStatus>('/oauth/chatgpt/status');
}

export async function startChatGptOAuth(redirectUri?: string): Promise<ChatGptOAuthStartResponse> {
  if (shouldUseNativeChatGpt()) {
    const res = await nativeChatGptStartAuth();
    return {
      state: res.state,
      status: res.state,
      authorization_url: res.authorization_url || '',
      callback_url: res.callback_url || '',
      oauth_state: '',
      mode: 'native_android_siwc',
    };
  }
  if (getAppConfig().operatingMode === 'standalone') {
    throw new ApiClientError(STANDALONE_CHATGPT_NOTICE, 400, 'STANDALONE_UNSUPPORTED', false);
  }
  const body = redirectUri ? { redirect_uri: redirectUri } : {};
  return api.post<ChatGptOAuthStartResponse>('/oauth/chatgpt/start', body);
}

export async function verifyChatGptOAuth(): Promise<ChatGptOAuthVerifyResponse> {
  if (shouldUseNativeChatGpt()) {
    return nativeChatGptVerify();
  }
  if (getAppConfig().operatingMode === 'standalone') {
    return {
      ok: false,
      models: [],
      status: getStandaloneChatGptStatus(),
    };
  }
  return api.post<ChatGptOAuthVerifyResponse>('/oauth/chatgpt/verify', {});
}

export async function refreshChatGptOAuth(force = false): Promise<ChatGptOAuthStatus> {
  if (shouldUseNativeChatGpt()) {
    return nativeChatGptRefresh();
  }
  if (getAppConfig().operatingMode === 'standalone') {
    throw new ApiClientError(STANDALONE_CHATGPT_NOTICE, 400, 'STANDALONE_UNSUPPORTED', false);
  }
  return api.post<ChatGptOAuthStatus>(
    force ? '/oauth/chatgpt/refresh?force=true' : '/oauth/chatgpt/refresh',
    {}
  );
}

export async function disconnectChatGptOAuth(): Promise<ChatGptOAuthStatus> {
  if (shouldUseNativeChatGpt()) {
    return nativeChatGptDisconnect();
  }
  if (getAppConfig().operatingMode === 'standalone') {
    return getStandaloneChatGptStatus();
  }
  return api.post<ChatGptOAuthStatus>('/oauth/chatgpt/disconnect', {});
}

// ---------------------------------------------------------------------------
// AI Providers
// ---------------------------------------------------------------------------

export async function getAiProviders(): Promise<AiProvidersResponse> {
  const raw = await api.get<Record<string, unknown>>('/ai/providers');
  const providers = adaptAiProvidersFromApi(raw);
  const fallback_order = Array.isArray(raw?.fallback_order)
    ? (raw.fallback_order as string[])
    : providers.filter((p) => p.enabled).map((p) => p.name);
  let preferred_provider =
    typeof raw?.preferred_provider === 'string' && raw.preferred_provider
      ? raw.preferred_provider
      : null;

  if (shouldUseNativeChatGpt()) {
    try {
      const nativeStatus = await nativeChatGptGetStatus();
      const connected = nativeStatus.state === 'connected' && Boolean(nativeStatus.has_plan_usage_scope);
      const idx = providers.findIndex((p) => p.name === 'chatgpt_oauth');
      if (idx >= 0) {
        providers[idx] = {
          ...providers[idx],
          configured: true,
          enabled: connected || providers[idx].enabled,
          connection_state: nativeStatus.state,
          has_plan_usage_scope: nativeStatus.has_plan_usage_scope,
          plan_type: nativeStatus.plan_type,
          account_email: nativeStatus.account_email,
          eligibility_note: nativeStatus.eligibility_note,
        };
      }
      if (connected && (!preferred_provider || preferred_provider === 'manual_handoff')) {
        preferred_provider = 'chatgpt_oauth';
      }
    } catch {
      // keep fallback metadata if plugin unavailable
    }
  }

  return { fallback_order, preferred_provider, providers };
}

export async function setPreferredAiProvider(provider: string | null): Promise<AiProvidersResponse> {
  const raw = await api.put<Record<string, unknown>>('/ai/providers', {
    preferred_provider: provider ?? '',
  });
  const providers = adaptAiProvidersFromApi(raw);
  const fallback_order = Array.isArray(raw?.fallback_order)
    ? (raw.fallback_order as string[])
    : providers.filter((p) => p.enabled).map((p) => p.name);
  const preferred_provider =
    typeof raw?.preferred_provider === 'string' && raw.preferred_provider
      ? raw.preferred_provider
      : null;
  return { fallback_order, preferred_provider, providers };
}

// ---------------------------------------------------------------------------
// In-App AI Chat & Conversations
// ---------------------------------------------------------------------------

export async function listConversations(limit = 50, offset = 0): Promise<ChatConversationListResponse> {
  return api.get<ChatConversationListResponse>('/ai/conversations', { limit, offset });
}

export async function createConversation(payload: {
  title?: string;
  provider?: string | null;
  model?: string | null;
  system_prompt?: string | null;
}): Promise<ChatConversation> {
  return api.post<ChatConversation>('/ai/conversations', payload);
}

export async function getConversation(id: string): Promise<ChatConversationDetail> {
  return api.get<ChatConversationDetail>(`/ai/conversations/${encodeURIComponent(id)}`);
}

export async function deleteConversation(id: string): Promise<{ ok: boolean; deleted: boolean; id: string }> {
  return api.delete(`/ai/conversations/${encodeURIComponent(id)}`);
}

export async function sendChatMessage(payload: ChatSendRequest): Promise<ChatSendResponse> {
  return api.post<ChatSendResponse>('/ai/chat', payload);
}

/**
 * Stream an assistant reply from `POST /api/ai/chat/stream` (SSE).
 * Cleanly parses `meta`, `delta`, `done`, and `error` events and respects `AbortSignal`.
 * In Mode B (`standalone`), falls back to the non-streaming standalone handler and emits events.
 */
export async function streamChatMessage(
  payload: ChatSendRequest,
  onEvent: (event: ChatStreamEvent) => void,
  signal?: AbortSignal
): Promise<void> {
  if (getAppConfig().operatingMode === 'standalone' || shouldUseNativeChatGpt()) {
    if (payload.provider === 'chatgpt_oauth' && shouldUseNativeChatGpt()) {
      const convId = payload.conversation_id || `conv_${Date.now()}`;
      const userMsgId = `msg_u_${Date.now()}`;
      const assistantMsgId = `msg_a_${Date.now()}`;
      const modelName = payload.model || 'gpt-5';
      const priorMessages = getStandaloneConversationMessages(payload.conversation_id);
      const historyMessages = [
        ...priorMessages,
        { role: 'user' as const, content: payload.message },
      ];
      const execContext = getStandaloneExecutiveContext();
      const systemPrompt = payload.system_prompt
        ? `${execContext}\n\n${payload.system_prompt}`
        : execContext;

      onEvent({
        type: 'meta',
        data: {
          conversation_id: convId,
          user_message_id: userMsgId,
          assistant_message_id: assistantMsgId,
          provider: 'chatgpt_oauth',
          model: modelName,
        },
      });
      const abortListener = () => {
        void nativeChatGptAbortChat();
      };
      signal?.addEventListener('abort', abortListener, { once: true });
      try {
        const res = await nativeChatGptSendChat({
          messages: historyMessages,
          systemPrompt,
          model: modelName,
          onDelta: (text) => onEvent({ type: 'delta', data: { text } }),
        });
        const saved = recordStandaloneChatTurn({
          conversationId: convId,
          userMessageId: userMsgId,
          assistantMessageId: assistantMsgId,
          userText: payload.message,
          assistantText: res.text,
          provider: 'chatgpt_oauth',
          model: res.model || modelName,
          systemPrompt: payload.system_prompt || null,
        });
        onEvent({
          type: 'done',
          data: {
            conversation_id: convId,
            assistant_message: saved.assistantMsg as unknown as ChatStreamEvent['type'] extends never
              ? never
              : {
                  id: string;
                  conversation_id: string;
                  user_id: string;
                  role: 'assistant';
                  content: string;
                  provider: string;
                  model: string;
                  status: string;
                  created_at: string;
                },
            provider: 'chatgpt_oauth',
            model: res.model || modelName,
          },
        });
        return;
      } finally {
        signal?.removeEventListener('abort', abortListener);
      }
    }
    const res = await sendChatMessage(payload);
    onEvent({
      type: 'meta',
      data: {
        conversation_id: res.conversation.id,
        user_message_id: res.user_message.id,
        assistant_message_id: res.assistant_message.id,
        provider: res.provider,
        model: res.model,
      },
    });
    if (res.assistant_message.content) {
      onEvent({ type: 'delta', data: { text: res.assistant_message.content } });
    }
    onEvent({
      type: 'done',
      data: {
        conversation_id: res.conversation.id,
        assistant_message: res.assistant_message,
        provider: res.provider,
        model: res.model,
        latency_ms: res.latency_ms,
      },
    });
    return;
  }

  const base = resolveApiBaseUrl();
  const url = `${base}/ai/chat/stream`;
  const headers = new Headers({
    'Content-Type': 'application/json',
    Accept: 'text/event-stream',
  });
  const bearer = getStoredBearerToken();
  if (bearer) {
    headers.set('Authorization', `Bearer ${bearer}`);
  }

  let response: Response;
  try {
    response = await fetch(url, {
      method: 'POST',
      headers,
      body: JSON.stringify(payload),
      credentials: 'include',
      signal,
    });
  } catch (err) {
    if (signal?.aborted || (err instanceof DOMException && err.name === 'AbortError')) {
      return;
    }
    throw new ApiClientError(
      `Unable to reach chat backend at ${base}.`,
      0,
      'NETWORK_OFFLINE',
      true
    );
  }

  if (!response.ok) {
    let detail = `Chat request failed (${response.status})`;
    try {
      const data = (await response.json()) as { detail?: string; message?: string };
      detail = data.detail || data.message || detail;
    } catch {
      // keep default message
    }
    throw new ApiClientError(detail, response.status);
  }

  if (!response.body) {
    throw new ApiClientError('Streaming response body is unavailable.', 500);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  const dispatchBlock = (block: string) => {
    const lines = block.split('\n');
    let eventType = 'message';
    const dataLines: string[] = [];
    for (const rawLine of lines) {
      const line = rawLine.replace(/\r$/, '');
      if (!line || line.startsWith(':')) continue;
      if (line.startsWith('event:')) {
        eventType = line.slice(6).trim();
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trim());
      }
    }
    if (dataLines.length === 0) return;
    const rawData = dataLines.join('\n');
    try {
      const parsed = JSON.parse(rawData) as Record<string, unknown>;
      if (
        eventType === 'meta' ||
        eventType === 'delta' ||
        eventType === 'done' ||
        eventType === 'error'
      ) {
        onEvent({ type: eventType, data: parsed } as ChatStreamEvent);
      }
    } catch {
      if (eventType === 'delta') {
        onEvent({ type: 'delta', data: { text: rawData } });
      }
    }
  };

  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const parts = buffer.split(/\r?\n\r?\n/);
      buffer = parts.pop() || '';
      for (const part of parts) {
        dispatchBlock(part);
      }
    }
    if (buffer.trim()) {
      dispatchBlock(buffer);
    }
  } catch (err) {
    if (signal?.aborted || (err instanceof DOMException && err.name === 'AbortError')) {
      return;
    }
    throw err;
  } finally {
    reader.releaseLock();
  }
}
