import { AlertTriangle, CheckCircle2, Info, X, XCircle } from 'lucide-react';
import { useToast } from '../../hooks/useToast';
import { cn } from '../../lib/cn';
import type { ToastVariant } from '../../types/ui';

const VARIANT_STYLES: Record<ToastVariant, { icon: React.ReactNode; cls: string }> = {
  success: {
    icon: <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />,
    cls: 'border-emerald-200 bg-white',
  },
  error: {
    icon: <XCircle className="h-4 w-4 text-rose-600 shrink-0" />,
    cls: 'border-rose-200 bg-white',
  },
  warning: {
    icon: <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0" />,
    cls: 'border-amber-200 bg-white',
  },
  info: {
    icon: <Info className="h-4 w-4 text-sky-600 shrink-0" />,
    cls: 'border-sky-200 bg-white',
  },
};

export function ToastContainer() {
  const { toasts, dismiss } = useToast();

  if (toasts.length === 0) return null;

  return (
    <div
      className="fixed bottom-20 left-4 right-4 sm:left-auto lg:bottom-4 lg:right-4 z-[60] flex sm:w-full sm:max-w-sm flex-col gap-2 pointer-events-none pb-safe"
      aria-live="polite"
    >
      {toasts.map((item) => {
        const style = VARIANT_STYLES[item.variant];
        return (
          <div
            key={item.id}
            className={cn(
              'pointer-events-auto flex items-start gap-2.5 rounded-xl border p-3.5 shadow-lg transition-all',
              style.cls
            )}
          >
            {style.icon}
            <div className="min-w-0 flex-1">
              <p className="text-xs font-semibold text-slate-900">{item.title}</p>
              {item.description && (
                <p className="mt-0.5 text-xs text-slate-600 break-words">{item.description}</p>
              )}
            </div>
            <button
              type="button"
              onClick={() => dismiss(item.id)}
              className="rounded p-0.5 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
              aria-label="Dismiss notification"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
