import { useState } from 'react';
import { CheckCircle2, Mail, RefreshCw, Save, ExternalLink } from 'lucide-react';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '../ui/Card';
import { Button } from '../ui/Button';
import { Badge } from '../ui/Badge';
import { FieldLabel, Input, Select } from '../ui/Input';
import { useToast } from '../../hooks/useToast';
import { api } from '../../lib/apiClient';
import type { AppSettings } from '../../types/api';

interface GmailTabProps {
  settings: AppSettings;
  onSaved: () => Promise<void>;
}

export function GmailTab({ settings, onSaved }: GmailTabProps) {
  const { toast } = useToast();
  const [gmail, setGmail] = useState(settings.gmail);
  const [appPassword, setAppPassword] = useState('');
  const [oauthClientSecret, setOauthClientSecret] = useState('');
  const [busy, setBusy] = useState<string | null>(null);

  const handleSave = async () => {
    setBusy('save');
    try {
      const secretsPatch: Record<string, string> = {};
      if (gmail.email.trim()) secretsPatch.gmail_address = gmail.email.trim();
      if (gmail.oauth_client_id?.trim()) secretsPatch.gmail_oauth_client_id = gmail.oauth_client_id.trim();
      if (appPassword) secretsPatch.gmail_app_password = appPassword;
      if (oauthClientSecret) secretsPatch.gmail_oauth_client_secret = oauthClientSecret;
      if (Object.keys(secretsPatch).length > 0) {
        await api.put('/settings/secrets', { secrets: secretsPatch });
        setAppPassword('');
        setOauthClientSecret('');
      }
      toast('Gmail settings saved (secrets encrypted at rest)', { variant: 'success' });
      await onSaved();
    } catch (err) {
      toast('Failed to save Gmail settings', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setBusy(null);
    }
  };

  const handleTest = async () => {
    setBusy('test');
    try {
      await api.post('/channels/gmail/test', {});
      toast('Gmail connection verified', { variant: 'success' });
    } catch (err) {
      toast('Gmail test failed', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setBusy(null);
    }
  };

  const handlePoll = async () => {
    setBusy('poll');
    try {
      const res = await api.post<{ new_replies?: number }>('/channels/gmail/poll-now', {});
      toast(`Inbox polled (${res.new_replies ?? 0} new replies)`, { variant: 'success' });
    } catch (err) {
      toast('Poll failed', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setBusy(null);
    }
  };

  const handleOAuthStart = async () => {
    setBusy('oauth');
    try {
      const res = await api.get<{ auth_url?: string }>('/channels/gmail/oauth/start');
      if (res.auth_url) {
        window.open(res.auth_url, '_blank', 'noopener,noreferrer');
        toast('Opened Google OAuth consent screen', { variant: 'info' });
      }
    } catch (err) {
      toast('Could not start OAuth flow', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader className="flex-wrap">
          <div>
            <CardTitle className="flex items-center gap-2">
              <Mail className="h-4 w-4 text-rose-600" /> Gmail Channel Configuration
            </CardTitle>
            <CardDescription>
              Active v1 channel: use a free Google App Password (SMTP/IMAP) or optional OAuth 2.0.
            </CardDescription>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="outline" loading={busy === 'test'} onClick={() => void handleTest()}>
              Test
            </Button>
            <Button size="sm" variant="outline" loading={busy === 'poll'} onClick={() => void handlePoll()}>
              <RefreshCw className="h-3.5 w-3.5" /> Poll Now
            </Button>
            <Button size="sm" loading={busy === 'save'} onClick={() => void handleSave()}>
              <Save className="h-3.5 w-3.5" /> Save
            </Button>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <FieldLabel>Auth Mode</FieldLabel>
              <Select
                value={gmail.mode}
                onChange={(e) => setGmail({ ...gmail, mode: e.target.value as 'smtp_imap' | 'oauth2' })}
              >
                <option value="smtp_imap">SMTP / IMAP App Password (Simplest)</option>
                <option value="oauth2">Gmail API OAuth 2.0 (Optional)</option>
              </Select>
            </div>
            <div>
              <FieldLabel>Gmail Address</FieldLabel>
              <Input
                type="email"
                value={gmail.email || ''}
                onChange={(e) => setGmail({ ...gmail, email: e.target.value })}
                placeholder="you@gmail.com"
              />
            </div>
          </div>

          {gmail.mode === 'smtp_imap' ? (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
              <div className="lg:col-span-2">
                <FieldLabel>SMTP Host</FieldLabel>
                <Input
                  value={gmail.smtp_host || 'smtp.gmail.com'}
                  onChange={(e) => setGmail({ ...gmail, smtp_host: e.target.value })}
                />
              </div>
              <div>
                <FieldLabel>SMTP Port</FieldLabel>
                <Input
                  type="number"
                  value={gmail.smtp_port ?? 465}
                  onChange={(e) => setGmail({ ...gmail, smtp_port: Number(e.target.value) })}
                />
              </div>
              <div>
                <FieldLabel>IMAP Host</FieldLabel>
                <Input
                  value={gmail.imap_host || 'imap.gmail.com'}
                  onChange={(e) => setGmail({ ...gmail, imap_host: e.target.value })}
                />
              </div>
              <div>
                <FieldLabel>IMAP Port</FieldLabel>
                <Input
                  type="number"
                  value={gmail.imap_port ?? 993}
                  onChange={(e) => setGmail({ ...gmail, imap_port: Number(e.target.value) })}
                />
              </div>
              <div className="sm:col-span-2 lg:col-span-5">
                <FieldLabel hint="Write-only, encrypted with Fernet">
                  App Password {gmail.has_app_password ? '(configured — leave blank to keep)' : ''}
                </FieldLabel>
                <Input
                  type="password"
                  value={appPassword}
                  onChange={(e) => setAppPassword(e.target.value)}
                  placeholder={gmail.has_app_password ? '••••••••••••••••' : '16-character Google App Password'}
                />
              </div>
            </div>
          ) : (
            <div className="space-y-4 rounded-lg border border-slate-200 bg-slate-50 p-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-semibold text-slate-900">Gmail API OAuth 2.0</span>
                  {gmail.oauth_connected ? (
                    <Badge variant="success">
                      <CheckCircle2 className="h-3 w-3" /> Connected
                    </Badge>
                  ) : (
                    <Badge variant="neutral">Not connected</Badge>
                  )}
                </div>
                <Button size="xs" variant="outline" loading={busy === 'oauth'} onClick={() => void handleOAuthStart()}>
                  <ExternalLink className="h-3 w-3" /> Start OAuth
                </Button>
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <FieldLabel>OAuth Client ID</FieldLabel>
                  <Input
                    value={gmail.oauth_client_id || ''}
                    onChange={(e) => setGmail({ ...gmail, oauth_client_id: e.target.value })}
                    placeholder="xxx.apps.googleusercontent.com"
                  />
                </div>
                <div>
                  <FieldLabel hint="Write-only">
                    OAuth Client Secret {gmail.has_oauth_client_secret ? '(configured)' : ''}
                  </FieldLabel>
                  <Input
                    type="password"
                    value={oauthClientSecret}
                    onChange={(e) => setOauthClientSecret(e.target.value)}
                    placeholder={gmail.has_oauth_client_secret ? '••••••••••••' : 'Paste client secret'}
                  />
                </div>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
