import { useState } from 'react';
import { AlertTriangle, X } from 'lucide-react';
import type { RateWarning } from '../../types/api';

export function RateWarningBanner({ warning }: { warning: RateWarning | null }) {
  const [dismissedKey, setDismissedKey] = useState<string | null>(null);

  if (!warning || warning.level === 'none') return null;

  const key = `${warning.channel}-${warning.level}-${warning.sent_today}`;
  if (dismissedKey === key) return null;

  const isHigh = warning.level === 'high';

  return (
    <div
      className={`flex items-start justify-between gap-3 rounded-xl border px-4 py-3 text-xs ${
        isHigh
          ? 'border-rose-200 bg-rose-50 text-rose-900'
          : 'border-amber-200 bg-amber-50 text-amber-900'
      }`}
      role="status"
    >
      <div className="flex items-start gap-2.5">
        <AlertTriangle
          className={`mt-0.5 h-4 w-4 shrink-0 ${
            isHigh ? 'text-rose-600' : 'text-amber-600'
          }`}
        />
        <div>
          <p className="font-semibold">
            {warning.channel === 'gmail' ? 'Gmail-safe rate warning' : 'Baileys rate warning'} —{' '}
            <span className="tabular-nums">
              {warning.sent_today} / {warning.daily_cap}
            </span>{' '}
            sent today (safe threshold: <span className="tabular-nums">{warning.safe_threshold}</span>)
          </p>
          <p className="mt-0.5 opacity-90">{warning.message}</p>
        </div>
      </div>
      <button
        type="button"
        onClick={() => setDismissedKey(key)}
        className="rounded p-1 opacity-70 hover:bg-black/5 hover:opacity-100"
        aria-label="Dismiss warning"
      >
        <X className="h-3.5 w-3.5" />
      </button>
    </div>
  );
}
