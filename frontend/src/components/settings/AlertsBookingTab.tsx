import { useState } from 'react';
import { Bell, Calendar, Save, Send } from 'lucide-react';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '../ui/Card';
import { Button } from '../ui/Button';
import { FieldLabel, Input, Switch } from '../ui/Input';
import { useToast } from '../../hooks/useToast';
import { api } from '../../lib/apiClient';
import type { AppSettings } from '../../types/api';

interface AlertsBookingTabProps {
  settings: AppSettings;
  onSaved: () => Promise<void>;
}

export function AlertsBookingTab({ settings, onSaved }: AlertsBookingTabProps) {
  const { toast } = useToast();
  const [alerts, setAlerts] = useState(settings.alerts);
  const [booking, setBooking] = useState(settings.booking);
  const [botToken, setBotToken] = useState('');
  const [recipientsText, setRecipientsText] = useState(
    (settings.alerts.alert_email_recipients || []).join(', ')
  );
  const [busy, setBusy] = useState<string | null>(null);

  const handleSave = async () => {
    setBusy('save');
    try {
      await api.put('/settings', {
        settings: {
          alerts_telegram_enabled: alerts.telegram_enabled,
          alerts_email_enabled: alerts.email_enabled,
          alerts_email_to: recipientsText
            .split(',')
            .map((s) => s.trim())
            .filter(Boolean)
            .join(', '),
          booking_url: booking.booking_url || '',
        },
      });
      const secretsPatch: Record<string, string> = {};
      if (botToken) secretsPatch.telegram_bot_token = botToken;
      if (alerts.telegram_chat_id?.trim()) secretsPatch.telegram_chat_id = alerts.telegram_chat_id.trim();
      if (Object.keys(secretsPatch).length > 0) {
        await api.put('/settings/secrets', { secrets: secretsPatch });
        setBotToken('');
      }
      toast('Alerts & booking link saved', { variant: 'success' });
      await onSaved();
    } catch (err) {
      toast('Failed to save alerts', {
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
      await api.post('/settings/alerts/test', {});
      toast('Test alert sent', { variant: 'success' });
    } catch (err) {
      toast('Test alert failed', {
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
              <Bell className="h-4 w-4 text-indigo-600" /> Instant Free Alerts (Telegram & Email)
            </CardTitle>
            <CardDescription>Get notified when human approval or escalation is required.</CardDescription>
          </div>
          <div className="flex gap-2">
            <Button size="sm" variant="outline" loading={busy === 'test'} onClick={() => void handleTest()}>
              <Send className="h-3.5 w-3.5" /> Test Alert
            </Button>
            <Button size="sm" loading={busy === 'save'} onClick={() => void handleSave()}>
              <Save className="h-3.5 w-3.5" /> Save
            </Button>
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <Switch
            checked={alerts.telegram_enabled}
            onChange={(val) => setAlerts({ ...alerts, telegram_enabled: val })}
            label="Enable Telegram Bot Alerts"
          />
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <FieldLabel hint="Write-only">
                Telegram Bot Token {alerts.has_bot_token ? '(configured)' : ''}
              </FieldLabel>
              <Input
                type="password"
                value={botToken}
                onChange={(e) => setBotToken(e.target.value)}
                placeholder={alerts.has_bot_token ? '••••••••••••' : '123456:ABC-DEF...'}
              />
            </div>
            <div>
              <FieldLabel>Telegram Chat ID</FieldLabel>
              <Input
                value={alerts.telegram_chat_id || ''}
                onChange={(e) => setAlerts({ ...alerts, telegram_chat_id: e.target.value })}
                placeholder="e.g. 987654321"
              />
            </div>
          </div>

          <div className="border-t border-slate-100 pt-4 space-y-3">
            <Switch
              checked={alerts.email_enabled}
              onChange={(val) => setAlerts({ ...alerts, email_enabled: val })}
              label="Enable Email Alert Notifications"
            />
            <div>
              <FieldLabel hint="Comma-separated">Alert Email Recipients</FieldLabel>
              <Input
                value={recipientsText}
                onChange={(e) => setRecipientsText(e.target.value)}
                placeholder="you@gmail.com, cofounder@domain.com"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-2 border-t border-slate-100 pt-4 sm:grid-cols-2">
            <Switch
              checked={alerts.notify_on_new_approval}
              onChange={(v) => setAlerts({ ...alerts, notify_on_new_approval: v })}
              label="New approval queued"
            />
            <Switch
              checked={alerts.notify_on_escalation}
              onChange={(v) => setAlerts({ ...alerts, notify_on_escalation: v })}
              label="Escalated objection"
            />
            <Switch
              checked={alerts.notify_on_reply}
              onChange={(v) => setAlerts({ ...alerts, notify_on_reply: v })}
              label="New inbound reply"
            />
            <Switch
              checked={alerts.notify_on_rate_warning}
              onChange={(v) => setAlerts({ ...alerts, notify_on_rate_warning: v })}
              label="Rate warning threshold reached"
            />
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <div>
            <CardTitle className="flex items-center gap-2">
              <Calendar className="h-4 w-4 text-emerald-600" /> Free Meeting Booking Link
            </CardTitle>
            <CardDescription>
              Use Cal.com or Google Calendar Appointment Schedules (zero cost).
            </CardDescription>
          </div>
        </CardHeader>
        <CardContent className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div className="sm:col-span-2">
            <FieldLabel>Booking URL</FieldLabel>
            <Input
              type="url"
              value={booking.booking_url || ''}
              onChange={(e) => setBooking({ ...booking, booking_url: e.target.value })}
              placeholder="https://cal.com/yourname/intro-call"
            />
          </div>
          <div>
            <FieldLabel>Label</FieldLabel>
            <Input
              value={booking.provider_label || ''}
              onChange={(e) => setBooking({ ...booking, provider_label: e.target.value })}
              placeholder="Cal.com"
            />
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
