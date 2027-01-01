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
  slate: 'bg-gradient-to-br from-slate-100 to-slate-200/80 text-slate-700',
  indigo: 'bg-gradient-to-br from-indigo-100 to-violet-100 text-indigo-700',
  emerald: 'bg-gradient-to-br from-emerald-100 to-teal-100 text-emerald-700',
  amber: 'bg-gradient-to-br from-amber-100 to-orange-100 text-amber-700',
  sky: 'bg-gradient-to-br from-sky-100 to-blue-100 text-blue-700',
  rose: 'bg-gradient-to-br from-rose-100 to-pink-100 text-rose-700',
};

const ACCENT_TOP_BAR: Record<NonNullable<KpiCardProps['accent']>, string> = {
  slate: 'from-slate-300 to-slate-400',
  indigo: 'from-indigo-500 to-violet-500',
  emerald: 'from-emerald-500 to-teal-500',
  amber: 'from-amber-400 to-orange-500',
  sky: 'from-sky-400 to-blue-500',
  rose: 'from-rose-400 to-pink-500',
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
        'group relative overflow-hidden flex h-full flex-col justify-between rounded-2xl border border-slate-200/80 bg-white p-4 shadow-card transition-all duration-200 ease-out',
        to && 'hover:-translate-y-0.5 hover:border-indigo-300/80 hover:shadow-[0_6px_18px_rgba(37,99,235,0.08)]'
      )}
    >
      <div
        className={cn(
          'absolute inset-x-0 top-0 h-[3px] bg-gradient-to-r opacity-90',
          ACCENT_TOP_BAR[accent]
        )}
      />
      <div className="flex items-start justify-between gap-2 pt-0.5">
        <span className="text-xs font-medium text-slate-600">{label}</span>
        <div
          className={cn(
            'flex h-8 w-8 items-center justify-center rounded-xl shrink-0 shadow-sm',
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
