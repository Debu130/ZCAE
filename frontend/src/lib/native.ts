import { Capacitor } from '@capacitor/core';
import { Browser } from '@capacitor/browser';
import { Clipboard } from '@capacitor/clipboard';
import { Haptics, ImpactStyle } from '@capacitor/haptics';
import { StatusBar, Style } from '@capacitor/status-bar';
import { SplashScreen } from '@capacitor/splash-screen';

export function isNativeApp(): boolean {
  try {
    return Capacitor.isNativePlatform();
  } catch {
    return false;
  }
}

export async function initNativeShell(): Promise<void> {
  if (!isNativeApp()) return;
  try {
    await StatusBar.setStyle({ style: Style.Light });
    await StatusBar.setBackgroundColor({ color: '#FFFFFF' });
  } catch {
    // ignore on unsupported WebViews
  }
  try {
    await SplashScreen.hide();
  } catch {
    // ignore
  }
}

export async function triggerLightHaptic(): Promise<void> {
  if (!isNativeApp()) return;
  try {
    await Haptics.impact({ style: ImpactStyle.Light });
  } catch {
    // ignore
  }
}

export async function copyToClipboardNative(text: string): Promise<boolean> {
  if (isNativeApp()) {
    try {
      await Clipboard.write({ string: text });
      return true;
    } catch {
      // fall through to web clipboard
    }
  }
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // fall through
  }
  try {
    const area = document.createElement('textarea');
    area.value = text;
    area.style.position = 'fixed';
    area.style.left = '-9999px';
    document.body.appendChild(area);
    area.focus();
    area.select();
    const ok = document.execCommand('copy');
    document.body.removeChild(area);
    return ok;
  } catch {
    return false;
  }
}

export async function openExternalUrl(url: string): Promise<void> {
  const safe = url.trim();
  if (!safe) return;

  // Deep links / native Android intents (wa.me, mailto, tel) open directly via anchor/location
  const isNativeIntent =
    safe.startsWith('mailto:') ||
    safe.startsWith('tel:') ||
    safe.startsWith('sms:') ||
    safe.includes('wa.me/');

  if (isNativeApp() && !isNativeIntent) {
    try {
      await Browser.open({ url: safe });
      return;
    } catch {
      // fall back to window.open
    }
  }

  try {
    window.open(safe, '_blank', 'noopener,noreferrer');
  } catch {
    window.location.href = safe;
  }
}
