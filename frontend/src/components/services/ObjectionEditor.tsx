import { Plus, Trash2 } from 'lucide-react';
import { Button } from '../ui/Button';
import { FieldLabel, Input, Switch, Textarea } from '../ui/Input';
import type { ObjectionScript } from '../../types/api';

interface ObjectionEditorProps {
  scripts: ObjectionScript[];
  onChange: (scripts: ObjectionScript[]) => void;
}

export function ObjectionEditor({ scripts, onChange }: ObjectionEditorProps) {
  const addScript = () => {
    onChange([
      ...scripts,
      {
        id: `obj-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
        objection: '',
        response: '',
        requires_approval: false,
      },
    ]);
  };

  const update = (id: string, patch: Partial<ObjectionScript>) => {
    onChange(scripts.map((s) => (s.id === id ? { ...s, ...patch } : s)));
  };

  const remove = (id: string) => {
    onChange(scripts.filter((s) => s.id !== id));
  };

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold text-slate-800">
          FAQ / Objection Handling Scripts ({scripts.length})
        </span>
        <Button size="xs" variant="outline" onClick={addScript}>
          <Plus className="h-3 w-3" /> Add Script
        </Button>
      </div>

      {scripts.length === 0 ? (
        <p className="rounded-lg border border-dashed border-slate-200 bg-slate-50 p-4 text-center text-xs text-slate-500">
          No scripts added yet. Add common objections like “Too expensive” or “Send details on WhatsApp”.
        </p>
      ) : (
        <div className="space-y-3">
          {scripts.map((sc, idx) => (
            <div
              key={sc.id || idx}
              className="space-y-2.5 rounded-lg border border-slate-200 bg-slate-50/70 p-3"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex-1">
                  <FieldLabel>Objection / Question</FieldLabel>
                  <Input
                    value={sc.objection}
                    placeholder="e.g. Price is too high"
                    onChange={(e) => update(sc.id, { objection: e.target.value })}
                  />
                </div>
                <button
                  type="button"
                  onClick={() => remove(sc.id)}
                  className="mt-5 rounded p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"
                  aria-label="Remove script"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
              <div>
                <FieldLabel>Playbook Counter-Response</FieldLabel>
                <Textarea
                  rows={2}
                  value={sc.response}
                  placeholder="Value-focused rebuttal or next step..."
                  onChange={(e) => update(sc.id, { response: e.target.value })}
                />
              </div>
              <Switch
                checked={sc.requires_approval}
                onChange={(val) => update(sc.id, { requires_approval: val })}
                label="Require human approval before sending this counter"
              />
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
