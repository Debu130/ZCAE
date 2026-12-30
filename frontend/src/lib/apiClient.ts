import { getAppConfig, normalizeBackendUrl, resolveApiBaseUrl } from './appConfig';
import { handleStandaloneRequest } from './standaloneEngine';

const TOKEN_STORAGE_KEY = 'zcae_bearer_token';

export class ApiClientError extends Error {
  status: number;
  code?: string;
  isOffline: boolean;

  constructor(message: string, status: number, code?: string, isOffline = false) {
    super(message);
    this.name = 'ApiClientError';
    this.status = status;
    this.code = code;
    this.isOffline = isOffline;
  }
}

type UnauthorizedHandler = () => void;
let onUnauthorized: UnauthorizedHandler | null = null;

export function setUnauthorizedHandler(handler: UnauthorizedHandler | null) {
  onUnauthorized = handler;
}

/** Persist Bearer token across Android app restarts via localStorage (falls back to sessionStorage). */
export function getStoredBearerToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_STORAGE_KEY) || sessionStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setStoredBearerToken(token: string | null) {
  try {
    if (token) {
      localStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      localStorage.removeItem(TOKEN_STORAGE_KEY);
      sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // ignore storage errors
  }
}

function buildUrl(path: string, params?: Record<string, string | number | boolean | undefined | null>): string {
  const base = resolveApiBaseUrl();
  const cleanPath = path.startsWith('/') ? path : `/${path}`;
  const full = `${base}${cleanPath}`;
  if (!params) return full;
  const search = new URLSearchParams();
  for (const [key, val] of Object.entries(params)) {
    if (val !== undefined && val !== null && val !== '') {
      search.set(key, String(val));
    }
  }
  const qs = search.toString();
  return qs ? `${full}?${qs}` : full;
}

async function parseError(response: Response): Promise<ApiClientError> {
  let detail = `Request failed (${response.status})`;
  let code: string | undefined;
  try {
    const contentType = response.headers.get('content-type') || '';
    if (contentType.includes('application/json')) {
      const data = (await response.json()) as {
        detail?: unknown;
        code?: string;
        message?: string;
      };
      if (typeof data.detail === 'string') {
        detail = data.detail;
      } else if (Array.isArray(data.detail)) {
        detail = data.detail
          .map((item: unknown) =>
            typeof item === 'object' && item && 'msg' in item
              ? String((item as { msg: string }).msg)
              : JSON.stringify(item)
          )
          .join('; ');
      } else if (data.message) {
        detail = data.message;
      }
      if (data.code) code = String(data.code);
    } else {
      const text = await response.text();
      if (text) detail = text.slice(0, 240);
    }
  } catch {
    // keep default detail
  }
  return new ApiClientError(detail, response.status, code, false);
}

/** Test connectivity to a Mode A FastAPI backend URL before saving. */
export async function testBackendConnection(rawUrl: string): Promise<{ ok: boolean; message: string }> {
  const normalized = normalizeBackendUrl(rawUrl);
  const url = normalized ? `${normalized}/api/health` : '/api/health';
  try {
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), 5000);
    const res = await fetch(url, { signal: controller.signal });
    window.clearTimeout(timer);
    if (!res.ok) {
      return { ok: false, message: `Server replied with HTTP ${res.status}` };
    }
    return { ok: true, message: 'Connected to ZCAE backend' };
  } catch {
    return {
      ok: false,
      message: `Cannot reach ${url}. Check server address, Wi-Fi, or tunnel.`,
    };
  }
}

interface RequestOptions extends Omit<RequestInit, 'body'> {
  params?: Record<string, string | number | boolean | undefined | null>;
  body?: unknown;
  skipAuthRedirect?: boolean;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { params, body, headers: customHeaders, skipAuthRedirect, ...rest } = options;
  const method = (rest.method || 'GET').toUpperCase();
  const cfg = getAppConfig();

  // Mode B: route all /api/* calls to the 100% on-device Standalone Engine
  if (cfg.operatingMode === 'standalone') {
    try {
      return await handleStandaloneRequest<T>(method, path, body, params);
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      throw new ApiClientError(msg, 400, 'STANDALONE_ERROR', false);
    }
  }

  // Mode A: talk to configured FastAPI backend URL
  const url = buildUrl(path, params);

  const headers = new Headers(customHeaders);
  const bearer = getStoredBearerToken();
  if (bearer && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${bearer}`);
  }

  let fetchBody: BodyInit | undefined;
  if (body instanceof FormData) {
    fetchBody = body;
  } else if (body !== undefined) {
    if (!headers.has('Content-Type')) {
      headers.set('Content-Type', 'application/json');
    }
    fetchBody = JSON.stringify(body);
  }

  let response: Response;
  try {
    response = await fetch(url, {
      ...rest,
      method,
      headers,
      body: fetchBody,
      credentials: 'include',
    });
  } catch {
    throw new ApiClientError(
      `Unable to reach backend at ${resolveApiBaseUrl()}. Check Server URL in Settings or switch to On-Device Mode.`,
      0,
      'NETWORK_OFFLINE',
      true
    );
  }

  if (response.status === 401 && !skipAuthRedirect && onUnauthorized) {
    onUnauthorized();
  }

  if (!response.ok) {
    throw await parseError(response);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const contentType = response.headers.get('content-type') || '';
  if (!contentType.includes('application/json')) {
    return (await response.text()) as unknown as T;
  }
  return (await response.json()) as T;
}

export const api = {
  get: <T>(path: string, params?: RequestOptions['params'], opts?: Omit<RequestOptions, 'params' | 'method'>) =>
    apiRequest<T>(path, { ...opts, method: 'GET', params }),
  post: <T>(path: string, body?: unknown, opts?: Omit<RequestOptions, 'body' | 'method'>) =>
    apiRequest<T>(path, { ...opts, method: 'POST', body }),
  put: <T>(path: string, body?: unknown, opts?: Omit<RequestOptions, 'body' | 'method'>) =>
    apiRequest<T>(path, { ...opts, method: 'PUT', body }),
  patch: <T>(path: string, body?: unknown, opts?: Omit<RequestOptions, 'body' | 'method'>) =>
    apiRequest<T>(path, { ...opts, method: 'PATCH', body }),
  delete: <T>(path: string, opts?: Omit<RequestOptions, 'method'>) =>
    apiRequest<T>(path, { ...opts, method: 'DELETE' }),
};
