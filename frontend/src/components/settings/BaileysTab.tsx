import { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, Power, RefreshCw, Save, Smartphone } from 'lucide-react';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '../ui/Card';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { FieldLabel, Input, Switch } from '../ui/Input';
import { useToast } from '../../hooks/useToast';
import { api } from '../../lib/apiClient';
import { adaptSidecarStatusFromApi } from '../../lib/adapters';
import type { AppSettings, SidecarStatus } from '../../types/api';

interface BaileysTabProps {
  settings: AppSettings;
  onSaved: () => Promise<void>;
}

export function BaileysTab({ settings, onSaved }: BaileysTabProps) {
  const { toast } = useToast();
  const [cfg, setCfg] = useState(settings.baileys);
  const [token, setToken] = useState('');
  const [status, setStatus] = useState<SidecarStatus | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const loadStatus = useCallback(async () => {
    try {
      const data = await api.get<unknown>('/channels/baileys/status');
      setStatus(adaptSidecarStatusFromApi(data));
    } catch {
      setStatus(null);
    }
  }, []);

  useEffect(() => {
    void loadStatus();
  }, [loadStatus]);

  const handleSave = async () => {
    setBusy('save');
    try {
      await api.put('/settings', {
        settings: {
          baileys_enabled: cfg.enabled,
          baileys_hourly_limit: Number(cfg.per_hour_cap) || 15,
          baileys_daily_limit: Number(cfg.daily_cap) || 60,
        },
      });
      if (token) {
        await api.put('/settings/secrets', { secrets: { wa_sidecar_token: token } });
        setToken('');
      }
      toast('Baileys sidecar settings saved', { variant: 'success' });
      await onSaved();
      await loadStatus();
    } catch (err) {
      toast('Failed to save Baileys settings', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setBusy(null);
    }
  };

  const handleConnect = async () => {
    setBusy('connect');
    try {
      await api.post('/channels/baileys/connect', {});
      toast('Connect request sent to sidecar', { variant: 'info' });
      await loadStatus();
    } catch (err) {
      toast('Connect failed', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setBusy(null);
    }
  };

  const handleDisconnect = async () => {
    setBusy('disconnect');
    try {
      await api.post('/channels/baileys/disconnect', {});
      toast('Sidecar disconnected', { variant: 'info' });
      await loadStatus();
    } catch (err) {
      toast('Disconnect failed', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="space-y-4">
      {/* Unofficial WhatsApp Risk Disclaimer */}
      <div className="flex items-start gap-3 rounded-xl border border-amber-300 bg-amber-50 p-4 text-xs text-amber-950">
        <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" />
        <div>
          <p className="font-semibold">Unofficial WhatsApp Web Bridge — Account Ban Risk</p>
          <p className="mt-1 leading-relaxed">
            The optional Node.js Baileys sidecar is <strong>disabled by default</strong>. Automated
            messaging over WhatsApp Web violates WhatsApp&apos;s terms and carries risk of temporary or
            permanent number restriction. Keep <strong>wa.me click-to-chat</strong> as your
            zero-risk default, and use strict rate limits if you explicitly opt in.
          </p>
        </div>
      </div>

      <Card>
        <CardHeader className="flex-wrap">
          <div>
            <CardTitle className="flex items-center gap-2">
              <Smartphone className="h-4 w-4 text-teal-600" /> Baileys Sidecar Bridge
            </CardTitle>
            <CardDescription>
              Bound locally to <code className="font-mono">http://127.0.0.1:3001</code> with{' '}
              <code className="font-mono">X-Sidecar-Token</code> auth.
            </CardDescription>
          </div>
          <div className="flex items-center gap-2">
            <Badge
              variant={
                status?.state === 'connected'
                  ? 'success'
                  : status?.state === 'qr_ready'
                  ? 'warning'
                  : 'neutral'
              }
            >
              {status?.state || 'offline'}
            </Badge>
            <Button size="sm" variant="ghost" onClick={() => void loadStatus()}>
              <RefreshCw className="h-3.5 w-3.5" />
            </Button>
            <Button size="sm" loading={busy === 'save'} onClick={() => void handleSave()}>
              <Save className="h-3.5 w-3.5" /> Save
            </Button>
          </div>
        </CardHeader>
        <CardContent className="space-y-5">
          <Switch
            checked={cfg.enabled}
            onChange={(val) => setCfg({ ...cfg, enabled: val })}
            label="Enable Baileys Sidecar (Opt-In, OFF by default)"
            description="Only enable after reading the disclaimer and starting sidecar-whatsapp."
          />

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <FieldLabel>Sidecar URL</FieldLabel>
              <Input
                value={cfg.base_url || 'http://127.0.0.1:3001'}
                onChange={(e) => setCfg({ ...cfg, base_url: e.target.value })}
              />
            </div>
            <div>
              <FieldLabel hint="Write-only, sent as X-Sidecar-Token">
                Shared Token {cfg.has_sidecar_token ? '(configured)' : ''}
              </FieldLabel>
              <Input
                type="password"
                value={token}
                onChange={(e) => setToken(e.target.value)}
                placeholder={cfg.has_sidecar_token ? '••••••••••••' : 'Match WA_SIDECAR_TOKEN'}
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            <div>
              <FieldLabel>Per Min</FieldLabel>
              <Input
                type="number"
                min={1}
                value={cfg.per_minute_cap}
                onChange={(e) => setCfg({ ...cfg, per_minute_cap: Number(e.target.value) })}
              />
            </div>
            <div>
              <FieldLabel>Per Hour</FieldLabel>
              <Input
                type="number"
                min={1}
                value={cfg.per_hour_cap}
                onChange={(e) => setCfg({ ...cfg, per_hour_cap: Number(e.target.value) })}
              />
            </div>
            <div>
              <FieldLabel>Per Day</FieldLabel>
              <Input
                type="number"
                min={1}
                value={cfg.daily_cap}
                onChange={(e) => setCfg({ ...cfg, daily_cap: Number(e.target.value) })}
              />
            </div>
            <div>
              <FieldLabel>Jitter Min (ms)</FieldLabel>
              <Input
                type="number"
                min={0}
                value={cfg.jitter_min_ms}
                onChange={(e) => setCfg({ ...cfg, jitter_min_ms: Number(e.target.value) })}
              />
            </div>
            <div>
              <FieldLabel>Jitter Max (ms)</FieldLabel>
              <Input
                type="number"
                min={0}
                value={cfg.jitter_max_ms}
                onChange={(e) => setCfg({ ...cfg, jitter_max_ms: Number(e.target.value) })}
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 border-t border-slate-100 pt-4">
            <Button
              size="sm"
              disabled={!cfg.enabled}
              loading={busy === 'connect'}
              onClick={() => void handleConnect()}
            >
              <Power className="h-3.5 w-3.5" /> Connect
            </Button>
            <Button
              size="sm"
              variant="outline"
              loading={busy === 'disconnect'}
              onClick={() => void handleDisconnect()}
            >
              Disconnect
            </Button>
            {status?.paired_phone && (
              <span className="ml-2 text-xs text-slate-600 tabular-nums">
                Paired: <strong>{status.paired_phone}</strong>{' '}
                {status.paired_name ? `(${status.paired_name})` : ''}
              </span>
            )}
          </div>

          {status?.qr_available && status.qr_data_url && (
            <div className="flex flex-col items-center rounded-xl border border-slate-200 bg-slate-50 p-4">
              <img
                src={status.qr_data_url}
                alt="WhatsApp Web pairing QR"
                className="h-52 w-52 rounded-lg border border-slate-200 bg-white p-2"
              />
              <p className="mt-2 text-xs text-slate-600">
                Scan in WhatsApp → Linked Devices to pair the sidecar.
              </p>
            </div>
          )}

          {status?.last_error && (
            <p className="text-xs text-rose-600">{status.last_error}</p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
