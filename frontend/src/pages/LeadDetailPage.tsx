import { useCallback, useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Globe, Sparkles, MessageSquare, Ban, ShieldCheck } from 'lucide-react';
import { Card, CardContent, CardHeader, CardTitle } from '../components/ui/Card';
import { Badge } from '../components/ui/Badge';
import { Button } from '../components/ui/Button';
import { Skeleton } from '../components/ui/Skeleton';
import { EmptyState } from '../components/ui/EmptyState';
import { PromptHandoffModal } from '../components/leads/PromptHandoffModal';
import { useToast } from '../hooks/useToast';
import { api } from '../lib/apiClient';
import { adaptLeadFromApi } from '../lib/adapters';
import { formatCurrency, formatRelativeTime, STAGE_LABELS } from '../lib/format';
import type { Lead } from '../types/api';

export function LeadDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { toast } = useToast();
  const [lead, setLead] = useState<Lead | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [handoffOpen, setHandoffOpen] = useState(false);

  const load = useCallback(async () => {
    if (!id) return;
    setLoading(true);
    try {
      const data = await api.get<unknown>(`/leads/${encodeURIComponent(id)}`);
      setLead(adaptLeadFromApi(data));
    } catch {
      setLead(null);
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    void load();
  }, [load]);

  if (loading) {
    return <Skeleton className="h-96 w-full rounded-xl" />;
  }

  if (!lead) {
    return (
      <EmptyState
        title="Lead not found"
        description="This lead may have been deleted or the backend API is unreachable."
        action={
          <Button size="sm" variant="outline" onClick={() => navigate('/leads')}>
            <ArrowLeft className="h-3.5 w-3.5" /> Back to Leads
          </Button>
        }
      />
    );
  }

  const runAction = async (path: string, okMessage: string) => {
    setBusy(true);
    try {
      const res = await api.post<Record<string, unknown>>(path, {});
      if (path.endsWith('/strategize') || (res && 'deal' in res && !('business_name' in res))) {
        const fresh = await api.get<unknown>(`/leads/${encodeURIComponent(lead.id)}`);
        setLead(adaptLeadFromApi(fresh));
      } else {
        setLead(adaptLeadFromApi(res));
      }
      toast(okMessage, { variant: 'success' });
    } catch (err) {
      toast('Action failed', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Button variant="outline" size="sm" onClick={() => navigate('/leads')}>
            <ArrowLeft className="h-3.5 w-3.5" /> Leads
          </Button>
          <div>
            <h2 className="text-lg font-bold text-slate-900">{lead.business_name}</h2>
            <p className="text-xs text-slate-500">
              {[lead.contact_name, lead.email, lead.phone, lead.city].filter(Boolean).join(' • ')}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          <Button size="sm" onClick={() => setHandoffOpen(true)}>
            <Sparkles className="h-3.5 w-3.5" /> Copy Prompt & Open in ChatGPT / Gemini
          </Button>
          <Button
            size="sm"
            variant="outline"
            loading={busy}
            onClick={() => void runAction(`/leads/${encodeURIComponent(lead.id)}/enrich`, 'Website enriched')}
          >
            <Globe className="h-3.5 w-3.5" /> Enrich
          </Button>
          <Button
            size="sm"
            variant="outline"
            loading={busy}
            onClick={() => void runAction(`/leads/${encodeURIComponent(lead.id)}/strategize`, 'Strategy regenerated')}
          >
            Regenerate Strategy
          </Button>
          <Button
            size="sm"
            variant="secondary"
            onClick={() => navigate(`/conversations?lead_id=${encodeURIComponent(lead.id)}`)}
          >
            <MessageSquare className="h-3.5 w-3.5" /> Inbox
          </Button>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        <Badge variant="indigo" size="md">{STAGE_LABELS[lead.stage] || lead.stage}</Badge>
        <Badge variant="neutral" size="md">
          Est. Value: {formatCurrency(lead.estimated_value || 0, lead.currency || 'INR')}
        </Badge>
        <Badge variant="neutral" size="md">
          Language: {(lead.preferred_language || 'en').toUpperCase()}
        </Badge>
        {lead.is_opted_out && (
          <Badge variant="danger" size="md">
            <Ban className="h-3 w-3" /> Opted Out (DNC)
          </Badge>
        )}
      </div>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Globe className="h-4 w-4 text-sky-600" /> Enrichment Summary
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-xs text-slate-700">
            {lead.enrichment ? (
              <>
                <p>{lead.enrichment.summary || 'Public check completed.'}</p>
                {lead.enrichment.detected_signals?.length > 0 && (
                  <ul className="list-disc pl-4 space-y-1">
                    {lead.enrichment.detected_signals.map((sig, i) => (
                      <li key={i}>{sig}</li>
                    ))}
                  </ul>
                )}
                <p className="text-[11px] text-slate-400">
                  Checked {formatRelativeTime(lead.enrichment.enriched_at)}
                </p>
              </>
            ) : (
              <p className="text-slate-500">Not enriched yet.</p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-indigo-600" /> Sales Strategy
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 text-xs text-slate-700">
            {lead.strategy ? (
              <>
                <div className="flex flex-wrap gap-1.5">
                  <Badge variant="info">{lead.strategy.primary_service_name}</Badge>
                  <Badge variant="neutral">{lead.strategy.strategy_tag}</Badge>
                  <Badge variant="indigo">{lead.strategy.generated_by_provider}</Badge>
                </div>
                <p className="rounded-lg bg-slate-50 p-3 leading-relaxed">
                  {lead.strategy.opening_hook}
                </p>
                {lead.strategy.value_propositions?.length > 0 && (
                  <ul className="list-disc pl-4 space-y-1">
                    {lead.strategy.value_propositions.map((vp, i) => (
                      <li key={i}>{vp}</li>
                    ))}
                  </ul>
                )}
              </>
            ) : (
              <p className="text-slate-500">No strategy generated yet.</p>
            )}
          </CardContent>
        </Card>
      </div>

      <PromptHandoffModal
        open={handoffOpen}
        onClose={() => setHandoffOpen(false)}
        leadId={lead.id}
        leadName={lead.business_name}
        onImported={() => void load()}
      />
    </div>
  );
}
