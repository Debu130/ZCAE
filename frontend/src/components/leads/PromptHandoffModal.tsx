import { useEffect, useState } from 'react';
import { Copy, ExternalLink, Sparkles, Import } from 'lucide-react';
import { Dialog } from '../ui/Dialog';
import { Button } from '../ui/Button';
import { FieldLabel, Select, Textarea } from '../ui/Input';
import { useToast } from '../../hooks/useToast';
import { api } from '../../lib/apiClient';
import { copyTextToClipboard, openExternalAiHandoff } from '../../lib/channels';
import type { ManualHandoffResult } from '../../types/api';

interface PromptHandoffModalProps {
  open: boolean;
  onClose: () => void;
  leadId: string;
  leadName: string;
  onImported?: () => void;
}

export function PromptHandoffModal({
  open,
  onClose,
  leadId,
  leadName,
  onImported,
}: PromptHandoffModalProps) {
  const { toast } = useToast();
  const [task, setTask] = useState<'strategy' | 'pitch' | 'objection_reply'>('strategy');
  const [loadingPrompt, setLoadingPrompt] = useState(false);
  const [handoff, setHandoff] = useState<ManualHandoffResult | null>(null);
  const [pasteBack, setPasteBack] = useState('');
  const [importing, setImporting] = useState(false);

  const buildPrompt = async (selectedTask: typeof task) => {
    setLoadingPrompt(true);
    try {
      const taskType =
        selectedTask === 'pitch'
          ? 'initial_outreach'
          : selectedTask === 'objection_reply'
            ? 'reply'
            : 'strategy';
      const res = await api.post<{
        prompt: string;
        chatgpt_url: string;
        gemini_url: string;
        lead_id?: string | null;
        task_type?: string;
        task?: string;
      }>('/ai/manual-handoff/build', {
        lead_id: leadId,
        task_type: taskType,
      });
      setHandoff({
        prompt: res.prompt,
        chatgpt_url: res.chatgpt_url,
        gemini_url: res.gemini_url,
        lead_id: res.lead_id,
        task: res.task_type || res.task || taskType,
      });
    } catch (err) {
      toast('Could not build handoff prompt', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setLoadingPrompt(false);
    }
  };

  useEffect(() => {
    if (open && leadId) {
      void buildPrompt(task);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, leadId]);

  const handleOpen = async (target: 'chatgpt' | 'gemini') => {
    if (!handoff?.prompt) return;
    const copied = await openExternalAiHandoff(
      target,
      handoff.prompt,
      target === 'chatgpt' ? handoff.chatgpt_url : handoff.gemini_url
    );
    toast(
      copied
        ? `Prompt copied! Opening ${target === 'chatgpt' ? 'ChatGPT' : 'Gemini'}...`
        : `Opened ${target === 'chatgpt' ? 'ChatGPT' : 'Gemini'} (copy prompt manually)`,
      { variant: 'success' }
    );
  };

  const handleImport = async () => {
    if (!pasteBack.trim()) {
      toast('Paste the AI response first', { variant: 'warning' });
      return;
    }
    setImporting(true);
    try {
      await api.post('/ai/manual-handoff/import', {
        lead_id: leadId,
        channel: 'gmail',
        raw_response: pasteBack.trim(),
      });
      toast('AI response imported cleanly', { variant: 'success' });
      setPasteBack('');
      onImported?.();
      onClose();
    } catch (err) {
      toast('Failed to import response', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setImporting(false);
    }
  };

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={`Manual AI Handoff — ${leadName}`}
      description="Zero-cost, ToS-safe workflow: copy the prompt, run it in ChatGPT or Gemini web, and paste the reply back here."
      size="lg"
      footer={
        <Button variant="outline" size="sm" onClick={onClose}>
          Close
        </Button>
      }
    >
      <div className="space-y-4">
        <div className="flex flex-wrap items-end gap-3">
          <div className="w-56">
            <FieldLabel htmlFor="handoff-task">Task</FieldLabel>
            <Select
              id="handoff-task"
              value={task}
              onChange={(e) => {
                const next = e.target.value as typeof task;
                setTask(next);
                void buildPrompt(next);
              }}
            >
              <option value="strategy">Generate Sales Strategy</option>
              <option value="pitch">Draft Initial Pitch</option>
              <option value="objection_reply">Handle Objection Reply</option>
            </Select>
          </div>
          <Button
            size="sm"
            variant="outline"
            loading={loadingPrompt}
            onClick={() => void buildPrompt(task)}
          >
            <Sparkles className="h-3.5 w-3.5" />
            Rebuild Prompt
          </Button>
        </div>

        <div>
          <FieldLabel htmlFor="handoff-prompt" hint="Ready to copy">
            Generated Prompt
          </FieldLabel>
          <Textarea
            id="handoff-prompt"
            readOnly
            rows={7}
            value={handoff?.prompt || ''}
            placeholder={loadingPrompt ? 'Building prompt from lead & playbook...' : 'No prompt available.'}
            className="font-mono text-xs bg-slate-50"
          />
          <div className="mt-2.5 flex flex-wrap gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={!handoff?.prompt}
              onClick={async () => {
                if (!handoff?.prompt) return;
                await copyTextToClipboard(handoff.prompt);
                toast('Prompt copied to clipboard', { variant: 'success' });
              }}
            >
              <Copy className="h-3.5 w-3.5" />
              Copy Prompt
            </Button>
            <Button
              size="sm"
              disabled={!handoff?.prompt}
              onClick={() => void handleOpen('chatgpt')}
            >
              <ExternalLink className="h-3.5 w-3.5" />
              Copy & Open in ChatGPT
            </Button>
            <Button
              size="sm"
              variant="secondary"
              disabled={!handoff?.prompt}
              onClick={() => void handleOpen('gemini')}
            >
              <ExternalLink className="h-3.5 w-3.5" />
              Copy & Open in Gemini
            </Button>
          </div>
        </div>

        <div className="border-t border-slate-100 pt-4">
          <FieldLabel htmlFor="handoff-import" hint="JSON or plain text">
            Paste Response Back to Import
          </FieldLabel>
          <Textarea
            id="handoff-import"
            rows={5}
            value={pasteBack}
            onChange={(e) => setPasteBack(e.target.value)}
            placeholder="Paste the response from ChatGPT / Gemini here..."
          />
          <div className="mt-2 flex justify-end">
            <Button size="sm" loading={importing} onClick={() => void handleImport()}>
              <Import className="h-3.5 w-3.5" />
              Import Into Lead Record
            </Button>
          </div>
        </div>
      </div>
    </Dialog>
  );
}
