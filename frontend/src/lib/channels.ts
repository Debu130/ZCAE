import type { ChannelType } from '../types/api';
import { normalizePhoneDigits } from './format';

export const CHANNEL_META: Record<
  ChannelType,
  {
    label: string;
    shortLabel: string;
    mode: 'active' | 'opt_in' | 'phase_2';
    tooltip: string;
    badgeClass: string;
  }
> = {
  gmail: {
    label: 'Gmail',
    shortLabel: 'Gmail',
    mode: 'active',
    tooltip: 'SMTP/IMAP App Password or optional OAuth 2.0',
    badgeClass: 'bg-rose-50 text-rose-700 border-rose-200',
  },
  whatsapp_click: {
    label: 'WhatsApp (wa.me)',
    shortLabel: 'wa.me',
    mode: 'active',
    tooltip: 'Zero-risk click-to-chat link (recommended default)',
    badgeClass: 'bg-emerald-50 text-emerald-700 border-emerald-200',
  },
  whatsapp_baileys: {
    label: 'WhatsApp (Baileys)',
    shortLabel: 'Baileys',
    mode: 'opt_in',
    tooltip: 'Opt-in unofficial WhatsApp Web bridge — carries ban risk',
    badgeClass: 'bg-teal-50 text-teal-700 border-teal-200',
  },
  linkedin_dm: {
    label: 'LinkedIn DM',
    shortLabel: 'LinkedIn',
    mode: 'active',
    tooltip: 'Copy-ready DM draft for LinkedIn',
    badgeClass: 'bg-blue-50 text-blue-700 border-blue-200',
  },
  instagram_dm: {
    label: 'Instagram DM',
    shortLabel: 'Instagram',
    mode: 'active',
    tooltip: 'Copy-ready DM draft for Instagram',
    badgeClass: 'bg-fuchsia-50 text-fuchsia-700 border-fuchsia-200',
  },
  telegram_stub: {
    label: 'Telegram Outreach',
    shortLabel: 'Telegram (P2)',
    mode: 'phase_2',
    tooltip: 'Phase-2 stub (not active in v1)',
    badgeClass: 'bg-slate-100 text-slate-500 border-slate-300 border-dashed',
  },
  sms_stub: {
    label: 'Android SMS Gateway',
    shortLabel: 'SMS (P2)',
    mode: 'phase_2',
    tooltip: 'Phase-2 stub (not active in v1)',
    badgeClass: 'bg-slate-100 text-slate-500 border-slate-300 border-dashed',
  },
};

export function buildWaMeUrl(phone: string | null | undefined, message: string): string | null {
  const digits = normalizePhoneDigits(phone);
  if (!digits) return null;
  return `https://wa.me/${digits}?text=${encodeURIComponent(message)}`;
}

export function formatSocialDmDraft(
  platform: 'linkedin' | 'instagram',
  contactName: string | null | undefined,
  body: string
): string {
  const trimmed = body.trim();
  if (platform === 'instagram') {
    return trimmed.replace(/\n{3,}/g, '\n\n');
  }
  const greeting = contactName ? `Hi ${contactName.split(' ')[0]},\n\n` : '';
  return trimmed.toLowerCase().startsWith('hi ') ? trimmed : `${greeting}${trimmed}`;
}

export const CHATGPT_URL = 'https://chatgpt.com/';
export const GEMINI_URL = 'https://gemini.google.com/app';

import { copyToClipboardNative, openExternalUrl } from './native';

export async function copyTextToClipboard(text: string): Promise<boolean> {
  return copyToClipboardNative(text);
}

export async function openExternalAiHandoff(
  target: 'chatgpt' | 'gemini',
  prompt: string,
  customUrl?: string
): Promise<boolean> {
  const copied = await copyToClipboardNative(prompt);
  const url = customUrl || (target === 'chatgpt' ? CHATGPT_URL : GEMINI_URL);
  await openExternalUrl(url);
  return copied;
}
