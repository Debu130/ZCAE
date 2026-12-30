import { useCallback, useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ShieldCheck, RefreshCw } from 'lucide-react';
import { Tabs } from '../components/ui/Tabs';
import { Button } from '../components/ui/Button';
import { Skeleton } from '../components/ui/Skeleton';
import { EmptyState } from '../components/ui/EmptyState';
import { ApprovalList } from '../components/approvals/ApprovalList';
import { ApprovalEditor } from '../components/approvals/ApprovalEditor';
import { useToast } from '../hooks/useToast';
import { api } from '../lib/apiClient';
import { adaptApprovalFromApi, adaptLeadFromApi } from '../lib/adapters';
import type { ApprovalCategory, ApprovalItem, Lead } from '../types/api';

type FilterTab = 'all' | ApprovalCategory;

export function ApprovalsPage() {
  const { toast } = useToast();
  const [searchParams] = useSearchParams();
  const [items, setItems] = useState<ApprovalItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState<FilterTab>('all');
  const [selectedId, setSelectedId] = useState<string | null>(searchParams.get('id'));

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [approvalsRes, leadsRes] = await Promise.allSettled([
        api.get<{ items: unknown[] } | unknown[]>('/approvals', { status: 'pending' }),
        api.get<{ items: unknown[] } | unknown[]>('/leads'),
      ]);
      const leadMap = new Map<string, Lead>();
      if (leadsRes.status === 'fulfilled' && leadsRes.value) {
        const rawLeads = Array.isArray(leadsRes.value) ? leadsRes.value : leadsRes.value.items || [];
        for (const l of rawLeads.map(adaptLeadFromApi)) {
          leadMap.set(l.id, l);
        }
      }
      if (approvalsRes.status === 'fulfilled' && approvalsRes.value) {
        const rawList = Array.isArray(approvalsRes.value)
          ? approvalsRes.value
          : approvalsRes.value.items || [];
        const list = rawList.map((row) => adaptApprovalFromApi(row, leadMap));
        setItems(list);
        setSelectedId((prev) => prev || list[0]?.id || null);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const counts = useMemo(() => {
    const map: Record<FilterTab, number> = {
      all: items.length,
      initial_outreach: 0,
      pricing_discount: 0,
      contract_proposal: 0,
      escalated_objection: 0,
    };
    for (const it of items) {
      if (it.category in map) map[it.category] += 1;
    }
    return map;
  }, [items]);

  const filtered = useMemo(
    () => (tab === 'all' ? items : items.filter((it) => it.category === tab)),
    [items, tab]
  );

  const selected = useMemo(
    () => filtered.find((it) => it.id === selectedId) || filtered[0] || null,
    [filtered, selectedId]
  );

  const handleApprove = async (id: string) => {
    setBusy(true);
    try {
      await api.post(`/approvals/${encodeURIComponent(id)}/approve`, {});
      toast('Approved & queued for sending', { variant: 'success' });
      await load();
    } catch (err) {
      toast('Approve failed', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setBusy(false);
    }
  };

  const handleEditApprove = async (id: string, subject: string, body: string) => {
    setBusy(true);
    try {
      await api.post(`/approvals/${encodeURIComponent(id)}/edit-approve`, {
        subject: subject || null,
        body,
      });
      toast('Edits saved & approved', { variant: 'success' });
      await load();
    } catch (err) {
      toast('Edit & approve failed', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setBusy(false);
    }
  };

  const handleReject = async (id: string, reason: string) => {
    setBusy(true);
    try {
      await api.post(`/approvals/${encodeURIComponent(id)}/reject`, {
        note: reason || null,
      });
      toast('Draft rejected', { variant: 'info' });
      await load();
    } catch (err) {
      toast('Reject failed', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Tabs
          value={tab}
          onChange={setTab}
          options={[
            { value: 'all', label: 'All', count: counts.all },
            { value: 'initial_outreach', label: 'Initial Outreach', count: counts.initial_outreach },
            { value: 'pricing_discount', label: 'Pricing & Discounts', count: counts.pricing_discount },
            { value: 'contract_proposal', label: 'Contracts / Proposals', count: counts.contract_proposal },
            { value: 'escalated_objection', label: 'Escalated Objections', count: counts.escalated_objection },
          ]}
        />
        <Button variant="ghost" size="sm" onClick={() => void load()}>
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </Button>
      </div>

      {loading ? (
        <Skeleton className="h-[460px] w-full rounded-xl" />
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={<ShieldCheck className="h-5 w-5" />}
          title="Approval queue is clear"
          description="Initial outreach drafts, pricing/discount proposals, contracts, and escalated objections will appear here for human sign-off."
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="lg:col-span-4">
            <ApprovalList
              items={filtered}
              selectedId={selected?.id || null}
              onSelect={(it) => setSelectedId(it.id)}
            />
          </div>
          <div className="lg:col-span-8">
            {selected && (
              <ApprovalEditor
                item={selected}
                busy={busy}
                onApprove={handleApprove}
                onEditApprove={handleEditApprove}
                onReject={handleReject}
              />
            )}
          </div>
        </div>
      )}
    </div>
  );
}
