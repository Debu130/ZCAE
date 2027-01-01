import { Sparkles, ExternalLink, Server, Smartphone, Settings2, Copy } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useAppConfig } from '../../hooks/useAppConfig';
import { useToast } from '../../hooks/useToast';
import { STANDALONE_PROVIDER_META } from '../../lib/appConfig';
import { openExternalAiHandoff } from '../../lib/channels';
import { triggerLightHaptic } from '../../lib/native';
import { cn } from '../../lib/cn';

/**
 * Material 3 segmented switch button placed prominently on the ZCAE Home page.
 * Lets the user toggle instantly between Auto AI (API/Ollama) and Manual AI (1-click ChatGPT/Gemini handoff),
 * and shows the active Operating Mode (Mode A: Connected Backend / Mode B: Standalone On-Device).
 */
export function AiBrainSwitch() {
  const { config, update } = useAppConfig();
  const { toast } = useToast();
  const navigate = useNavigate();

  const isAuto = config.aiBrainMode === 'auto';
  const isStandalone = config.operatingMode === 'standalone';
  const providerMeta = STANDALONE_PROVIDER_META[config.standaloneProvider];

  const switchBrain = async (mode: 'auto' | 'manual') => {
    if (config.aiBrainMode === mode) return;
    await triggerLightHaptic();
    update({ aiBrainMode: mode });
    toast(
      mode === 'auto' ? 'Auto AI enabled' : 'Manual AI handoff enabled',
      {
        description:
          mode === 'auto'
            ? isStandalone
              ? `Using ${providerMeta.label} directly on-device.`
              : 'Using configured backend AI Hub (Ollama / free APIs).'
            : '1-click copy & open in ChatGPT or Gemini with zero API keys.',
        variant: 'success',
      }
    );
  };

  const quickOpenManual = async (target: 'gemini' | 'chatgpt') => {
    await triggerLightHaptic();
    const prompt =
      'You are ZCAE, a sharp, ethical sales executive. Help me craft a short, friendly, high-converting WhatsApp or email outreach pitch tailored to a local business.';
    const copied = await openExternalAiHandoff(target, prompt);
    toast(
      copied ? `Copied & opening ${target === 'gemini' ? 'Gemini' : 'ChatGPT'}` : `Opening ${target}`,
      {
        description: 'Paste the prompt, generate your pitch, and paste the reply back into ZCAE.',
        variant: 'info',
      }
    );
  };

  return (
    <div className="m3-surface p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3.5">
        <div className="flex items-center gap-2">
          <div className="flex h-8 w-8 items-center justify-center rounded-full bg-accent-subtle text-gblue">
            <Sparkles className="h-4 w-4" />
          </div>
          <div>
            <p className="text-sm font-semibold text-[#1F1F1F] leading-tight">AI Brain Mode</p>
            <p className="text-[11px] text-[#5F6368]">
              {isAuto
                ? isStandalone
                  ? `Auto · ${providerMeta.label} ${config.standaloneApiKey ? '(Key saved)' : '(Needs key)'}`
                  : 'Auto · Backend AI Hub (Ollama / Free API)'
                : `Manual · 1-click ${config.manualAiTarget === 'gemini' ? 'Gemini' : 'ChatGPT'} handoff`}
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={() => navigate('/settings')}
          className="inline-flex items-center gap-1.5 rounded-full bg-surface-tonal px-3 py-1.5 text-[11px] font-medium text-[#444746] hover:bg-surface-high transition-colors"
        >
          {isStandalone ? (
            <Smartphone className="h-3.5 w-3.5 text-gblue" />
          ) : (
            <Server className="h-3.5 w-3.5 text-ggreen" />
          )}
          <span>{isStandalone ? 'On-Device (B)' : 'Connected (A)'}</span>
          <Settings2 className="h-3 w-3 text-[#5F6368]" />
        </button>
      </div>

      {/* Vibrant Material You Segmented Pill Switch */}
      <div
        role="tablist"
        aria-label="AI Brain mode switch"
        className="grid grid-cols-2 gap-1 rounded-full bg-gradient-to-r from-[#EEF2FF] to-[#F3E8FF] p-1 border border-indigo-100"
      >
        <button
          type="button"
          role="tab"
          aria-selected={isAuto}
          onClick={() => void switchBrain('auto')}
          className={cn(
            'flex items-center justify-center gap-1.5 rounded-full py-2.5 text-xs font-semibold transition-all duration-200',
            isAuto
              ? 'bg-gradient-to-r from-[#2563EB] to-[#4F46E5] text-white shadow-[0_3px_10px_rgba(37,99,235,0.28)]'
              : 'text-[#475569] hover:text-[#1E293B]'
          )}
        >
          <Sparkles className={cn('h-3.5 w-3.5', isAuto ? 'text-sky-100' : 'text-[#64748B]')} />
          <span>Auto AI (API)</span>
        </button>

        <button
          type="button"
          role="tab"
          aria-selected={!isAuto}
          onClick={() => void switchBrain('manual')}
          className={cn(
            'flex items-center justify-center gap-1.5 rounded-full py-2.5 text-xs font-semibold transition-all duration-200',
            !isAuto
              ? 'bg-gradient-to-r from-[#7C3AED] to-[#A855F7] text-white shadow-[0_3px_10px_rgba(124,58,237,0.28)]'
              : 'text-[#475569] hover:text-[#1E293B]'
          )}
        >
          <ExternalLink className={cn('h-3.5 w-3.5', !isAuto ? 'text-fuchsia-100' : 'text-[#64748B]')} />
          <span>Manual AI</span>
        </button>
      </div>

      {/* Contextual action strip */}
      {isAuto && isStandalone && !config.standaloneApiKey && (
        <div className="mt-3 flex items-center justify-between gap-2 rounded-2xl bg-accent-subtle px-3.5 py-2.5">
          <p className="text-[11px] text-accent-ink">
            Paste a free <strong>{providerMeta.label}</strong> key to activate Auto AI.
          </p>
          <button
            type="button"
            onClick={() => navigate('/settings')}
            className="shrink-0 rounded-full bg-gblue px-3 py-1 text-[11px] font-semibold text-white hover:bg-accent-hover transition-colors"
          >
            Add key
          </button>
        </div>
      )}

      {!isAuto && (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void quickOpenManual('gemini')}
            className="inline-flex flex-1 min-w-[130px] items-center justify-center gap-1.5 rounded-full bg-gblue px-3.5 py-2 text-xs font-semibold text-white hover:bg-accent-hover transition-colors"
          >
            <Copy className="h-3.5 w-3.5" />
            <span>Open Gemini</span>
          </button>
          <button
            type="button"
            onClick={() => void quickOpenManual('chatgpt')}
            className="inline-flex flex-1 min-w-[130px] items-center justify-center gap-1.5 rounded-full bg-surface-tonal border border-[#E0E2EC] px-3.5 py-2 text-xs font-semibold text-[#1F1F1F] hover:bg-surface-high transition-colors"
          >
            <Copy className="h-3.5 w-3.5" />
            <span>Open ChatGPT</span>
          </button>
        </div>
      )}
    </div>
  );
}
