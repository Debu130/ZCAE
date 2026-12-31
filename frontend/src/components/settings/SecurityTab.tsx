import { useState, type FormEvent } from 'react';
import { AlertTriangle, Lock, LogOut, ShieldCheck, User } from 'lucide-react';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '../ui/Card';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { FieldLabel, Input } from '../ui/Input';
import { useAuth } from '../../hooks/useAuth';
import { useToast } from '../../hooks/useToast';
import { api } from '../../lib/apiClient';
import type { AppSettings } from '../../types/api';

interface SecurityTabProps {
  settings: AppSettings;
  onSaved: () => Promise<void>;
}

export function SecurityTab({ settings, onSaved }: SecurityTabProps) {
  const { status, refresh, logout } = useAuth();
  const { toast } = useToast();
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [busy, setBusy] = useState(false);

  const handleSetPassword = async (e: FormEvent) => {
    e.preventDefault();
    if (status?.password_enabled && !currentPassword) {
      toast('Enter your current password to make changes', { variant: 'warning' });
      return;
    }
    if (newPassword !== confirmPassword) {
      toast('Passwords do not match', { variant: 'warning' });
      return;
    }
    setBusy(true);
    try {
      await api.put('/auth/password', {
        current_password: status?.password_enabled ? currentPassword : undefined,
        new_password: newPassword || null,
        disable: !newPassword,
      });
      setCurrentPassword('');
      setNewPassword('');
      setConfirmPassword('');
      toast(
        newPassword
          ? 'Dashboard password updated & enabled'
          : 'Dashboard password disabled',
        { variant: 'success' }
      );
      await refresh();
      await onSaved();
    } catch (err) {
      toast('Failed to update password', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      {status?.user && (
        <Card>
          <CardHeader>
            <div className="flex items-center gap-3">
              <div className="flex h-9 w-9 items-center justify-center rounded-full bg-accent-subtle text-gblue">
                <User className="h-4 w-4" />
              </div>
              <div>
                <CardTitle className="text-sm">{status.user.username}</CardTitle>
                <CardDescription>
                  {status.user.email || `Role: ${status.user.role}`}
                </CardDescription>
              </div>
            </div>
            {status.password_enabled && (
              <Button size="sm" variant="outline" onClick={() => void logout()}>
                <LogOut className="h-3.5 w-3.5" /> Sign Out
              </Button>
            )}
          </CardHeader>
        </Card>
      )}

      {status && !status.is_localhost && !status.password_enabled && (
        <div className="flex items-start gap-2.5 rounded-xl border border-amber-300 bg-amber-50 p-4 text-xs text-amber-950">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
          <div>
            <p className="font-semibold">Non-localhost exposure detected</p>
            <p className="mt-0.5">
              Set a dashboard password below before exposing this app over a tunnel, LAN, or cloud
              URL.
            </p>
          </div>
        </div>
      )}

      <Card>
        <CardHeader>
          <div>
            <CardTitle className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-emerald-600" /> Encryption at Rest
            </CardTitle>
            <CardDescription>
              Saved AI keys, Gmail credentials, Telegram tokens, and sidecar tokens are encrypted
              with Fernet and never returned in plaintext.
            </CardDescription>
          </div>
          <Badge variant={settings.security.secrets_encrypted_at_rest ? 'success' : 'warning'}>
            {settings.security.secrets_encrypted_at_rest ? 'Fernet Encrypted' : 'Check Key'}
          </Badge>
        </CardHeader>
      </Card>

      <Card>
        <CardHeader>
          <div>
            <CardTitle className="flex items-center gap-2">
              <Lock className="h-4 w-4 text-indigo-600" /> Optional Dashboard Password Lock
            </CardTitle>
            <CardDescription>
              Leave blank and save to disable the password lock for pure local-only use.
            </CardDescription>
          </div>
          <Badge variant={status?.password_enabled ? 'success' : 'neutral'}>
            {status?.password_enabled ? 'Enabled' : 'Disabled'}
          </Badge>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSetPassword} className="max-w-md space-y-3">
            {status?.password_enabled && (
              <div>
                <FieldLabel htmlFor="sec-cur-pw">Current Password</FieldLabel>
                <Input
                  id="sec-cur-pw"
                  type="password"
                  required
                  autoComplete="current-password"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  placeholder="Enter current password"
                />
              </div>
            )}
            <div>
              <FieldLabel htmlFor="sec-pw">New Password</FieldLabel>
              <Input
                id="sec-pw"
                type="password"
                autoComplete="new-password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="Enter strong password (or leave blank to disable)"
              />
            </div>
            <div>
              <FieldLabel htmlFor="sec-pw2">Confirm Password</FieldLabel>
              <Input
                id="sec-pw2"
                type="password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Re-enter password"
              />
            </div>
            <Button type="submit" size="sm" loading={busy}>
              Save Password Setting
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
