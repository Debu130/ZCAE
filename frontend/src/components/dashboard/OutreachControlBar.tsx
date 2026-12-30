import { useState } from 'react';
import { Pause, Play, Square, SlidersHorizontal, Check } from 'lucide-react';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { Dialog } from '../ui/Dialog';
import { Input, FieldLabel } from '../ui/Input';
import type { OutreachEngineState } from '../../types/api';

interface OutreachControlBarProps {
  engineState: OutreachEngineState;
  dailyGmailCap: number;
  dailyBaileysCap: number;
  sentToday: number;
  busy: boolean;
  onChangeState: (next: OutreachEngineState) => Promise<void>;
  onUpdateCaps: (gmailCap: number, baileysCap: number) => Promise<void>;
}

export function OutreachControlBar({
  engineState,
  dailyGmailCap,
  dailyBaileysCap,
  sentToday,
  busy,
  onChangeState,
  onUpdateCaps,
}: OutreachControlBarProps) {
  const [confirmStop, setConfirmStop] = useState(false);
  const [editingCaps, setEditingCaps] = useState(false);
  const [gmailInput, setGmailInput] = useState(String(dailyGmailCap));
  const [baileysInput, setBaileysInput] = useState(String(dailyBaileysCap));

  const openCaps = () => {
    setGmailInput(String(dailyGmailCap));
    setBaileysInput(String(dailyBaileysCap));
    setEditingCaps(true);
  };

  const handleSaveCaps = async () => {
    const g = Math.max(1, Number(gmailInput) || dailyGmailCap);
    const b = Math.max(1, Number(baileysInput) || dailyBaileysCap);
    await onUpdateCaps(g, b);
    setEditingCaps(false);
  };

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-card">
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2">
            <span className="text-xs font-semibold text-slate-700">Outreach Engine</span>
            <Badge
              variant={
                engineState === 'running'
                  ? 'success'
                  : engineState === 'paused'
                  ? 'warning'
                  : 'neutral'
              }
              size="md"
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  engineState === 'running'
                    ? 'bg-emerald-500 animate-pulse'
                    : engineState === 'paused'
                    ? 'bg-amber-500'
                    : 'bg-slate-400'
                }`}
              />
              {engineState === 'running'
                ? 'Running'
                : engineState === 'paused'
                ? 'Paused'
                : 'Stopped'}
            </Badge>
          </div>

          <div className="hidden h-4 w-px bg-slate-200 sm:block" />

          <div className="flex items-center gap-3 text-xs text-slate-600 tabular-nums">
            <span>
              Sent today: <strong className="text-slate-900">{sentToday}</strong>
            </span>
            <span>
              Gmail cap: <strong className="text-slate-900">{dailyGmailCap}/day</strong>
            </span>
            <span className="hidden sm:inline">
              Baileys cap: <strong className="text-slate-900">{dailyBaileysCap}/day</strong>
            </span>
            <button
              type="button"
              onClick={openCaps}
              className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium text-indigo-600 hover:bg-indigo-50"
            >
              <SlidersHorizontal className="h-3 w-3" />
              Edit Caps
            </button>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {engineState === 'running' ? (
            <Button
              variant="outline"
              size="sm"
              loading={busy}
              onClick={() => void onChangeState('paused')}
            >
              <Pause className="h-3.5 w-3.5 text-amber-600" />
              Pause
            </Button>
          ) : (
            <Button
              variant="success"
              size="sm"
              loading={busy}
              onClick={() => void onChangeState('running')}
            >
              <Play className="h-3.5 w-3.5" />
              Resume
            </Button>
          )}
          <Button
            variant="outline"
            size="sm"
            disabled={busy || engineState === 'stopped'}
            onClick={() => setConfirmStop(true)}
            className="text-rose-600 hover:bg-rose-50 hover:text-rose-700 border-rose-200"
          >
            <Square className="h-3.5 w-3.5" />
            Stop All
          </Button>
        </div>
      </div>

      <Dialog
        open={confirmStop}
        onClose={() => setConfirmStop(false)}
        title="Stop all autonomous outreach?"
        description="This immediately halts scheduled follow-ups and automated sends. You can resume anytime."
        size="sm"
        footer={
          <>
            <Button variant="outline" size="sm" onClick={() => setConfirmStop(false)}>
              Cancel
            </Button>
            <Button
              variant="danger"
              size="sm"
              loading={busy}
              onClick={async () => {
                await onChangeState('stopped');
                setConfirmStop(false);
              }}
            >
              Confirm Stop All
            </Button>
          </>
        }
      >
        <p className="text-xs text-slate-600 leading-relaxed">
          Leads already in the Approval Queue and incoming replies will remain safely stored in
          SQLite. Manual click-to-chat (<code className="font-mono">wa.me</code>) and email drafts
          stay available.
        </p>
      </Dialog>

      <Dialog
        open={editingCaps}
        onClose={() => setEditingCaps(false)}
        title="Edit Daily Outreach Caps"
        description="Relaxed defaults — Gmail-safe rate warnings stay non-blocking."
        size="sm"
        footer={
          <>
            <Button variant="outline" size="sm" onClick={() => setEditingCaps(false)}>
              Cancel
            </Button>
            <Button size="sm" loading={busy} onClick={() => void handleSaveCaps()}>
              <Check className="h-3.5 w-3.5" />
              Save Caps
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          <div>
            <FieldLabel htmlFor="cap-gmail">Daily Gmail Cap</FieldLabel>
            <Input
              id="cap-gmail"
              type="number"
              min={1}
              max={2000}
              value={gmailInput}
              onChange={(e) => setGmailInput(e.target.value)}
            />
          </div>
          <div>
            <FieldLabel htmlFor="cap-baileys">Daily Baileys Sidecar Cap</FieldLabel>
            <Input
              id="cap-baileys"
              type="number"
              min={1}
              max={500}
              value={baileysInput}
              onChange={(e) => setBaileysInput(e.target.value)}
            />
          </div>
        </div>
      </Dialog>
    </>
  );
}
