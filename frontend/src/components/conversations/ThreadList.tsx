import { Ban, Search } from 'lucide-react';
import { Badge } from '../ui/Badge';
import { Input } from '../ui/Input';
import { CHANNEL_META } from '../../lib/channels';
import { formatRelativeTime } from '../../lib/format';
import { cn } from '../../lib/cn';
import type { ChannelType, ConversationThread } from '../../types/api';

const CHANNEL_FILTERS: { key: 'all' | ChannelType; label: string; disabled?: boolean }[] = [
  { key: 'all', label: 'All' },
  { key: 'gmail', label: 'Gmail' },
  { key: 'whatsapp_click', label: 'wa.me' },
  { key: 'whatsapp_baileys', label: 'Baileys' },
  { key: 'linkedin_dm', label: 'LinkedIn' },
  { key: 'instagram_dm', label: 'Instagram' },
  { key: 'telegram_stub', label: 'Telegram (P2)', disabled: true },
  { key: 'sms_stub', label: 'SMS (P2)', disabled: true },
];

interface ThreadListProps {
  threads: ConversationThread[];
  selectedLeadId: string | null;
  search: string;
  channelFilter: 'all' | ChannelType;
  onSearchChange: (val: string) => void;
  onChannelChange: (val: 'all' | ChannelType) => void;
  onSelect: (leadId: string) => void;
}

export function ThreadList({
  threads,
  selectedLeadId,
  search,
  channelFilter,
  onSearchChange,
  onChannelChange,
  onSelect,
}: ThreadListProps) {
  return (
    <div className="flex h-full flex-col rounded-xl border border-slate-200 bg-white shadow-card overflow-hidden">
      <div className="space-y-2.5 border-b border-slate-100 p-3">
        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
          <Input
            type="search"
            placeholder="Search conversations..."
            value={search}
            onChange={(e) => onSearchChange(e.target.value)}
            className="pl-8 h-8 text-xs"
          />
        </div>
        <div className="flex flex-wrap gap-1">
          {CHANNEL_FILTERS.map((cf) => (
            <button
              key={cf.key}
              type="button"
              disabled={cf.disabled}
              title={cf.disabled ? 'Phase-2 stub (not active in v1)' : undefined}
              onClick={() => onChannelChange(cf.key)}
              className={cn(
                'rounded-full border px-2 py-0.5 text-[10px] font-medium transition-colors',
                cf.disabled
                  ? 'border-dashed border-slate-200 bg-slate-50 text-slate-400 cursor-not-allowed'
                  : channelFilter === cf.key
                  ? 'border-indigo-300 bg-indigo-50 text-indigo-700'
                  : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
              )}
            >
              {cf.label}
            </button>
          ))}
        </div>
      </div>

      <div className="flex-1 divide-y divide-slate-100 overflow-y-auto max-h-[600px]">
        {threads.length === 0 ? (
          <p className="p-6 text-center text-xs text-slate-400">No conversations yet.</p>
        ) : (
          threads.map((t) => {
            const active = t.lead_id === selectedLeadId;
            const ch = CHANNEL_META[t.primary_channel] ?? CHANNEL_META.gmail;
            return (
              <button
                key={t.lead_id}
                type="button"
                onClick={() => onSelect(t.lead_id)}
                className={cn(
                  'w-full px-3.5 py-3 text-left transition-colors hover:bg-slate-50',
                  active && 'bg-indigo-50/70 border-l-2 border-l-indigo-600'
                )}
              >
                <div className="flex items-start justify-between gap-2">
                  <p className="truncate text-xs font-semibold text-slate-900">
                    {t.lead_name}
                  </p>
                  <span className="shrink-0 text-[10px] text-slate-400 tabular-nums">
                    {formatRelativeTime(t.last_message_at)}
                  </span>
                </div>
                <p className="mt-1 line-clamp-1 text-[11px] text-slate-500">
                  {t.last_message_preview}
                </p>
                <div className="mt-1.5 flex items-center gap-1.5">
                  <span className={cn('rounded-full border px-1.5 py-0.2 text-[10px]', ch.badgeClass)}>
                    {ch.shortLabel}
                  </span>
                  {t.is_opted_out && (
                    <Badge variant="danger">
                      <Ban className="h-2.5 w-2.5" /> DNC
                    </Badge>
                  )}
                  {t.pending_approval_count > 0 && (
                    <Badge variant="warning">{t.pending_approval_count} pending</Badge>
                  )}
                </div>
              </button>
            );
          })
        )}
      </div>
    </div>
  );
}
