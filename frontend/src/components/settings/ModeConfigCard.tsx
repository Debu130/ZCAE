import { useState } from 'react';
import {
  Server,
  Smartphone,
  CheckCircle2,
  AlertCircle,
  Loader2,
  ExternalLink,
  KeyRound,
  Eye,
  EyeOff,
} from 'lucide-react';
import { useAppConfig } from '../../hooks/useAppConfig';
import { useToast } from '../../hooks/useToast';
import {
  STANDALONE_PROVIDER_META,
  type StandaloneAiProvider,
} from '../../lib/appConfig';
import { testBackendConnection } from '../../lib/apiClient';
import { openExternalUrl, triggerLightHaptic } from '../../lib/native';
import { cn } from '../../lib/cn';

export function ModeConfigCard() {
  const { config, update } = useAppConfig();
  const { toast } = useToast();
  const [urlInput, setUrlInput] = useState(config.backendUrl);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<{ ok: boolean; message: string } | null>(null);
  const [showKey, setShowKey] = useState(false);

  const isConnected = config.operatingMode === 'connected';
  const meta = STANDALONE_PROVIDER_META[config.standaloneProvider];

  const handleModeChange = async (mode: 'connected' | 'standalone') => {
    await triggerLightHaptic();
    update({ operatingMode: mode });
    toast(
      mode === 'connected' ? 'Switched to Mode A (Connected)' : 'Switched to Mode B (On-Device)',
      {
        description:
          mode === 'connected'
            ? 'Using FastAPI backend for OCR, Ollama, Gmail IMAP & Baileys.'
            : 'Running 100% locally on your phone with zero server required.',
        variant: 'success',
      }
    );
  };

  const handleTestAndSaveUrl = async () => {
    setTesting(true);
    setTestResult(null);
    const res = await testBackendConnection(urlInput);
    setTestResult(res);
    setTesting(false);
    if (res.ok) {
      update({ backendUrl: urlInput.trim(), operatingMode: 'connected' });
      toast('Backend connected', { description: res.message, variant: 'success' });
    } else {
      update({ backendUrl: urlInput.trim() });
      toast('Connection failed', { description: res.message, variant: 'error' });
    }
  };

  return (
    <div className="m3-surface p-5 space-y-5">
      <div>
        <h2 className="text-base font-semibold text-[#1F1F1F]">App Mode (A &amp; B)</h2>
        <p className="text-xs text-[#5F6368] mt-0.5">
          Choose how ZCAE runs. Switch freely anytime — your data stays separate and safe.
        </p>
      </div>

      {/* Mode A vs Mode B Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <button
          type="button"
          onClick={() => void handleModeChange('connected')}
          className={cn(
            'text-left rounded-2xl border p-4 transition-all',
            isConnected
              ? 'border-gblue bg-accent-subtle ring-1 ring-gblue/30'
              : 'border-[#E0E2EC] bg-white hover:bg-surface-tonal'
          )}
        >
          <div className="flex items-center justify-between mb-2">
            <span className="inline-flex h-9 w-9 items-center justify-center rounded-full bg-white text-gblue shadow-sm">
              <Server className="h-4 w-4" />
            </span>
            {isConnected && (
              <span className="rounded-full bg-gblue px-2.5 py-0.5 text-[10px] font-semibold text-white">
                Active
              </span>
            )}
          </div>
          <p className="text-sm font-semibold text-[#1F1F1F]">Mode A · Connected</p>
          <p className="text-[11px] text-[#5F6368] mt-1 leading-relaxed">
            Connect to your FastAPI backend for OCR, Ollama, Gmail IMAP auto-replies &amp; Baileys.
          </p>
        </button>

        <button
          type="button"
          onClick={() => void handleModeChange('standalone')}
          className={cn(
            'text-left rounded-2xl border p-4 transition-all',
            !isConnected
              ? 'border-gblue bg-accent-subtle ring-1 ring-gblue/30'
              : 'border-[#E0E2EC] bg-white hover:bg-surface-tonal'
          )}
        >
          <div className="flex items-center justify-between mb-2">
            <span className="inline-flex h-9 w-9 items-center justify-center rounded-full bg-white text-ggreen shadow-sm">
              <Smartphone className="h-4 w-4" />
            </span>
            {!isConnected && (
              <span className="rounded-full bg-gblue px-2.5 py-0.5 text-[10px] font-semibold text-white">
                Active
              </span>
            )}
          </div>
          <p className="text-sm font-semibold text-[#1F1F1F]">Mode B · On-Device</p>
          <p className="text-[11px] text-[#5F6368] mt-1 leading-relaxed">
            100% standalone phone app. Zero server setup, client-side PDF parsing &amp; direct free AI API.
          </p>
        </button>
      </div>

      {/* Mode A Config Panel */}
      {isConnected && (
        <div className="rounded-2xl bg-surface-tonal p-4 space-y-3 border border-[#E0E2EC]">
          <label className="block text-xs font-semibold text-[#1F1F1F]">
            Backend Server URL (Mode A)
          </label>
          <p className="text-[11px] text-[#5F6368]">
            Enter your Wi-Fi IP (e.g. <code className="font-mono">http://192.168.1.5:8000</code>) or HTTPS tunnel URL. Leave blank on local desktop dev.
          </p>
          <div className="flex flex-col sm:flex-row gap-2">
            <input
              type="url"
              value={urlInput}
              onChange={(e) => setUrlInput(e.target.value)}
              placeholder="http://192.168.1.5:8000"
              className="flex-1 rounded-xl border border-[#DADCE0] bg-white px-3.5 py-2.5 text-sm text-[#1F1F1F] focus:border-gblue focus:outline-none focus:ring-2 focus:ring-gblue/20"
            />
            <button
              type="button"
              onClick={() => void handleTestAndSaveUrl()}
              disabled={testing}
              className="inline-flex items-center justify-center gap-1.5 rounded-full bg-gblue px-5 py-2.5 text-xs font-semibold text-white hover:bg-accent-hover disabled:opacity-60 transition-colors"
            >
              {testing && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              <span>Test &amp; Save</span>
            </button>
          </div>
          {testResult && (
            <div
              className={cn(
                'flex items-center gap-2 rounded-xl px-3 py-2 text-xs',
                testResult.ok
                  ? 'bg-emerald-50 text-emerald-800 border border-emerald-200'
                  : 'bg-rose-50 text-rose-800 border border-rose-200'
              )}
            >
              {testResult.ok ? (
                <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
              ) : (
                <AlertCircle className="h-4 w-4 shrink-0 text-rose-600" />
              )}
              <span>{testResult.message}</span>
            </div>
          )}
        </div>
      )}

      {/* Mode B Config Panel */}
      {!isConnected && (
        <div className="rounded-2xl bg-surface-tonal p-4 space-y-3.5 border border-[#E0E2EC]">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <KeyRound className="h-4 w-4 text-gblue" />
              <span className="text-xs font-semibold text-[#1F1F1F]">
                Free AI API Key (for Auto AI on-device)
              </span>
            </div>
            {meta.keyUrl && (
              <button
                type="button"
                onClick={() => void openExternalUrl(meta.keyUrl)}
                className="inline-flex items-center gap-1 text-[11px] font-semibold text-gblue hover:underline"
              >
                <span>Get free key</span>
                <ExternalLink className="h-3 w-3" />
              </button>
            )}
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
            {(['gemini', 'groq', 'openrouter', 'custom'] as StandaloneAiProvider[]).map((prov) => (
              <button
                key={prov}
                type="button"
                onClick={() => update({ standaloneProvider: prov })}
                className={cn(
                  'rounded-full px-3 py-2 text-xs font-semibold border transition-colors',
                  config.standaloneProvider === prov
                    ? 'bg-gblue text-white border-gblue'
                    : 'bg-white text-[#444746] border-[#DADCE0] hover:bg-surface-high'
                )}
              >
                {prov === 'gemini'
                  ? 'Gemini'
                  : prov === 'groq'
                    ? 'Groq'
                    : prov === 'openrouter'
                      ? 'OpenRouter'
                      : 'Custom'}
              </button>
            ))}
          </div>

          <div className="relative">
            <input
              type={showKey ? 'text' : 'password'}
              value={config.standaloneApiKey}
              onChange={(e) => update({ standaloneApiKey: e.target.value })}
              placeholder={`Paste your free ${meta.label} API key`}
              className="w-full rounded-xl border border-[#DADCE0] bg-white px-3.5 py-2.5 pr-10 text-sm text-[#1F1F1F] focus:border-gblue focus:outline-none focus:ring-2 focus:ring-gblue/20"
            />
            <button
              type="button"
              onClick={() => setShowKey((s) => !s)}
              className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[#5F6368] p-1"
              aria-label="Toggle API key visibility"
            >
              {showKey ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
            </button>
          </div>

          {config.standaloneProvider === 'custom' && (
            <input
              type="url"
              value={config.standaloneCustomBaseUrl}
              onChange={(e) => update({ standaloneCustomBaseUrl: e.target.value })}
              placeholder="Base URL (e.g. https://api.example.com/v1)"
              className="w-full rounded-xl border border-[#DADCE0] bg-white px-3.5 py-2.5 text-sm text-[#1F1F1F] focus:border-gblue focus:outline-none focus:ring-2 focus:ring-gblue/20"
            />
          )}

          <input
            type="text"
            value={config.standaloneModel}
            onChange={(e) => update({ standaloneModel: e.target.value })}
            placeholder={`Model (default: ${meta.defaultModel})`}
            className="w-full rounded-xl border border-[#DADCE0] bg-white px-3.5 py-2.5 text-sm text-[#1F1F1F] focus:border-gblue focus:outline-none focus:ring-2 focus:ring-gblue/20"
          />

          <p className="text-[11px] text-[#5F6368]">
            Stored locally on this device only. No key? Simply flip the <strong>Manual AI</strong> switch on Home to use ChatGPT or Gemini with 1 tap.
          </p>
        </div>
      )}
    </div>
  );
}
