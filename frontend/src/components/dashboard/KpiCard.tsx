import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { ArrowUpRight } from 'lucide-react';
import { cn } from '../../lib/cn';

interface KpiCardProps {
  label: string;
  value: string | number;
  sublabel?: string;
  icon: ReactNode;
  accent?: 'slate' | 'indigo' | 'emerald' | 'amber' | 'sky' | 'rose';
  to?: string;
}

const ACCENT_ICON_BG: Record<NonNullable<KpiCardProps['accent']>, string> = {
  slate: 'bg-slate-100 text-slate-600',
  indigo: 'bg-indigo-50 text-indigo-600',
  emerald: 'bg-emerald-50 text-emerald-600',
  amber: 'bg-amber-50 text-amber-600',
  sky: 'bg-sky-50 text-sky-600',
  rose: 'bg-rose-50 text-rose-600',
};

export function KpiCard({
  label,
  value,
  sublabel,
  icon,
  accent = 'indigo',
  to,
}: KpiCardProps) {
  const inner = (
    <div
      className={cn(
        'group flex h-full flex-col justify-between rounded-xl border border-slate-200 bg-white p-4 shadow-card transition-all',
        to && 'hover:border-indigo-300 hover:shadow-md'
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <span className="text-xs font-medium text-slate-500">{label}</span>
        <div
          className={cn(
            'flex h-8 w-8 items-center justify-center rounded-lg shrink-0',
            ACCENT_ICON_BG[accent]
          )}
        >
          {icon}
        </div>
      </div>
      <div className="mt-3">
        <p className="text-2xl font-bold tracking-tight text-slate-900 tabular-nums">
          {value}
        </p>
        {(sublabel || to) && (
          <div className="mt-1 flex items-center justify-between gap-1">
            <span className="truncate text-[11px] text-slate-500 tabular-nums">
              {sublabel || ''}
            </span>
            {to && (
              <ArrowUpRight className="h-3.5 w-3.5 text-slate-400 transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-indigo-600 shrink-0" />
            )}
          </div>
        )}
      </div>
    </div>
  );

  if (to) {
    return (
      <Link to={to} className="block h-full focus:outline-none">
        {inner}
      </Link>
    );
  }
  return inner;
}
