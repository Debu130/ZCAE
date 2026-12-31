import { useState, type FormEvent } from 'react';
import { Lock, Mail, ShieldAlert, User, UserPlus, LogIn } from 'lucide-react';
import { useAuth } from '../hooks/useAuth';
import { Button } from '../components/ui/Button';
import { Card, CardContent } from '../components/ui/Card';
import { FieldLabel, Input } from '../components/ui/Input';
import { ZcaeLogo } from '../components/ui/ZcaeLogo';
import { cn } from '../lib/cn';

type AuthTab = 'signin' | 'register';

export function LoginPage() {
  const { login, register, status } = useAuth();
  const allowRegistration = Boolean(status?.allow_registration);
  const [tab, setTab] = useState<AuthTab>('signin');
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleTabChange = (next: AuthTab) => {
    setTab(next);
    setError(null);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);

    if (tab === 'register') {
      if (username.trim().length < 3) {
        setError('Username must be at least 3 characters.');
        return;
      }
      if (password.length < 8) {
        setError('Password must be at least 8 characters.');
        return;
      }
      setSubmitting(true);
      try {
        await register({
          username: username.trim(),
          email: email.trim() || undefined,
          password,
        });
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Unable to create account');
      } finally {
        setSubmitting(false);
      }
      return;
    }

    if (!password) {
      setError('Enter your password.');
      return;
    }
    setSubmitting(true);
    try {
      await login({
        username: username.trim() || undefined,
        password,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Invalid credentials');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-canvas px-4 py-12">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex flex-col items-center text-center">
          <ZcaeLogo size={56} className="mb-3.5" />
          <h1 className="text-xl font-bold text-[#1F1F1F] tracking-tight">ZCAE</h1>
          <p className="mt-1 text-xs text-[#5F6368]">
            {tab === 'register'
              ? 'Create your local account for isolated AI chats & OAuth connections.'
              : 'Sign in with your account or leave username blank for local admin password.'}
          </p>
        </div>

        <Card className="rounded-3xl border-[#E0E2EC] shadow-sm">
          <CardContent className="pt-5">
            {allowRegistration && (
              <div
                role="tablist"
                aria-label="Authentication mode"
                className="mb-5 grid grid-cols-2 rounded-full bg-surface-tonal p-1 border border-[#E0E2EC]"
              >
                <button
                  type="button"
                  role="tab"
                  aria-selected={tab === 'signin'}
                  onClick={() => handleTabChange('signin')}
                  className={cn(
                    'flex items-center justify-center gap-1.5 rounded-full py-2 text-xs font-semibold transition-all duration-200',
                    tab === 'signin'
                      ? 'bg-white text-accent-ink shadow-sm ring-1 ring-black/5'
                      : 'text-[#5F6368] hover:text-[#1F1F1F]'
                  )}
                >
                  <LogIn className="h-3.5 w-3.5" />
                  <span>Sign In</span>
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={tab === 'register'}
                  onClick={() => handleTabChange('register')}
                  className={cn(
                    'flex items-center justify-center gap-1.5 rounded-full py-2 text-xs font-semibold transition-all duration-200',
                    tab === 'register'
                      ? 'bg-white text-accent-ink shadow-sm ring-1 ring-black/5'
                      : 'text-[#5F6368] hover:text-[#1F1F1F]'
                  )}
                >
                  <UserPlus className="h-3.5 w-3.5" />
                  <span>Create Account</span>
                </button>
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <FieldLabel
                  htmlFor="login-username"
                  hint={tab === 'signin' ? 'Optional for admin' : 'Required'}
                >
                  {tab === 'register' ? 'Username' : 'Username or Email'}
                </FieldLabel>
                <div className="relative">
                  <User className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                  <Input
                    id="login-username"
                    type="text"
                    autoComplete="username"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    placeholder={
                      tab === 'register' ? 'e.g. alex_exec' : 'Leave blank for admin password'
                    }
                    className="pl-9"
                  />
                </div>
              </div>

              {tab === 'register' && (
                <div>
                  <FieldLabel htmlFor="login-email" hint="Optional">
                    Email
                  </FieldLabel>
                  <div className="relative">
                    <Mail className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                    <Input
                      id="login-email"
                      type="email"
                      autoComplete="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="you@example.com"
                      className="pl-9"
                    />
                  </div>
                </div>
              )}

              <div>
                <FieldLabel
                  htmlFor="login-password"
                  hint={tab === 'register' ? 'Min 8 characters' : undefined}
                >
                  Password
                </FieldLabel>
                <div className="relative">
                  <Lock className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                  <Input
                    id="login-password"
                    type="password"
                    autoComplete={tab === 'register' ? 'new-password' : 'current-password'}
                    autoFocus={!allowRegistration}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder={tab === 'register' ? 'Create a strong password' : 'Enter password'}
                    className="pl-9"
                  />
                </div>
              </div>

              {error && (
                <div
                  role="alert"
                  className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-2.5 text-xs text-rose-700"
                >
                  <ShieldAlert className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  <span>{error}</span>
                </div>
              )}

              <Button
                type="submit"
                className="w-full rounded-full bg-gblue hover:bg-accent-hover text-white"
                loading={submitting}
              >
                {tab === 'register' ? 'Create Account & Sign In' : 'Sign In'}
              </Button>
            </form>
          </CardContent>
        </Card>

        {status && !status.is_localhost && (
          <p className="mt-4 text-center text-[11px] text-[#5F6368]">
            Connected over a non-localhost hostname. Session cookies use HttpOnly + SameSite=Lax.
          </p>
        )}
      </div>
    </div>
  );
}
