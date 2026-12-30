import { useState } from 'react';
import { Gauge, Save } from 'lucide-react';
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '../ui/Card';
import { Button } from '../ui/Button';
import { FieldLabel, Input, Switch, Textarea } from '../ui/Input';
import { useToast } from '../../hooks/useToast';
import { api } from '../../lib/apiClient';
import type { AppSettings } from '../../types/api';

interface OutreachLimitsTabProps {
  settings: AppSettings;
  onSaved: () => Promise<void>;
}

export function OutreachLimitsTab({ settings, onSaved }: OutreachLimitsTabProps) {
  const { toast } = useToast();
  const [outreach, setOutreach] = useState(settings.outreach);
  const [keywordsText, setKeywordsText] = useState(
    (settings.outreach.auto_opt_out_keywords || []).join(', ')
  );
  const [saving, setSaving] = useState(false);

  const handleSave = async () => {
    setSaving(true);
    try {
      await api.put('/settings', {
        settings: {
          daily_send_limit: Math.max(1, Number(outreach.daily_gmail_cap) || 100),
          gmail_daily_warn_threshold: Math.max(
            1,
            Number(outreach.gmail_safe_warning_threshold) || 40
          ),
          dedup_enabled: Boolean(outreach.deduplicate_email || outreach.deduplicate_phone),
        },
      });
      toast('Outreach limits saved', { variant: 'success' });
      await onSaved();
    } catch (err) {
      toast('Failed to save limits', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setSaving(false);
    }
  };

  return (
    <Card>
      <CardHeader className="flex-wrap">
        <div>
          <CardTitle className="flex items-center gap-2">
            <Gauge className="h-4 w-4 text-sky-600" /> Outreach Limits, Dedup & Opt-Out Keywords
          </CardTitle>
          <CardDescription>
            Relaxed configurable defaults with non-blocking Gmail-safe rate warnings.
          </CardDescription>
        </div>
        <Button size="sm" loading={saving} onClick={() => void handleSave()}>
          <Save className="h-3.5 w-3.5" /> Save Limits
        </Button>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <FieldLabel>Daily Gmail Cap</FieldLabel>
            <Input
              type="number"
              min={1}
              value={outreach.daily_gmail_cap}
              onChange={(e) =>
                setOutreach({ ...outreach, daily_gmail_cap: Number(e.target.value) })
              }
            />
          </div>
          <div>
            <FieldLabel>Gmail-Safe Warning Threshold</FieldLabel>
            <Input
              type="number"
              min={1}
              value={outreach.gmail_safe_warning_threshold}
              onChange={(e) =>
                setOutreach({
                  ...outreach,
                  gmail_safe_warning_threshold: Number(e.target.value),
                })
              }
            />
          </div>
          <div>
            <FieldLabel>Min Delay (sec)</FieldLabel>
            <Input
              type="number"
              min={0}
              value={outreach.min_delay_seconds}
              onChange={(e) =>
                setOutreach({ ...outreach, min_delay_seconds: Number(e.target.value) })
              }
            />
          </div>
          <div>
            <FieldLabel>Max Delay (sec)</FieldLabel>
            <Input
              type="number"
              min={0}
              value={outreach.max_delay_seconds}
              onChange={(e) =>
                setOutreach({ ...outreach, max_delay_seconds: Number(e.target.value) })
              }
            />
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <FieldLabel>Working Hours Start</FieldLabel>
            <Input
              type="time"
              value={outreach.working_hours_start || '09:00'}
              onChange={(e) =>
                setOutreach({ ...outreach, working_hours_start: e.target.value })
              }
            />
          </div>
          <div>
            <FieldLabel>Working Hours End</FieldLabel>
            <Input
              type="time"
              value={outreach.working_hours_end || '20:00'}
              onChange={(e) =>
                setOutreach({ ...outreach, working_hours_end: e.target.value })
              }
            />
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3 border-t border-slate-100 pt-4 sm:grid-cols-2">
          <Switch
            checked={outreach.deduplicate_email}
            onChange={(v) => setOutreach({ ...outreach, deduplicate_email: v })}
            label="Deduplicate by email"
          />
          <Switch
            checked={outreach.deduplicate_phone}
            onChange={(v) => setOutreach({ ...outreach, deduplicate_phone: v })}
            label="Deduplicate by phone number"
          />
        </div>

        <div className="border-t border-slate-100 pt-4">
          <FieldLabel hint="Comma-separated, case-insensitive">
            Auto Opt-Out Keywords
          </FieldLabel>
          <Textarea
            rows={2}
            value={keywordsText}
            onChange={(e) => setKeywordsText(e.target.value)}
            placeholder="stop, unsubscribe, not interested, remove me, do not contact"
          />
        </div>
      </CardContent>
    </Card>
  );
}
