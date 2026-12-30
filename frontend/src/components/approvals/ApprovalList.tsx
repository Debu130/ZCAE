import { AlertTriangle, Ban } from 'lucide-react';
import { Badge } from '../ui/Badge';
import { CHANNEL_META } from '../../lib/channels';
import { formatRelativeTime } from '../../lib/format';
import { cn } from '../../lib/cn';
import type { ApprovalCategory, ApprovalItem } from '../../types/api';

const CATEGORY_LABEL: Record<ApprovalCategory, string> = {
  initial_outreach: 'Initial Outreach',
  pricing_discount: 'Pricing & Discount',
  contract_proposal: 'Contract / Proposal',
  escalated_objection: 'Escalated Objection',
};

interface ApprovalListProps {
  items: ApprovalItem[];
  selectedId: string | null;
  onSelect: (item: ApprovalItem) => void;
}

export function ApprovalList({ items, selectedId, onSelect }: ApprovalListProps) {
  return (
    <div className="divide-y divide-slate-100 overflow-y-auto rounded-xl border border-slate-200 bg-white shadow-card max-h-[680px]">
      {items.map((item) => {
        const active = item.id === selectedId;
        const ch = CHANNEL_META[item.channel] ?? CHANNEL_META.gmail;
        const hasRisk = item.below_floor_warning || item.discount_exceeds_max_warning;

        return (
          <button
            key={item.id}
            type="button"
            onClick={() => onSelect(item)}
            className={cn(
              'w-full px-4 py-3.5 text-left transition-colors hover:bg-slate-50',
              active && 'bg-indigo-50/70 border-l-2 border-l-indigo-600'
            )}
          >
            <div className="flex items-start justify-between gap-2">
              <p className="truncate text-xs font-semibold text-slate-900">
                {item.lead_name || 'Unknown Lead'}
              </p>
              <span className="shrink-0 text-[10px] text-slate-400 tabular-nums">
                {formatRelativeTime(item.created_at)}
              </span>
            </div>

            <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
              <Badge variant="indigo">{CATEGORY_LABEL[item.category] || item.category}</Badge>
              <span
                className={cn(
                  'inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-medium',
                  ch.badgeClass
                )}
              >
                {ch.shortLabel}
              </span>
              {item.below_floor_warning && (
                <Badge variant="danger">
                  <AlertTriangle className="h-2.5 w-2.5" /> Below Floor
                </Badge>
              )}
              {!item.below_floor_warning && item.discount_exceeds_max_warning && (
                <Badge variant="warning">
                  <AlertTriangle className="h-2.5 w-2.5" /> Discount &gt; Max
                </Badge>
              )}
              {item.is_opted_out && (
                <Badge variant="danger">
                  <Ban className="h-2.5 w-2.5" /> DNC
                </Badge>
              )}
            </div>

            <p className={cn('mt-1.5 line-clamp-2 text-[11px] text-slate-500', hasRisk && 'text-slate-700')}>
              {item.subject ? `${item.subject} — ` : ''}
              {item.body}
            </p>
          </button>
        );
      })}
    </div>
  );
}
