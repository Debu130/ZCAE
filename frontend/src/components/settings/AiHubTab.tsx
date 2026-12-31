import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowDown, ArrowUp, CheckCircle2, Play, Save, XCircle } from 'lucide-react';
import { Button } from '../ui/Button';
import { Badge } from '../ui/Badge';
import { Card, CardContent } from '../ui/Card';
import { FieldLabel, Input, Switch } from '../ui/Input';
import { ChatGptConnectCard } from '../ai/ChatGptConnectCard';
import { useToast } from '../../hooks/useToast';
import { api } from '../../lib/apiClient';
import { adaptAiProvidersFromApi } from '../../lib/adapters';
import type { AiProviderConfig } from '../../types/api';

export function AiHubTab() {
  const { toast } = useToast();
  const navigate = useNavigate();
  const [providers, setProviders] = useState<AiProviderConfig[]>([]);
  const [apiKeys, setApiKeys] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testingName, setTestingName] = useState<string | null>(null);

  const load = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const res = await api.get<unknown>('/ai/providers');
      const list = adaptAiProvidersFromApi(res);
      setProviders(
        [...list]
          .filter((p) => p.name !== 'chatgpt_oauth')
          .sort((a, b) => a.priority - b.priority)
      );
    } finally {
      if (!silent) setLoading(false);
    }
  }, []);

  const handleChatGptStatusChange = useCallback(() => {
    void load(true);
  }, [load]);

  useEffect(() => {
    void load();
  }, [load]);

  const move = (index: number, delta: -1 | 1) => {
    const target = index + delta;
    if (target < 0 || target >= providers.length) return;
    const copy = [...providers];
    const [item] = copy.splice(index, 1);
    copy.splice(target, 0, item);
    setProviders(copy.map((p, i) => ({ ...p, priority: i + 1 })));
  };

  const updateProvider = (index: number, patch: Partial<AiProviderConfig>) => {
    setProviders((prev) => prev.map((p, i) => (i === index ? { ...p, ...patch } : p)));
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      const enabledProviders = providers.filter((p) => p.enabled && p.name !== 'manual_handoff');
      if (enabledProviders.length === 0) {
        toast('Enable at least one AI provider before saving', { variant: 'warning' });
        setSaving(false);
        return;
      }
      const fallbackOrder = enabledProviders.map((p) =>
        p.name === 'openai_compatible' ? 'custom_openai' : p.name || p.type
      );
      const body: Record<string, unknown> = {
        fallback_order: fallbackOrder,
      };
      const keysPatch: Record<string, string> = {};
      for (const p of providers) {
        const keyName = p.name === 'openai_compatible' ? 'custom_openai' : p.name || p.type;
        if (keyName === 'ollama') {
          if (p.base_url) body.ollama_base_url = p.base_url;
          if (p.model) body.ollama_model = p.model;
        } else if (keyName === 'gemini' && p.model) {
          body.gemini_model = p.model;
        } else if (keyName === 'groq' && p.model) {
          body.groq_model = p.model;
        } else if (keyName === 'openrouter' && p.model) {
          body.openrouter_model = p.model;
        } else if (keyName === 'custom_openai') {
          if (p.base_url) body.custom_openai_base_url = p.base_url;
          if (p.model) body.custom_openai_model = p.model;
        }
        const enteredKey = apiKeys[p.name] || apiKeys[p.type];
        if (enteredKey) keysPatch[keyName] = enteredKey;
      }
      if (Object.keys(keysPatch).length > 0) {
        body.api_keys = keysPatch;
      }
      await api.put('/ai/providers', body);
      setApiKeys({});
      toast('AI Hub fallback chain saved', { variant: 'success' });
      await load(true);
    } catch (err) {
      toast('Failed to save AI providers', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async (p: AiProviderConfig) => {
    const key = p.name === 'openai_compatible' ? 'custom_openai' : p.name || p.type;
    setTestingName(key);
    try {
      const res = await api.post<{ ok: boolean; latency_ms?: number; message?: string; error?: string }>(
        `/ai/providers/${encodeURIComponent(key)}/test`,
        {}
      );
      if (res.ok) {
        toast(`${p.label || key} reachable (${res.latency_ms ?? 0}ms)`, { variant: 'success' });
      } else {
        toast(`${p.label || key} test failed`, {
          description: res.message || res.error,
          variant: 'warning',
        });
      }
      await load(true);
    } catch (err) {
      toast(`${p.label || key} test failed`, {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setTestingName(null);
    }
  };

  if (loading) {
    return <p className="text-xs text-slate-500">Loading AI Hub providers...</p>;
  }

  return (
    <div className="space-y-4">
      {/* Official ChatGPT OAuth Connection Card (zero API keys) */}
      <ChatGptConnectCard
        onOpenChat={() => navigate('/chat')}
        onStatusChange={handleChatGptStatusChange}
      />

      <div className="flex flex-wrap items-center justify-between gap-2 pt-2">
        <p className="text-xs text-slate-600">
          Priority-ordered fallback chain for automated workers: local <strong>Ollama</strong> runs
          first by default, falling back to Gemini, Groq, OpenRouter, custom OpenAI-compatible
          endpoints, or 1-click manual handoff.
        </p>
        <Button size="sm" loading={saving} onClick={() => void handleSave()}>
          <Save className="h-3.5 w-3.5" /> Save Chain
        </Button>
      </div>

      {providers.length === 0 ? (
        <Card>
          <CardContent className="text-center text-xs text-slate-500">
            No AI providers returned by <code className="font-mono">GET /api/ai/providers</code>.
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-3">
          {providers.map((p, idx) => {
            const pKey = p.name || p.type;
            const needsKey =
              p.type !== 'ollama' && p.type !== 'manual_handoff' && p.type !== 'chatgpt_oauth';
            const baseUrlPlaceholder =
              p.type === 'ollama'
                ? 'http://127.0.0.1:11434'
                : p.type === 'custom_openai' || p.type === 'openai_compatible'
                  ? 'https://your-endpoint.example/v1'
                  : 'Default provider endpoint';
            return (
              <Card key={pKey}>
                <CardContent className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      <span className="flex h-6 w-6 items-center justify-center rounded-full bg-accent-subtle text-xs font-bold text-gblue tabular-nums">
                        {idx + 1}
                      </span>
                      <div>
                        <p className="text-sm font-semibold text-slate-900">
                          {p.label || p.name}
                        </p>
                        <p className="text-[11px] text-slate-400 font-mono">{p.type}</p>
                      </div>
                      {p.has_api_key && (
                        <Badge variant="success">
                          Key configured{p.api_key_hint ? ` ••••${p.api_key_hint}` : ''}
                        </Badge>
                      )}
                      {p.last_test_ok === true && (
                        <Badge variant="success">
                          <CheckCircle2 className="h-3 w-3" /> {p.last_test_latency_ms ?? 0}ms
                        </Badge>
                      )}
                      {p.last_test_ok === false && (
                        <Badge variant="danger" title={p.last_test_error || undefined}>
                          <XCircle className="h-3 w-3" /> Failed
                        </Badge>
                      )}
                    </div>

                    <div className="flex items-center gap-2">
                      <Button
                        size="xs"
                        variant="ghost"
                        disabled={idx === 0}
                        onClick={() => move(idx, -1)}
                        title="Move up"
                        aria-label={`Move ${p.label || pKey} up`}
                      >
                        <ArrowUp className="h-3.5 w-3.5" />
                      </Button>
                      <Button
                        size="xs"
                        variant="ghost"
                        disabled={idx === providers.length - 1}
                        onClick={() => move(idx, 1)}
                        title="Move down"
                        aria-label={`Move ${p.label || pKey} down`}
                      >
                        <ArrowDown className="h-3.5 w-3.5" />
                      </Button>
                      <Button
                        size="xs"
                        variant="outline"
                        loading={testingName === pKey}
                        onClick={() => void handleTest(p)}
                      >
                        <Play className="h-3 w-3" /> Test
                      </Button>
                      <Switch
                        checked={p.enabled}
                        onChange={(val) => updateProvider(idx, { enabled: val })}
                        aria-label={`Toggle ${p.label || pKey}`}
                      />
                    </div>
                  </div>

                  {p.type !== 'manual_handoff' && (
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                      <div>
                        <FieldLabel>Model</FieldLabel>
                        <Input
                          value={p.model || ''}
                          onChange={(e) => updateProvider(idx, { model: e.target.value })}
                          placeholder="e.g. llama3.1 / gemini-2.0-flash"
                        />
                      </div>
                      <div>
                        <FieldLabel>Base URL</FieldLabel>
                        <Input
                          value={p.base_url || ''}
                          onChange={(e) => updateProvider(idx, { base_url: e.target.value })}
                          placeholder={baseUrlPlaceholder}
                        />
                      </div>
                      {needsKey && (
                        <div>
                          <FieldLabel hint="Write-only, encrypted at rest">
                            API Key {p.has_api_key ? '(leave blank to keep)' : ''}
                          </FieldLabel>
                          <Input
                            type="password"
                            value={apiKeys[pKey] || ''}
                            onChange={(e) =>
                              setApiKeys((prev) => ({ ...prev, [pKey]: e.target.value }))
                            }
                            placeholder={p.has_api_key ? '••••••••••••' : 'Paste API key'}
                          />
                        </div>
                      )}
                    </div>
                  )}
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
