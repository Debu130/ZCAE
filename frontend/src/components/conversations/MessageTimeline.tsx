import { Ban, Bot, MessageSquare } from 'lucide-react';
import { Badge } from '../ui/Badge';
import { EmptyState } from '../ui/EmptyState';
import { CHANNEL_META } from '../../lib/channels';
import { formatRelativeTime } from '../../lib/format';
import { cn } from '../../lib/cn';
import type { Message } from '../../types/api';

export function MessageTimeline({ messages }: { messages: Message[] }) {
  if (messages.length === 0) {
    return (
      <EmptyState
        icon={<MessageSquare className="h-5 w-5" />}
        title="No messages in this thread yet"
        description="Draft a reply below or log an inbound reply to test negotiation and opt-out detection."
      />
    );
  }

  return (
    <div className="space-y-3 max-h-[380px] overflow-y-auto pr-1">
      {messages.map((msg) => {
        const isOut = msg.direction === 'outbound';
        const ch = CHANNEL_META[msg.channel] ?? CHANNEL_META.gmail;
        return (
          <div
            key={msg.id}
            className={cn('flex flex-col', isOut ? 'items-end' : 'items-start')}
          >
            <div
              className={cn(
                'max-w-[85%] rounded-2xl border px-3.5 py-2.5 text-xs leading-relaxed shadow-sm',
                isOut
                  ? 'border-indigo-200 bg-indigo-600 text-white rounded-br-sm'
                  : 'border-slate-200 bg-white text-slate-800 rounded-bl-sm'
              )}
            >
              {msg.subject && (
                <p className={cn('mb-1 font-semibold', isOut ? 'text-indigo-100' : 'text-slate-900')}>
                  {msg.subject}
                </p>
              )}
              <p className="whitespace-pre-wrap break-words">{msg.body}</p>
            </div>
            <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[10px] text-slate-400 tabular-nums">
              <span>{ch.shortLabel}</span>
              <span>•</span>
              <span className="capitalize">{msg.status}</span>
              <span>•</span>
              <span>{formatRelativeTime(msg.sent_at || msg.created_at)}</span>
              {msg.is_autonomous && (
                <Badge variant="indigo">
                  <Bot className="h-2.5 w-2.5" /> Auto
                </Badge>
              )}
              {msg.is_auto_opt_out_trigger && (
                <Badge variant="danger">
                  <Ban className="h-2.5 w-2.5" /> Opt-out keyword
                </Badge>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
