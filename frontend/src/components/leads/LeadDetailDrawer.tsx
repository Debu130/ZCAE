import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Globe,
  Sparkles,
  ExternalLink,
  Ban,
  MessageSquare,
  ShieldCheck,
  Check,
  Copy,
} from 'lucide-react';
import { Drawer } from '../ui/Drawer';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { FieldLabel, Input, Select } from '../ui/Input';
import { PromptHandoffModal } from './PromptHandoffModal';
import { useToast } from '../../hooks/useToast';
import { api } from '../../lib/apiClient';
import { adaptLeadFromApi, toBackendLeadStatus } from '../../lib/adapters';
import { formatRelativeTime, STAGE_LABELS } from '../../lib/format';
import { buildWaMeUrl } from '../../lib/channels';
import type { Currency, DealStage, Lead } from '../../types/api';

interface LeadDetailDrawerProps {
  lead: Lead | null;
  open: boolean;
  onClose: () => void;
  onUpdated: (lead: Lead) => void;
}

export function LeadDetailDrawer({ lead, open, onClose, onUpdated }: LeadDetailDrawerProps) {
  const navigate = useNavigate();
  const { toast } = useToast();
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [handoffOpen, setHandoffOpen] = useState(false);
  const [stage, setStage] = useState<DealStage>(lead?.stage || 'new');
  const [valueInput, setValueInput] = useState(String(lead?.estimated_value ?? 0));
  const [currency, setCurrency] = useState<Currency>(lead?.currency || 'INR');

  // Sync local edit fields when a different lead opens
  const [syncedId, setSyncedId] = useState<string | null>(null);
  if (lead && lead.id !== syncedId) {
    setSyncedId(lead.id);
    setStage(lead.stage);
    setValueInput(String(lead.estimated_value ?? 0));
    setCurrency(lead.currency || 'INR');
  }

  if (!lead) return null;

  const handleSaveDeal = async () => {
    setBusyAction('save');
    try {
      const numericValue = Number(valueInput);
      const validValue = Number.isFinite(numericValue) && numericValue >= 0 ? numericValue : 0;
      const updated = await api.patch<unknown>(`/leads/${encodeURIComponent(lead.id)}`, {
        status: toBackendLeadStatus(stage),
      });
      try {
        const dealsRes = await api.get<{ items?: Array<{ id: string }> }>('/deals', {
          lead_id: lead.id,
          limit: 1,
        });
        const existingDeal = dealsRes.items?.[0];
        if (existingDeal?.id) {
          await api.patch(`/deals/${encodeURIComponent(existingDeal.id)}`, {
            deal_value: validValue,
            currency,
          });
        } else if (validValue > 0) {
          await api.post('/deals', {
            lead_id: lead.id,
            deal_value: validValue,
            currency,
            stage: 'draft',
          });
        }
      } catch {
        // Standalone/older backends without deal PATCH still preserve lead status update
      }
      const adapted = adaptLeadFromApi(updated);
      onUpdated({ ...adapted, estimated_value: validValue, currency });
      toast('Lead & deal details saved', { variant: 'success' });
    } catch (err) {
      toast('Failed to update lead', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleEnrich = async () => {
    setBusyAction('enrich');
    try {
      const updated = await api.post<unknown>(`/leads/${encodeURIComponent(lead.id)}/enrich`, {});
      onUpdated(adaptLeadFromApi(updated));
      toast('Website enrichment completed', { variant: 'success' });
    } catch (err) {
      toast('Enrichment failed', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleStrategize = async () => {
    setBusyAction('strategize');
    try {
      await api.post(`/leads/${encodeURIComponent(lead.id)}/strategize`, {});
      const fresh = await api.get<unknown>(`/leads/${encodeURIComponent(lead.id)}`);
      onUpdated(adaptLeadFromApi(fresh));
      toast('Sales strategy regenerated', { variant: 'success' });
    } catch (err) {
      toast('Strategy generation failed — try Manual Handoff', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'warning',
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleOptOut = async () => {
    setBusyAction('optout');
    try {
      let updatedRaw: unknown;
      if (lead.is_opted_out) {
        updatedRaw = await api.patch<unknown>(`/leads/${encodeURIComponent(lead.id)}`, {
          do_not_contact: false,
          dnc_reason: null,
          status: 'replied',
        });
      } else {
        updatedRaw = await api.post<unknown>(`/leads/${encodeURIComponent(lead.id)}/opt-out`, {
          reason: 'Manually flagged via dashboard',
        });
      }
      const updated = adaptLeadFromApi(updatedRaw);
      onUpdated(updated);
      toast(
        updated.is_opted_out ? 'Lead marked DNC / Opted Out' : 'Opt-out flag cleared',
        { variant: 'info' }
      );
    } catch (err) {
      toast('Failed to toggle opt-out', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setBusyAction(null);
    }
  };

  const wameUrl = buildWaMeUrl(
    lead.phone,
    lead.strategy?.opening_hook || `Hi ${lead.contact_name || lead.business_name},`
  );

  return (
    <>
      <Drawer
        open={open}
        onClose={onClose}
        title={lead.business_name}
        subtitle={[lead.contact_name, lead.city, lead.country].filter(Boolean).join(' • ') || 'CRM Lead'}
        headerActions={
          <Button
            variant="outline"
            size="xs"
            onClick={() => navigate(`/leads/${encodeURIComponent(lead.id)}`)}
          >
            <ExternalLink className="h-3 w-3" />
            Full Page
          </Button>
        }
      >
        <div className="space-y-5">
          {/* Status flags */}
          <div className="flex flex-wrap items-center gap-2">
            {lead.is_opted_out && (
              <Badge variant="danger" size="md">
                <Ban className="h-3 w-3" /> DNC / Opted Out
              </Badge>
            )}
            {lead.is_duplicate && (
              <Badge variant="warning" size="md">
                <Copy className="h-3 w-3" /> Duplicate ({lead.duplicate_match_field || 'match'})
              </Badge>
            )}
            <Badge variant="neutral" size="md">
              Language: {(lead.preferred_language || 'en').toUpperCase()}
            </Badge>
            {lead.email && (
              <Badge variant="info" size="md">{lead.email}</Badge>
            )}
            {lead.phone && (
              <Badge variant="success" size="md">{lead.phone}</Badge>
            )}
          </div>

          {/* Quick Actions */}
          <div className="flex flex-wrap gap-2">
            <Button size="sm" onClick={() => setHandoffOpen(true)}>
              <Sparkles className="h-3.5 w-3.5" />
              Copy Prompt & Open in ChatGPT / Gemini
            </Button>
            <Button
              size="sm"
              variant="outline"
              loading={busyAction === 'strategize'}
              onClick={() => void handleStrategize()}
            >
              Regenerate Strategy
            </Button>
            <Button
              size="sm"
              variant="outline"
              loading={busyAction === 'enrich'}
              onClick={() => void handleEnrich()}
            >
              <Globe className="h-3.5 w-3.5" />
              {lead.enrichment ? 'Re-enrich' : 'Enrich Website'}
            </Button>
            <Button
              size="sm"
              variant="secondary"
              onClick={() => navigate(`/conversations?lead_id=${encodeURIComponent(lead.id)}`)}
            >
              <MessageSquare className="h-3.5 w-3.5" />
              Open Inbox
            </Button>
            {wameUrl && (
              <a
                href={wameUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex h-8 items-center justify-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 shadow-sm transition-colors hover:bg-slate-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500/40"
              >
                Open wa.me
              </a>
            )}
          </div>

          {/* Stage & Deal Value Editor */}
          <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 space-y-3">
            <h3 className="text-xs font-semibold text-slate-900">Deal Stage & Value</h3>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div>
                <FieldLabel htmlFor="drawer-stage">Stage</FieldLabel>
                <Select
                  id="drawer-stage"
                  value={stage}
                  onChange={(e) => setStage(e.target.value as DealStage)}
                >
                  {(Object.keys(STAGE_LABELS) as DealStage[]).map((st) => (
                    <option key={st} value={st}>
                      {STAGE_LABELS[st]}
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <FieldLabel htmlFor="drawer-val">Estimated Value</FieldLabel>
                <Input
                  id="drawer-val"
                  type="number"
                  min={0}
                  value={valueInput}
                  onChange={(e) => setValueInput(e.target.value)}
                />
              </div>
              <div>
                <FieldLabel htmlFor="drawer-cur">Currency</FieldLabel>
                <Select
                  id="drawer-cur"
                  value={currency}
                  onChange={(e) => setCurrency(e.target.value as Currency)}
                >
                  <option value="INR">INR (₹)</option>
                  <option value="USD">USD ($)</option>
                </Select>
              </div>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
              <Button
                size="xs"
                variant="outline"
                loading={busyAction === 'optout'}
                onClick={() => void handleOptOut()}
                className="text-rose-600 border-rose-200 hover:bg-rose-50"
              >
                <Ban className="h-3 w-3" />
                {lead.is_opted_out ? 'Clear Opt-Out' : 'Flag Opt-Out (DNC)'}
              </Button>
              <Button size="xs" loading={busyAction === 'save'} onClick={() => void handleSaveDeal()}>
                <Check className="h-3 w-3" />
                Save Changes
              </Button>
            </div>
          </div>

          {/* Enrichment Summary */}
          <div className="rounded-xl border border-slate-200 bg-white p-4 space-y-2.5">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold text-slate-900 flex items-center gap-1.5">
                <Globe className="h-3.5 w-3.5 text-sky-600" /> Website & Social Enrichment
              </h3>
              {lead.enrichment?.enriched_at && (
                <span className="text-[11px] text-slate-400">
                  {formatRelativeTime(lead.enrichment.enriched_at)}
                </span>
              )}
            </div>
            {lead.enrichment ? (
              <div className="space-y-2 text-xs text-slate-700">
                <div className="flex flex-wrap gap-1.5">
                  <Badge variant={lead.enrichment.website_reachable ? 'success' : 'neutral'}>
                    {lead.enrichment.website_reachable ? 'Website Reachable' : 'Unreachable / None'}
                  </Badge>
                  {lead.enrichment.has_ssl !== null && lead.enrichment.has_ssl !== undefined && (
                    <Badge variant={lead.enrichment.has_ssl ? 'success' : 'warning'}>
                      {lead.enrichment.has_ssl ? 'SSL Active' : 'No SSL'}
                    </Badge>
                  )}
                  {lead.enrichment.mobile_friendly_hint && (
                    <Badge variant="info">Mobile Hint OK</Badge>
                  )}
                </div>
                {lead.enrichment.summary && (
                  <p className="text-slate-600 leading-relaxed">{lead.enrichment.summary}</p>
                )}
                {lead.enrichment.detected_signals?.length > 0 && (
                  <div>
                    <p className="text-[11px] font-medium text-slate-500 mb-1">Pain-point cues:</p>
                    <ul className="list-disc pl-4 space-y-0.5 text-slate-600">
                      {lead.enrichment.detected_signals.map((sig, i) => (
                        <li key={i}>{sig}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            ) : (
              <p className="text-xs text-slate-500">
                Not enriched yet. Click <strong>Enrich Website</strong> to run an SSRF-safe public check.
              </p>
            )}
          </div>

          {/* Generated Strategy */}
          <div className="rounded-xl border border-slate-200 bg-white p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold text-slate-900 flex items-center gap-1.5">
                <ShieldCheck className="h-3.5 w-3.5 text-indigo-600" /> AI Sales Strategy
              </h3>
              {lead.strategy?.generated_by_provider && (
                <Badge variant="indigo">{lead.strategy.generated_by_provider}</Badge>
              )}
            </div>
            {lead.strategy ? (
              <div className="space-y-3 text-xs">
                <div className="flex flex-wrap gap-2">
                  <Badge variant="info">{lead.strategy.primary_service_name}</Badge>
                  <Badge variant="neutral">Angle: {lead.strategy.strategy_tag}</Badge>
                  <Badge variant="neutral">Lang: {lead.strategy.detected_language}</Badge>
                </div>
                <div>
                  <p className="text-[11px] font-medium text-slate-500 mb-1">Opening Hook</p>
                  <p className="rounded-lg bg-slate-50 p-2.5 text-slate-800 leading-relaxed">
                    {lead.strategy.opening_hook}
                  </p>
                </div>
                {lead.strategy.value_propositions?.length > 0 && (
                  <div>
                    <p className="text-[11px] font-medium text-slate-500 mb-1">Value Propositions</p>
                    <ul className="list-disc pl-4 space-y-1 text-slate-700">
                      {lead.strategy.value_propositions.map((vp, idx) => (
                        <li key={idx}>{vp}</li>
                      ))}
                    </ul>
                  </div>
                )}
                {lead.strategy.objection_plan?.length > 0 && (
                  <div>
                    <p className="text-[11px] font-medium text-slate-500 mb-1">Objection Counters</p>
                    <div className="space-y-1.5">
                      {lead.strategy.objection_plan.map((obj, idx) => (
                        <div key={idx} className="rounded-lg border border-slate-100 bg-slate-50 p-2">
                          <p className="font-medium text-slate-800">“{obj.objection}”</p>
                          <p className="mt-0.5 text-slate-600">{obj.response}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <p className="text-xs text-slate-500">
                No strategy generated yet. Click <strong>Regenerate Strategy</strong> or use{' '}
                <strong>Manual Handoff</strong>.
              </p>
            )}
          </div>
        </div>
      </Drawer>

      <PromptHandoffModal
        open={handoffOpen}
        onClose={() => setHandoffOpen(false)}
        leadId={lead.id}
        leadName={lead.business_name}
        onImported={async () => {
          try {
            const fresh = await api.get<unknown>(`/leads/${encodeURIComponent(lead.id)}`);
            onUpdated(adaptLeadFromApi(fresh));
          } catch {
            // ignore
          }
        }}
      />
    </>
  );
}
