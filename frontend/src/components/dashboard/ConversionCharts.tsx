import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from 'recharts';
import { BarChart3 } from 'lucide-react';
import { EmptyState } from '../ui/EmptyState';
import type { ConversionRow } from '../../types/api';

export function ConversionCharts({ rows }: { rows: ConversionRow[] }) {
  if (rows.length === 0) {
    return (
      <EmptyState
        icon={<BarChart3 className="h-5 w-5" />}
        title="No conversion data yet"
        description="Contact leads and log replies, meetings, or closed deals to populate real conversion metrics."
      />
    );
  }

  const data = rows.slice(0, 10).map((row) => ({
    name: row.label.length > 18 ? `${row.label.slice(0, 16)}…` : row.label,
    'Reply %': Number(row.reply_rate_pct.toFixed(1)),
    'Meeting %': Number(row.meeting_rate_pct.toFixed(1)),
    'Close %': Number(row.close_rate_pct.toFixed(1)),
  }));

  return (
    <div className="h-[290px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 10, right: 16, left: -12, bottom: 4 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
          <XAxis
            dataKey="name"
            tick={{ fill: '#475569', fontSize: 11 }}
            axisLine={{ stroke: '#E2E8F0' }}
            tickLine={false}
          />
          <YAxis
            unit="%"
            domain={[0, 100]}
            tick={{ fill: '#64748B', fontSize: 11 }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: '#FFFFFF',
              borderColor: '#E2E8F0',
              borderRadius: '10px',
              fontSize: '12px',
              boxShadow: '0 4px 12px rgba(15, 23, 42, 0.08)',
            }}
            formatter={(value: number) => [`${value}%`, undefined]}
          />
          <Legend wrapperStyle={{ fontSize: '12px', paddingTop: '8px' }} />
          <Bar dataKey="Reply %" fill="#0EA5E9" radius={[4, 4, 0, 0]} maxBarSize={28} />
          <Bar dataKey="Meeting %" fill="#4F46E5" radius={[4, 4, 0, 0]} maxBarSize={28} />
          <Bar dataKey="Close %" fill="#10B981" radius={[4, 4, 0, 0]} maxBarSize={28} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
