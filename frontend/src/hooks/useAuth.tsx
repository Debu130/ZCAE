import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import {
  api,
  ApiClientError,
  setStoredBearerToken,
  setUnauthorizedHandler,
} from '../lib/apiClient';
import { adaptAuthStatus } from '../lib/adapters';
import type { AuthStatus } from '../types/api';

interface AuthContextValue {
  status: AuthStatus | null;
  loading: boolean;
  apiOffline: boolean;
  error: string | null;
  refresh: () => Promise<void>;
  login: (password: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [apiOffline, setApiOffline] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setError(null);
      const data = await api.get<unknown>('/auth/status', undefined, {
        skipAuthRedirect: true,
      });
      setStatus(adaptAuthStatus(data));
      setApiOffline(false);
    } catch (err) {
      if (err instanceof ApiClientError && (err.isOffline || err.status >= 502)) {
        setApiOffline(true);
        // Allow rendering dashboard shell with clear API-offline banner
        setStatus({
          password_enabled: false,
          authenticated: true,
          is_localhost:
            window.location.hostname === 'localhost' ||
            window.location.hostname === '127.0.0.1',
        });
      } else {
        setError(err instanceof Error ? err.message : 'Failed to check auth status');
        setStatus({
          password_enabled: false,
          authenticated: true,
          is_localhost:
            window.location.hostname === 'localhost' ||
            window.location.hostname === '127.0.0.1',
        });
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setStatus((prev) =>
        prev ? { ...prev, password_enabled: true, authenticated: false } : prev
      );
    });
    return () => setUnauthorizedHandler(null);
  }, []);

  const login = useCallback(async (password: string) => {
    const res = await api.post<{ access_token?: string; token?: string; authenticated?: boolean }>(
      '/auth/login',
      { password },
      { skipAuthRedirect: true }
    );
    const bearer = res?.access_token || res?.token;
    if (bearer) {
      setStoredBearerToken(bearer);
    }
    await refresh();
  }, [refresh]);

  const logout = useCallback(async () => {
    try {
      await api.post('/auth/logout', {}, { skipAuthRedirect: true });
    } catch {
      // ignore errors on logout
    }
    setStoredBearerToken(null);
    await refresh();
  }, [refresh]);

  const value = useMemo(
    () => ({ status, loading, apiOffline, error, refresh, login, logout }),
    [status, loading, apiOffline, error, refresh, login, logout]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within AuthProvider');
  }
  return ctx;
}
