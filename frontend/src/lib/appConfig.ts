export type AppOperatingMode = 'connected' | 'standalone';
export type AiBrainMode = 'auto' | 'manual';
export type StandaloneAiProvider = 'gemini' | 'groq' | 'openrouter' | 'custom';

export interface ZcaeAppConfig {
  /** Mode A ('connected') talks to FastAPI backend; Mode B ('standalone') runs 100% on-device. */
  operatingMode: AppOperatingMode;
  /** Home page switch: 'auto' uses API/Ollama brain; 'manual' uses 1-click ChatGPT/Gemini handoff. */
  aiBrainMode: AiBrainMode;
  /** Mode A backend base URL (e.g. http://192.168.1.5:8000 or https://my-tunnel.trycloudflare.com). */
  backendUrl: string;
  /** Mode B default provider for on-device Auto AI calls. */
  standaloneProvider: StandaloneAiProvider;
  /** Mode B user API key (stored locally on device). */
  standaloneApiKey: string;
  /** Mode B model override (empty uses provider default free model). */
  standaloneModel: string;
  /** Mode B custom OpenAI-compatible base URL (used when provider === 'custom'). */
  standaloneCustomBaseUrl: string;
  /** Preferred manual handoff target when AI Brain switch is set to Manual. */
  manualAiTarget: 'chatgpt' | 'gemini';
  /** Whether the user has completed the initial ZCAE welcome/mode selector. */
  onboardingDone: boolean;
}

const STORAGE_KEY = 'zcae_app_config_v1';

const isNativePlatform = (): boolean => {
  try {
    const cap = (window as unknown as { Capacitor?: { isNativePlatform?: () => boolean } }).Capacitor;
    return Boolean(cap?.isNativePlatform?.());
  } catch {
    return false;
  }
};

export function getDefaultConfig(): ZcaeAppConfig {
  const envBase = (import.meta.env.VITE_API_BASE_URL as string | undefined) || '';
  const native = typeof window !== 'undefined' && isNativePlatform();
  return {
    // On native APK default to Mode B (standalone) so it works immediately with zero server setup;
    // users can switch to Mode A (Connected Backend) anytime from Home or Settings.
    operatingMode: native ? 'standalone' : 'connected',
    aiBrainMode: 'auto',
    backendUrl: envBase ? envBase.replace(/\/api\/?$/, '') : '',
    standaloneProvider: 'gemini',
    standaloneApiKey: '',
    standaloneModel: '',
    standaloneCustomBaseUrl: '',
    manualAiTarget: 'gemini',
    onboardingDone: false,
  };
}

let cachedConfig: ZcaeAppConfig | null = null;
const listeners = new Set<(cfg: ZcaeAppConfig) => void>();

export function getAppConfig(): ZcaeAppConfig {
  if (cachedConfig) return cachedConfig;
  const fallback = getDefaultConfig();
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) {
      cachedConfig = fallback;
      return cachedConfig;
    }
    const parsed = JSON.parse(raw) as Partial<ZcaeAppConfig>;
    const backendUrl =
      typeof parsed.backendUrl === 'string' ? parsed.backendUrl : fallback.backendUrl;
    const rawMode =
      parsed.operatingMode === 'connected' || parsed.operatingMode === 'standalone'
        ? parsed.operatingMode
        : fallback.operatingMode;
    // On native Android, Mode A without a configured backendUrl can never reach a server;
    // automatically use On-Device mode so upgrades never get stuck on dead /api calls.
    const safeMode: AppOperatingMode =
      isNativePlatform() && rawMode === 'connected' && !backendUrl.trim()
        ? 'standalone'
        : rawMode;
    cachedConfig = {
      ...fallback,
      ...parsed,
      backendUrl,
      operatingMode: safeMode,
      aiBrainMode:
        parsed.aiBrainMode === 'auto' || parsed.aiBrainMode === 'manual'
          ? parsed.aiBrainMode
          : fallback.aiBrainMode,
    };
    return cachedConfig;
  } catch {
    cachedConfig = fallback;
    return cachedConfig;
  }
}

export function updateAppConfig(patch: Partial<ZcaeAppConfig>): ZcaeAppConfig {
  const next: ZcaeAppConfig = {
    ...getAppConfig(),
    ...patch,
  };
  cachedConfig = next;
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  } catch {
    // ignore storage quota errors
  }
  listeners.forEach((fn) => fn(next));
  return next;
}

export function subscribeAppConfig(listener: (cfg: ZcaeAppConfig) => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function normalizeBackendUrl(raw: string): string {
  const trimmed = raw.trim().replace(/\/+$/, '');
  if (!trimmed) return '';
  return trimmed.replace(/\/api$/i, '');
}

export function resolveApiBaseUrl(config?: ZcaeAppConfig): string {
  const cfg = config || getAppConfig();
  const normalized = normalizeBackendUrl(cfg.backendUrl);
  if (normalized) {
    return `${normalized}/api`;
  }
  const envBase = (import.meta.env.VITE_API_BASE_URL as string | undefined) || '';
  if (envBase) {
    return envBase.replace(/\/+$/, '');
  }
  return '/api';
}

export const STANDALONE_PROVIDER_META: Record<
  StandaloneAiProvider,
  {
    label: string;
    defaultModel: string;
    keyUrl: string;
    keyHint: string;
  }
> = {
  gemini: {
    label: 'Google Gemini',
    defaultModel: 'gemini-2.0-flash',
    keyUrl: 'https://aistudio.google.com/apikey',
    keyHint: 'Free API key from Google AI Studio',
  },
  groq: {
    label: 'Groq',
    defaultModel: 'llama-3.3-70b-versatile',
    keyUrl: 'https://console.groq.com/keys',
    keyHint: 'Fast free-tier Llama models',
  },
  openrouter: {
    label: 'OpenRouter',
    defaultModel: 'meta-llama/llama-3.3-70b-instruct:free',
    keyUrl: 'https://openrouter.ai/keys',
    keyHint: 'Free models router (no card for :free)',
  },
  custom: {
    label: 'Custom OpenAI-Compatible',
    defaultModel: 'gpt-4o-mini',
    keyUrl: '',
    keyHint: 'Any OpenAI-compatible base URL',
  },
};
