import { useMemo, useState } from 'react';
import { ArrowUpDown } from 'lucide-react';
import { formatCombinedRevenue, formatPercent } from '../../lib/format';
import type { ConversionRow } from '../../types/api';
import type { SortDirection } from '../../types/ui';

type SortKey =
  | 'label'
  | 'leads'
  | 'contacted'
  | 'replies'
  | 'meetings'
  | 'deals_won'
  | 'reply_rate_pct'
  | 'meeting_rate_pct'
  | 'close_rate_pct'
  | 'revenue_inr';

export function ConversionTable({
  rows,
  mode,
}: {
  rows: ConversionRow[];
  mode: 'service' | 'strategy';
}) {
  const [sortKey, setSortKey] = useState<SortKey>('close_rate_pct');
  const [sortDir, setSortDir] = useState<SortDirection>('desc');

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortKey(key);
      setSortDir(key === 'label' ? 'asc' : 'desc');
    }
  };

  const sorted = useMemo(() => {
    return [...rows].sort((a, b) => {
      const av = a[sortKey];
      const bv = b[sortKey];
      const mul = sortDir === 'asc' ? 1 : -1;
      if (typeof av === 'string' && typeof bv === 'string') {
        return av.localeCompare(bv) * mul;
      }
      return (Number(av) - Number(bv)) * mul;
    });
  }, [rows, sortKey, sortDir]);

  if (rows.length === 0) return null;

  const headers: { key: SortKey; label: string; align?: 'left' | 'right' }[] = [
    { key: 'label', label: mode === 'service' ? 'Service' : 'Strategy', align: 'left' },
    { key: 'leads', label: 'Leads', align: 'right' },
    { key: 'contacted', label: 'Contacted', align: 'right' },
    { key: 'replies', label: 'Replies', align: 'right' },
    { key: 'meetings', label: 'Meetings', align: 'right' },
    { key: 'deals_won', label: 'Won', align: 'right' },
    { key: 'reply_rate_pct', label: 'Reply %', align: 'right' },
    { key: 'meeting_rate_pct', label: 'Meeting %', align: 'right' },
    { key: 'close_rate_pct', label: 'Close %', align: 'right' },
    { key: 'revenue_inr', label: 'Revenue', align: 'right' },
  ];

  return (
    <div className="overflow-x-auto rounded-lg border border-slate-200">
      <table className="w-full text-left text-xs">
        <thead className="bg-slate-50 text-slate-500 border-b border-slate-200">
          <tr>
            {headers.map((h) => (
              <th
                key={h.key}
                className={`px-3 py-2.5 font-medium whitespace-nowrap ${
                  h.align === 'right' ? 'text-right' : 'text-left'
                }`}
              >
                <button
                  type="button"
                  onClick={() => toggleSort(h.key)}
                  className={`inline-flex items-center gap-1 hover:text-slate-900 ${
                    h.align === 'right' ? 'flex-row-reverse' : ''
                  }`}
                >
                  {h.label}
                  <ArrowUpDown
                    className={`h-3 w-3 ${
                      sortKey === h.key ? 'text-indigo-600' : 'opacity-40'
                    }`}
                  />
                </button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 bg-white">
          {sorted.map((row) => (
            <tr key={row.key} className="hover:bg-slate-50/80 transition-colors">
              <td className="px-3 py-2.5 font-medium text-slate-900 whitespace-nowrap">
                {row.label}
              </td>
              <td className="px-3 py-2.5 text-right tabular-nums text-slate-700">{row.leads}</td>
              <td className="px-3 py-2.5 text-right tabular-nums text-slate-700">{row.contacted}</td>
              <td className="px-3 py-2.5 text-right tabular-nums text-slate-700">{row.replies}</td>
              <td className="px-3 py-2.5 text-right tabular-nums text-slate-700">{row.meetings}</td>
              <td className="px-3 py-2.5 text-right tabular-nums font-semibold text-emerald-700">
                {row.deals_won}
              </td>
              <td className="px-3 py-2.5 text-right tabular-nums text-sky-700 font-medium">
                {formatPercent(row.reply_rate_pct)}
              </td>
              <td className="px-3 py-2.5 text-right tabular-nums text-indigo-700 font-medium">
                {formatPercent(row.meeting_rate_pct)}
              </td>
              <td className="px-3 py-2.5 text-right tabular-nums text-emerald-700 font-semibold">
                {formatPercent(row.close_rate_pct)}
              </td>
              <td className="px-3 py-2.5 text-right tabular-nums text-slate-900 font-medium whitespace-nowrap">
                {formatCombinedRevenue(row.revenue_inr, row.revenue_usd)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
