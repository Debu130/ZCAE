import { useState } from 'react';
import { Calendar, Sparkles, Send, FileText, Ban, ExternalLink } from 'lucide-react';
import { Button } from '../ui/Button';
import { FieldLabel, Input, Select, Textarea } from '../ui/Input';
import { Dialog } from '../ui/Dialog';
import { useToast } from '../../hooks/useToast';
import { buildWaMeUrl } from '../../lib/channels';
import type { ChannelType, Lead, ServiceCatalogItem } from '../../types/api';

interface ComposerProps {
  lead: Lead | null;
  services: ServiceCatalogItem[];
  bookingUrl: string;
  baileysConnected: boolean;
  busy: boolean;
  onDraftWithAi: (channel: ChannelType) => Promise<string | null>;
  onSend: (channel: ChannelType, subject: string, body: string) => Promise<void>;
  onToggleOptOut: () => Promise<void>;
}

export function Composer({
  lead,
  services,
  bookingUrl,
  baileysConnected,
  busy,
  onDraftWithAi,
  onSend,
  onToggleOptOut,
}: ComposerProps) {
  const { toast } = useToast();
  const [channel, setChannel] = useState<ChannelType>('gmail');
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');
  const [scriptOpen, setScriptOpen] = useState(false);

  const allScripts = services.flatMap((srv) =>
    (srv.objection_scripts || []).map((sc) => ({
      id: `${srv.id}-${sc.id}`,
      serviceName: srv.name,
      objection: sc.objection,
      response: sc.response,
    }))
  );

  const handleAiDraft = async () => {
    const draft = await onDraftWithAi(channel);
    if (draft) {
      setBody(draft);
      toast('AI draft inserted', { variant: 'success' });
    }
  };

  const handleSend = async () => {
    if (!body.trim()) {
      toast('Message body cannot be empty', { variant: 'warning' });
      return;
    }
    await onSend(channel, subject.trim(), body.trim());
    setBody('');
    setSubject('');
  };

  const wameUrl = buildWaMeUrl(lead?.phone, body);

  return (
    <>
      <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50/70 p-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="w-48">
            <Select
              value={channel}
              onChange={(e) => setChannel(e.target.value as ChannelType)}
              className="h-8 text-xs"
            >
              <option value="gmail">Gmail</option>
              <option value="whatsapp_click">WhatsApp (wa.me)</option>
              <option value="whatsapp_baileys" disabled={!baileysConnected}>
                WhatsApp (Baileys){!baileysConnected ? ' — Offline' : ''}
              </option>
              <option value="linkedin_dm">LinkedIn DM</option>
              <option value="instagram_dm">Instagram DM</option>
              <option value="telegram_stub" disabled>Telegram (Phase 2)</option>
              <option value="sms_stub" disabled>Android SMS (Phase 2)</option>
            </Select>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            <Button
              size="xs"
              variant="outline"
              onClick={() => setScriptOpen(true)}
            >
              <FileText className="h-3 w-3" /> Script
            </Button>
            <Button
              size="xs"
              variant="outline"
              disabled={!bookingUrl}
              title={bookingUrl || 'Configure booking link in Settings → Alerts & Booking'}
              onClick={() => {
                if (!bookingUrl) return;
                setBody((prev) => `${prev}${prev ? '\n\n' : ''}Book a quick call: ${bookingUrl}`);
              }}
            >
              <Calendar className="h-3 w-3" /> Booking Link
            </Button>
            <Button
              size="xs"
              variant="outline"
              loading={busy}
              onClick={() => void handleAiDraft()}
            >
              <Sparkles className="h-3 w-3 text-indigo-600" /> Draft with AI
            </Button>
            {lead && (
              <Button
                size="xs"
                variant="outline"
                onClick={() => void onToggleOptOut()}
                className="text-rose-600 border-rose-200 hover:bg-rose-50"
              >
                <Ban className="h-3 w-3" />
                {lead.is_opted_out ? 'Clear DNC' : 'Opt-Out'}
              </Button>
            )}
          </div>
        </div>

        {channel === 'gmail' && (
          <Input
            placeholder="Email subject..."
            value={subject}
            onChange={(e) => setSubject(e.target.value)}
            className="h-8 text-xs"
          />
        )}

        <Textarea
          rows={3}
          placeholder="Type your reply or use Draft with AI..."
          value={body}
          onChange={(e) => setBody(e.target.value)}
          className="text-xs bg-white"
        />

        <div className="flex flex-wrap items-center justify-end gap-2">
          {channel === 'whatsapp_click' && wameUrl && (
            <a
              href={wameUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex h-8 items-center justify-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 shadow-sm transition-colors hover:bg-slate-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500/40"
            >
              <ExternalLink className="h-3.5 w-3.5 text-emerald-600" /> Open wa.me
            </a>
          )}
          <Button
            size="sm"
            loading={busy}
            disabled={lead?.is_opted_out}
            title={lead?.is_opted_out ? 'Lead has opted out (DNC)' : undefined}
            onClick={() => void handleSend()}
          >
            <Send className="h-3.5 w-3.5" />
            {channel === 'whatsapp_click' || channel === 'linkedin_dm' || channel === 'instagram_dm'
              ? 'Save Draft'
              : 'Send'}
          </Button>
        </div>
      </div>

      <Dialog
        open={scriptOpen}
        onClose={() => setScriptOpen(false)}
        title="Insert Playbook Script"
        description="Pick an objection or FAQ script from your Service Catalog."
        size="md"
      >
        {allScripts.length === 0 ? (
          <p className="text-xs text-slate-500">
            No objection scripts configured yet. Add them in <strong>Services & Playbook</strong>.
          </p>
        ) : (
          <div className="space-y-2 max-h-[360px] overflow-y-auto">
            {allScripts.map((sc) => (
              <button
                key={sc.id}
                type="button"
                onClick={() => {
                  setBody((prev) => `${prev}${prev ? '\n\n' : ''}${sc.response}`);
                  setScriptOpen(false);
                }}
                className="w-full rounded-lg border border-slate-200 bg-white p-3 text-left text-xs hover:border-indigo-300 hover:bg-indigo-50/40"
              >
                <FieldLabel>{sc.serviceName}</FieldLabel>
                <p className="font-medium text-slate-900">“{sc.objection}”</p>
                <p className="mt-1 text-slate-600 line-clamp-2">{sc.response}</p>
              </button>
            ))}
          </div>
        )}
      </Dialog>
    </>
  );
}
