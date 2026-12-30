import type { Currency, DealStage } from '../types/api';

export function formatCurrency(amount: number, currency: Currency = 'INR'): string {
  const safe = Number.isFinite(amount) ? amount : 0;
  try {
    return new Intl.NumberFormat(currency === 'INR' ? 'en-IN' : 'en-US', {
      style: 'currency',
      currency,
      maximumFractionDigits: 0,
    }).format(safe);
  } catch {
    return currency === 'INR' ? `₹${Math.round(safe).toLocaleString('en-IN')}` : `$${Math.round(safe).toLocaleString('en-US')}`;
  }
}

export function formatCombinedRevenue(inr: number, usd: number): string {
  const parts: string[] = [];
  if (inr > 0 || usd === 0) parts.push(formatCurrency(inr, 'INR'));
  if (usd > 0) parts.push(formatCurrency(usd, 'USD'));
  return parts.join(' + ');
}

export function formatPercent(value: number, digits = 1): string {
  const safe = Number.isFinite(value) ? value : 0;
  return `${safe.toFixed(digits)}%`;
}

export function formatRelativeTime(isoDate?: string | null): string {
  if (!isoDate) return '—';
  const date = new Date(isoDate);
  if (Number.isNaN(date.getTime())) return '—';
  const diffSec = Math.floor((Date.now() - date.getTime()) / 1000);
  if (diffSec < 10) return 'just now';
  if (diffSec < 60) return `${diffSec}s ago`;
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  const diffDay = Math.floor(diffHr / 24);
  if (diffDay < 30) return `${diffDay}d ago`;
  return date.toLocaleDateString();
}

export function normalizePhoneDigits(phone?: string | null): string {
  if (!phone) return '';
  return phone.replace(/\D+/g, '');
}

export const STAGE_LABELS: Record<DealStage, string> = {
  new: 'New',
  enriched: 'Enriched',
  strategy_ready: 'Strategy Ready',
  contacted: 'Contacted',
  replied: 'Replied',
  negotiating: 'Negotiating',
  meeting_booked: 'Meeting Booked',
  proposal_sent: 'Proposal Sent',
  closed_won: 'Closed Won',
  closed_lost: 'Closed Lost',
  opted_out: 'Opted Out (DNC)',
};

export const LANGUAGE_LABELS: Record<string, string> = {
  en: 'English',
  hi: 'Hindi',
  hinglish: 'Hinglish',
  auto_match: 'Auto-match',
};
