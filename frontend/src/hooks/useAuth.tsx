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

import { loginAccount, registerAccount, type LoginPayload, type RegisterPayload } from '../api/client';

interface AuthContextValue {
  status: AuthStatus | null;
  loading: boolean;
  apiOffline: boolean;
  error: string | null;
  refresh: () => Promise<void>;
  login: (credentials: string | LoginPayload) => Promise<void>;
  register: (payload: RegisterPayload) => Promise<void>;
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
          allow_registration: false,
          user: null,
        });
      } else {
        setApiOffline(false);
        setError(err instanceof Error ? err.message : 'Failed to check auth status');
        setStatus({
          password_enabled: true,
          authenticated: false,
          is_localhost:
            window.location.hostname === 'localhost' ||
            window.location.hostname === '127.0.0.1',
          allow_registration: false,
          user: null,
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
        prev ? { ...prev, password_enabled: true, authenticated: false, user: null } : prev
      );
    });
    return () => setUnauthorizedHandler(null);
  }, []);

  const login = useCallback(
    async (credentials: string | LoginPayload) => {
      const payload: LoginPayload =
        typeof credentials === 'string' ? { password: credentials } : credentials;
      const res = await loginAccount(payload);
      if (res?.access_token) {
        setStoredBearerToken(res.access_token);
      }
      await refresh();
    },
    [refresh]
  );

  const register = useCallback(
    async (payload: RegisterPayload) => {
      const res = await registerAccount(payload);
      if (res?.access_token) {
        setStoredBearerToken(res.access_token);
      }
      await refresh();
    },
    [refresh]
  );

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
    () => ({ status, loading, apiOffline, error, refresh, login, register, logout }),
    [status, loading, apiOffline, error, refresh, login, register, logout]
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
