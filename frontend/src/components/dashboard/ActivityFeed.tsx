import { Link } from 'react-router-dom';
import {
  FileText,
  UserPlus,
  Sparkles,
  ShieldAlert,
  CheckCircle2,
  XCircle,
  Send,
  MessageSquare,
  Ban,
  CalendarCheck,
  Trophy,
  AlertTriangle,
  Activity,
} from 'lucide-react';
import { formatRelativeTime } from '../../lib/format';
import { EmptyState } from '../ui/EmptyState';
import type { ActivityEvent } from '../../types/api';

const EVENT_ICON: Record<ActivityEvent['type'], { icon: React.ReactNode; cls: string }> = {
  pdf_ingested: { icon: <FileText className="h-3.5 w-3.5" />, cls: 'bg-sky-50 text-sky-600' },
  lead_created: { icon: <UserPlus className="h-3.5 w-3.5" />, cls: 'bg-indigo-50 text-indigo-600' },
  strategy_generated: { icon: <Sparkles className="h-3.5 w-3.5" />, cls: 'bg-violet-50 text-violet-600' },
  approval_created: { icon: <ShieldAlert className="h-3.5 w-3.5" />, cls: 'bg-amber-50 text-amber-600' },
  approval_approved: { icon: <CheckCircle2 className="h-3.5 w-3.5" />, cls: 'bg-emerald-50 text-emerald-600' },
  approval_rejected: { icon: <XCircle className="h-3.5 w-3.5" />, cls: 'bg-rose-50 text-rose-600' },
  message_sent: { icon: <Send className="h-3.5 w-3.5" />, cls: 'bg-sky-50 text-sky-600' },
  reply_received: { icon: <MessageSquare className="h-3.5 w-3.5" />, cls: 'bg-emerald-50 text-emerald-600' },
  opt_out_flagged: { icon: <Ban className="h-3.5 w-3.5" />, cls: 'bg-rose-50 text-rose-600' },
  meeting_booked: { icon: <CalendarCheck className="h-3.5 w-3.5" />, cls: 'bg-indigo-50 text-indigo-600' },
  deal_closed: { icon: <Trophy className="h-3.5 w-3.5" />, cls: 'bg-emerald-50 text-emerald-700' },
  rate_warning: { icon: <AlertTriangle className="h-3.5 w-3.5" />, cls: 'bg-amber-50 text-amber-700' },
  system: { icon: <Activity className="h-3.5 w-3.5" />, cls: 'bg-slate-100 text-slate-600' },
};

export function ActivityFeed({ events }: { events: ActivityEvent[] }) {
  if (events.length === 0) {
    return (
      <EmptyState
        icon={<Activity className="h-5 w-5" />}
        title="No recent activity"
        description="System events, PDF uploads, strategies, approvals, and replies will appear here."
      />
    );
  }

  return (
    <ul className="divide-y divide-slate-100">
      {events.map((ev) => {
        const meta = EVENT_ICON[ev.type] ?? EVENT_ICON.system;
        const linkTo = ev.approval_id
          ? `/approvals?id=${encodeURIComponent(ev.approval_id)}`
          : ev.lead_id
          ? `/leads/${encodeURIComponent(ev.lead_id)}`
          : null;

        return (
          <li key={ev.id} className="flex items-start gap-3 py-3 first:pt-0 last:pb-0">
            <span
              className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg ${meta.cls}`}
            >
              {meta.icon}
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-xs text-slate-800 leading-relaxed">
                {linkTo ? (
                  <Link to={linkTo} className="hover:text-indigo-600 hover:underline">
                    {ev.summary}
                  </Link>
                ) : (
                  ev.summary
                )}
              </p>
              <p className="mt-0.5 text-[11px] text-slate-400 tabular-nums">
                {formatRelativeTime(ev.created_at)}
                {ev.channel ? ` • ${ev.channel}` : ''}
              </p>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
