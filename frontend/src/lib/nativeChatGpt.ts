import { registerPlugin, type PluginListenerHandle } from '@capacitor/core';
import { isNativeApp } from './native';
import type { ChatGptOAuthStatus, ChatGptOAuthVerifyResponse } from '../types/api';

export interface NativeSiwcAccount {
  account_key: string;
  account_email: string;
  plan_type?: string | null;
  state: string;
}

export interface NativeChatGptStatus extends ChatGptOAuthStatus {
  ext_agent_host_id?: string;
  active_account_key?: string;
  accounts?: NativeSiwcAccount[];
}

export interface NativeChatMessage {
  role: 'user' | 'assistant' | 'system';
  content: string;
}

interface ChatGptNativePluginInterface {
  getStatus(): Promise<NativeChatGptStatus>;
  getHostId(): Promise<{ ext_agent_host_id: string }>;
  startAuthorization(opts?: { accountKey?: string; forceNewAccount?: boolean }): Promise<NativeChatGptStatus & { authorization_url?: string }>;
  cancelAuthorization(): Promise<NativeChatGptStatus>;
  verifyConnection(): Promise<ChatGptOAuthVerifyResponse & { error?: string }>;
  refreshSession(): Promise<NativeChatGptStatus>;
  switchAccount(opts: { accountKey: string }): Promise<NativeChatGptStatus>;
  disconnect(opts?: { accountKey?: string }): Promise<NativeChatGptStatus>;
  sendChat(opts: {
    messages: NativeChatMessage[];
    systemPrompt?: string;
    model?: string;
  }): Promise<{ text: string; model: string; provider: string }>;
  abortChat(): Promise<void>;
  addListener(
    eventName: 'oauthStateChanged',
    listenerFunc: (status: NativeChatGptStatus) => void
  ): Promise<PluginListenerHandle>;
  addListener(
    eventName: 'chatDelta',
    listenerFunc: (data: { text: string }) => void
  ): Promise<PluginListenerHandle>;
}

const ChatGptNative = registerPlugin<ChatGptNativePluginInterface>('ChatGptNative');

export function hasNativeChatGpt(): boolean {
  return isNativeApp();
}

export async function nativeChatGptGetStatus(): Promise<NativeChatGptStatus> {
  return ChatGptNative.getStatus();
}

export async function nativeChatGptStartAuth(opts?: {
  accountKey?: string;
  forceNewAccount?: boolean;
}): Promise<NativeChatGptStatus & { authorization_url?: string }> {
  return ChatGptNative.startAuthorization(opts || {});
}

export async function nativeChatGptVerify(): Promise<ChatGptOAuthVerifyResponse & { error?: string }> {
  return ChatGptNative.verifyConnection();
}

export async function nativeChatGptRefresh(): Promise<NativeChatGptStatus> {
  return ChatGptNative.refreshSession();
}

export async function nativeChatGptDisconnect(accountKey?: string): Promise<NativeChatGptStatus> {
  return ChatGptNative.disconnect(accountKey ? { accountKey } : {});
}

export async function nativeChatGptCancelAuth(): Promise<NativeChatGptStatus> {
  return ChatGptNative.cancelAuthorization();
}

export async function nativeChatGptSwitchAccount(accountKey: string): Promise<NativeChatGptStatus> {
  return ChatGptNative.switchAccount({ accountKey });
}

export async function nativeChatGptSendChat(opts: {
  messages: NativeChatMessage[];
  systemPrompt?: string;
  model?: string;
  onDelta?: (text: string) => void;
}): Promise<{ text: string; model: string; provider: string }> {
  let handle: PluginListenerHandle | null = null;
  if (opts.onDelta) {
    handle = await ChatGptNative.addListener('chatDelta', (evt) => {
      if (evt?.text) opts.onDelta?.(evt.text);
    });
  }
  try {
    return await ChatGptNative.sendChat({
      messages: opts.messages,
      systemPrompt: opts.systemPrompt,
      model: opts.model,
    });
  } finally {
    if (handle) {
      await handle.remove();
    }
  }
}

export async function nativeChatGptAbortChat(): Promise<void> {
  return ChatGptNative.abortChat();
}

export async function onNativeChatGptStateChange(
  listener: (status: NativeChatGptStatus) => void
): Promise<PluginListenerHandle | null> {
  if (!isNativeApp()) return null;
  return ChatGptNative.addListener('oauthStateChanged', listener);
}
