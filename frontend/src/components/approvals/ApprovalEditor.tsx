import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Copy,
  ExternalLink,
  Save,
  XCircle,
  Ban,
} from 'lucide-react';
import { Button } from '../ui/Button';
import { Badge } from '../ui/Badge';
import { Dialog } from '../ui/Dialog';
import { FieldLabel, Input, Textarea } from '../ui/Input';
import { useToast } from '../../hooks/useToast';
import {
  buildWaMeUrl,
  CHANNEL_META,
  copyTextToClipboard,
  formatSocialDmDraft,
  openExternalAiHandoff,
} from '../../lib/channels';
import { formatCurrency, formatPercent } from '../../lib/format';
import type { ApprovalItem } from '../../types/api';

interface ApprovalEditorProps {
  item: ApprovalItem;
  busy: boolean;
  onApprove: (id: string) => Promise<void>;
  onEditApprove: (id: string, subject: string, body: string) => Promise<void>;
  onReject: (id: string, reason: string) => Promise<void>;
}

export function ApprovalEditor({
  item,
  busy,
  onApprove,
  onEditApprove,
  onReject,
}: ApprovalEditorProps) {
  const { toast } = useToast();
  const [subject, setSubject] = useState(item.subject || '');
  const [body, setBody] = useState(item.body || '');
  const [rejectOpen, setRejectOpen] = useState(false);
  const [rejectReason, setRejectReason] = useState('');
  const [confirmFloor, setConfirmFloor] = useState(false);

  useEffect(() => {
    setSubject(item.subject || '');
    setBody(item.body || '');
    setRejectReason('');
  }, [item.id, item.subject, item.body]);

  const isDirty = subject !== (item.subject || '') || body !== (item.body || '');
  const ch = CHANNEL_META[item.channel] ?? CHANNEL_META.gmail;
  const wameUrl = item.wame_url || buildWaMeUrl(item.lead_phone, body);
  const showGuardrails =
    item.target_price !== null && item.target_price !== undefined;

  const handlePrimaryApprove = async () => {
    if (item.below_floor_warning) {
      setConfirmFloor(true);
      return;
    }
    if (isDirty) {
      await onEditApprove(item.id, subject, body);
    } else {
      await onApprove(item.id);
    }
  };

  return (
    <>
      <div className="flex flex-col rounded-xl border border-slate-200 bg-white shadow-card">
        {/* Header */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-5 py-4">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">{item.lead_name}</h3>
            <p className="text-xs text-slate-500">
              {item.lead_email || item.lead_phone || 'No contact info'} •{' '}
              <span className="capitalize">{item.category.replace(/_/g, ' ')}</span>
            </p>
          </div>
          <div className="flex items-center gap-2">
            <span className={`inline-flex rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${ch.badgeClass}`}>
              {ch.label}
            </span>
            <Badge variant={item.status === 'pending' ? 'warning' : item.status === 'rejected' ? 'danger' : 'success'}>
              {item.status}
            </Badge>
          </div>
        </div>

        <div className="space-y-4 p-5">
          {item.is_opted_out && (
            <div className="flex items-start gap-2 rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
              <Ban className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
              <span>
                This lead is marked <strong>DNC / Opted Out</strong>. Avoid sending unsolicited
                follow-ups unless the lead explicitly asked to reconnect.
              </span>
            </div>
          )}

          {/* Playbook Guardrail Strip */}
          {showGuardrails && (
            <div
              className={`rounded-xl border p-3.5 text-xs ${
                item.below_floor_warning
                  ? 'border-rose-200 bg-rose-50 text-rose-900'
                  : item.discount_exceeds_max_warning
                  ? 'border-amber-200 bg-amber-50 text-amber-900'
                  : 'border-emerald-200 bg-emerald-50 text-emerald-900'
              }`}
            >
              <div className="flex items-center gap-1.5 font-semibold mb-2">
                <AlertTriangle className="h-3.5 w-3.5" />
                {item.below_floor_warning
                  ? 'Guardrail Alert: Proposed price is BELOW FLOOR'
                  : item.discount_exceeds_max_warning
                  ? 'Guardrail Warning: Discount exceeds playbook maximum'
                  : 'Playbook Pricing Guardrails OK'}
              </div>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-5 tabular-nums">
                <div>
                  <span className="block text-[10px] uppercase opacity-70">Target</span>
                  <strong>{formatCurrency(item.target_price || 0, item.currency)}</strong>
                </div>
                <div>
                  <span className="block text-[10px] uppercase opacity-70">Floor</span>
                  <strong>{formatCurrency(item.floor_price || 0, item.currency)}</strong>
                </div>
                <div>
                  <span className="block text-[10px] uppercase opacity-70">Max Disc.</span>
                  <strong>{formatPercent(item.max_discount_pct || 0, 0)}</strong>
                </div>
                <div>
                  <span className="block text-[10px] uppercase opacity-70">Proposed</span>
                  <strong>
                    {item.proposed_price != null
                      ? formatCurrency(item.proposed_price, item.currency)
                      : '—'}
                  </strong>
                </div>
                <div>
                  <span className="block text-[10px] uppercase opacity-70">Disc. %</span>
                  <strong>
                    {item.computed_discount_pct != null
                      ? formatPercent(item.computed_discount_pct, 1)
                      : '—'}
                  </strong>
                </div>
              </div>
            </div>
          )}

          {/* Inbound Trigger Quote */}
          {item.trigger_message && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
              <p className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                Inbound Trigger Message
              </p>
              <p className="italic text-slate-700 leading-relaxed">“{item.trigger_message}”</p>
            </div>
          )}

          {/* Subject (for email) */}
          {item.channel === 'gmail' && (
            <div>
              <FieldLabel htmlFor="approval-subject">Subject</FieldLabel>
              <Input
                id="approval-subject"
                value={subject}
                onChange={(e) => setSubject(e.target.value)}
                placeholder="Email subject line"
              />
            </div>
          )}

          {/* Message Body */}
          <div>
            <FieldLabel
              htmlFor="approval-body"
              hint={`${body.length} chars`}
            >
              Message Draft
            </FieldLabel>
            <Textarea
              id="approval-body"
              rows={9}
              value={body}
              onChange={(e) => setBody(e.target.value)}
              className="leading-relaxed"
            />
          </div>

          {/* Manual Send Helpers */}
          <div className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-100 bg-slate-50 p-3">
            <span className="text-[11px] font-semibold text-slate-500 mr-1">
              Copy & Manual Send:
            </span>
            {wameUrl && (
              <a
                href={wameUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex h-7 items-center justify-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-700 shadow-sm transition-colors hover:bg-slate-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500/40"
              >
                <ExternalLink className="h-3 w-3 text-emerald-600" /> Open wa.me
              </a>
            )}
            <Button
              size="xs"
              variant="outline"
              onClick={async () => {
                await copyTextToClipboard(body);
                toast('WhatsApp / message text copied', { variant: 'success' });
              }}
            >
              <Copy className="h-3 w-3" /> Copy Text
            </Button>
            <Button
              size="xs"
              variant="outline"
              onClick={async () => {
                await copyTextToClipboard(formatSocialDmDraft('linkedin', item.lead_name, body));
                toast('LinkedIn DM draft copied', { variant: 'success' });
              }}
            >
              Copy LinkedIn DM
            </Button>
            <Button
              size="xs"
              variant="outline"
              onClick={async () => {
                await openExternalAiHandoff('chatgpt', item.handoff_prompt || body);
                toast('Copied & opening ChatGPT', { variant: 'info' });
              }}
            >
              ChatGPT
            </Button>
            <Button
              size="xs"
              variant="outline"
              onClick={async () => {
                await openExternalAiHandoff('gemini', item.handoff_prompt || body);
                toast('Copied & opening Gemini', { variant: 'info' });
              }}
            >
              Gemini
            </Button>
          </div>
        </div>

        {/* Action Bar */}
        {item.status === 'pending' && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 bg-slate-50/60 px-5 py-3.5 rounded-b-xl">
            <Button
              size="sm"
              variant="outline"
              className="text-rose-600 border-rose-200 hover:bg-rose-50"
              disabled={busy}
              onClick={() => setRejectOpen(true)}
            >
              <XCircle className="h-3.5 w-3.5" /> Reject
            </Button>

            <div className="flex flex-wrap items-center gap-2">
              {isDirty && (
                <Button
                  size="sm"
                  variant="outline"
                  loading={busy}
                  onClick={() => void onEditApprove(item.id, subject, body)}
                >
                  <Save className="h-3.5 w-3.5" /> Save Edit & Approve
                </Button>
              )}
              <Button
                size="sm"
                variant="success"
                loading={busy}
                onClick={() => void handlePrimaryApprove()}
              >
                <CheckCircle2 className="h-3.5 w-3.5" /> Approve & Send
              </Button>
            </div>
          </div>
        )}
      </div>

      {/* Reject Reason Dialog */}
      <Dialog
        open={rejectOpen}
        onClose={() => setRejectOpen(false)}
        title="Reject Approval Draft"
        description="Optionally add a reason so you can audit why this draft was rejected."
        size="sm"
        footer={
          <>
            <Button variant="outline" size="sm" onClick={() => setRejectOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              size="sm"
              loading={busy}
              onClick={async () => {
                await onReject(item.id, rejectReason.trim());
                setRejectOpen(false);
              }}
            >
              Confirm Reject
            </Button>
          </>
        }
      >
        <Textarea
          rows={3}
          placeholder="e.g. Discount too aggressive, wrong service angle..."
          value={rejectReason}
          onChange={(e) => setRejectReason(e.target.value)}
        />
      </Dialog>

      {/* Below-floor confirmation */}
      <Dialog
        open={confirmFloor}
        onClose={() => setConfirmFloor(false)}
        title="Confirm Below-Floor Price"
        description="This proposal is below your configured playbook floor price."
        size="sm"
        footer={
          <>
            <Button variant="outline" size="sm" onClick={() => setConfirmFloor(false)}>
              Go Back
            </Button>
            <Button
              variant="danger"
              size="sm"
              loading={busy}
              onClick={async () => {
                setConfirmFloor(false);
                if (isDirty) {
                  await onEditApprove(item.id, subject, body);
                } else {
                  await onApprove(item.id);
                }
              }}
            >
              Approve Anyway
            </Button>
          </>
        }
      >
        <p className="text-xs text-slate-600 leading-relaxed">
          Proposed price:{' '}
          <strong>{formatCurrency(item.proposed_price || 0, item.currency)}</strong> vs floor price:{' '}
          <strong>{formatCurrency(item.floor_price || 0, item.currency)}</strong>. Proceed only if
          you intentionally want to approve this exception.
        </p>
      </Dialog>
    </>
  );
}
