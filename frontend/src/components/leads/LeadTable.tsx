import { Link } from 'react-router-dom';
import { Globe, Sparkles, Ban, Copy, ExternalLink, Users } from 'lucide-react';
import { Badge, type BadgeVariant } from '../ui/Badge';
import { EmptyState } from '../ui/EmptyState';
import { Button } from '../ui/Button';
import { formatCurrency, formatRelativeTime, STAGE_LABELS } from '../../lib/format';
import type { DealStage, Lead } from '../../types/api';

const STAGE_BADGE: Record<DealStage, BadgeVariant> = {
  new: 'neutral',
  enriched: 'info',
  strategy_ready: 'indigo',
  contacted: 'info',
  replied: 'success',
  negotiating: 'warning',
  meeting_booked: 'indigo',
  proposal_sent: 'warning',
  closed_won: 'success',
  closed_lost: 'danger',
  opted_out: 'danger',
};

interface LeadTableProps {
  leads: Lead[];
  onSelectLead: (lead: Lead) => void;
  onUploadPdf: () => void;
  onAddManual: () => void;
}

export function LeadTable({ leads, onSelectLead, onUploadPdf, onAddManual }: LeadTableProps) {
  if (leads.length === 0) {
    return (
      <EmptyState
        icon={<Users className="h-5 w-5" />}
        title="No leads match your filters"
        description="Upload a digital or scanned PDF containing business details, or add your first lead manually."
        action={
          <>
            <Button size="sm" onClick={onUploadPdf}>
              Upload Lead PDF
            </Button>
            <Button size="sm" variant="outline" onClick={onAddManual}>
              Add Manually
            </Button>
          </>
        }
      />
    );
  }

  return (
    <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-card">
      <table className="w-full text-left text-xs">
        <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
          <tr>
            <th className="px-4 py-3 font-medium">Business</th>
            <th className="px-3 py-3 font-medium">Contact</th>
            <th className="px-3 py-3 font-medium">Stage</th>
            <th className="px-3 py-3 font-medium">Service / Strategy</th>
            <th className="px-3 py-3 font-medium">Flags</th>
            <th className="px-3 py-3 font-medium text-right">Est. Value</th>
            <th className="px-3 py-3 font-medium text-right">Updated</th>
            <th className="px-3 py-3 font-medium text-right">Open</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {leads.map((lead) => (
            <tr
              key={lead.id}
              onClick={() => onSelectLead(lead)}
              className="cursor-pointer hover:bg-slate-50/90 transition-colors"
            >
              <td className="px-4 py-3">
                <p className="font-semibold text-slate-900">{lead.business_name}</p>
                <p className="text-[11px] text-slate-500">
                  {[lead.city, lead.country].filter(Boolean).join(', ') || 'Location not set'}
                </p>
              </td>
              <td className="px-3 py-3 text-slate-700">
                <p className="truncate max-w-[180px]">{lead.email || '—'}</p>
                <p className="text-[11px] text-slate-500 tabular-nums">{lead.phone || '—'}</p>
              </td>
              <td className="px-3 py-3">
                <Badge variant={STAGE_BADGE[lead.stage] || 'neutral'}>
                  {STAGE_LABELS[lead.stage] || lead.stage}
                </Badge>
              </td>
              <td className="px-3 py-3">
                <p className="text-slate-800 truncate max-w-[170px]">
                  {lead.strategy?.primary_service_name || lead.matched_service_name || 'Unassigned'}
                </p>
                {(lead.strategy?.strategy_tag || lead.strategy_tag) && (
                  <p className="text-[11px] text-indigo-600 truncate max-w-[170px]">
                    {lead.strategy?.strategy_tag || lead.strategy_tag}
                  </p>
                )}
              </td>
              <td className="px-3 py-3">
                <div className="flex flex-wrap items-center gap-1">
                  {lead.is_opted_out && (
                    <Badge variant="danger">
                      <Ban className="h-3 w-3" /> DNC
                    </Badge>
                  )}
                  {lead.is_duplicate && (
                    <Badge
                      variant="warning"
                      title={
                        lead.duplicate_of_lead_id
                          ? `Duplicate of lead ${lead.duplicate_of_lead_id} (${lead.duplicate_match_field || 'match'})`
                          : 'Possible duplicate'
                      }
                    >
                      <Copy className="h-3 w-3" /> Dupe
                    </Badge>
                  )}
                  {lead.enrichment?.enriched_at && (
                    <Badge variant="info">
                      <Globe className="h-3 w-3" /> Enriched
                    </Badge>
                  )}
                  {lead.strategy && (
                    <Badge variant="indigo">
                      <Sparkles className="h-3 w-3" /> Strategy
                    </Badge>
                  )}
                  <Badge variant="neutral">{(lead.preferred_language || 'en').toUpperCase()}</Badge>
                </div>
              </td>
              <td className="px-3 py-3 text-right font-medium text-slate-900 tabular-nums whitespace-nowrap">
                {formatCurrency(lead.estimated_value || 0, lead.currency || 'INR')}
              </td>
              <td className="px-3 py-3 text-right text-[11px] text-slate-500 tabular-nums whitespace-nowrap">
                {formatRelativeTime(lead.updated_at)}
              </td>
              <td className="px-3 py-3 text-right" onClick={(e) => e.stopPropagation()}>
                <Link
                  to={`/leads/${encodeURIComponent(lead.id)}`}
                  className="inline-flex rounded-md p-1.5 text-slate-400 hover:bg-slate-100 hover:text-indigo-600"
                  title="Open full page"
                >
                  <ExternalLink className="h-3.5 w-3.5" />
                </Link>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
