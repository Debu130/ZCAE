import { useCallback, useEffect, useState } from 'react';
import { Briefcase, Plus, RefreshCw } from 'lucide-react';
import { Button } from '../components/ui/Button';
import { Skeleton } from '../components/ui/Skeleton';
import { EmptyState } from '../components/ui/EmptyState';
import { Dialog } from '../components/ui/Dialog';
import { ServiceCard } from '../components/services/ServiceCard';
import { ServiceEditorModal } from '../components/services/ServiceEditorModal';
import { useToast } from '../hooks/useToast';
import { api } from '../lib/apiClient';
import { adaptServiceFromApi } from '../lib/adapters';
import type { ServiceCatalogItem } from '../types/api';

export function ServicesPage() {
  const { toast } = useToast();
  const [services, setServices] = useState<ServiceCatalogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [editorOpen, setEditorOpen] = useState(false);
  const [editing, setEditing] = useState<ServiceCatalogItem | null>(null);
  const [deleting, setDeleting] = useState<ServiceCatalogItem | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.get<{ items: unknown[] } | unknown[]>('/services');
      const list = Array.isArray(res) ? res : res.items || [];
      setServices(list.map(adaptServiceFromApi));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const confirmDelete = async () => {
    if (!deleting) return;
    try {
      await api.delete(`/services/${encodeURIComponent(deleting.id)}`);
      toast(`Deleted "${deleting.name}"`, { variant: 'info' });
      setDeleting(null);
      await load();
    } catch (err) {
      toast('Delete failed', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs text-slate-500">
          Editable Service Catalog & Negotiation Playbook — dual-currency INR/USD pricing, floor
          guardrails, and objection scripts.
        </p>
        <div className="flex items-center gap-2">
          <Button variant="ghost" size="sm" onClick={() => void load()}>
            <RefreshCw className="h-3.5 w-3.5" />
          </Button>
          <Button
            size="sm"
            onClick={() => {
              setEditing(null);
              setEditorOpen(true);
            }}
          >
            <Plus className="h-3.5 w-3.5" />
            Add Custom Service
          </Button>
        </div>
      </div>

      {loading ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
          {Array.from({ length: 8 }).map((_, i) => (
            <Skeleton key={i} className="h-52 rounded-xl" />
          ))}
        </div>
      ) : services.length === 0 ? (
        <EmptyState
          icon={<Briefcase className="h-5 w-5" />}
          title="No services loaded"
          description="Connect the backend API to load the 8 default service categories, or add a custom service."
          action={
            <Button
              size="sm"
              onClick={() => {
                setEditing(null);
                setEditorOpen(true);
              }}
            >
              <Plus className="h-3.5 w-3.5" /> Add Custom Service
            </Button>
          }
        />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
          {services.map((srv) => (
            <ServiceCard
              key={srv.id}
              service={srv}
              onEdit={(s) => {
                setEditing(s);
                setEditorOpen(true);
              }}
              onDelete={setDeleting}
            />
          ))}
        </div>
      )}

      <ServiceEditorModal
        open={editorOpen}
        service={editing}
        onClose={() => setEditorOpen(false)}
        onSaved={() => void load()}
      />

      <Dialog
        open={Boolean(deleting)}
        onClose={() => setDeleting(null)}
        title={`Delete "${deleting?.name}"?`}
        description="This removes the custom service from your playbook."
        size="sm"
        footer={
          <>
            <Button variant="outline" size="sm" onClick={() => setDeleting(null)}>
              Cancel
            </Button>
            <Button variant="danger" size="sm" onClick={() => void confirmDelete()}>
              Delete
            </Button>
          </>
        }
      >
        <p className="text-xs text-slate-600">
          Existing leads keep their historical notes, but future strategy generation will no longer
          match this service.
        </p>
      </Dialog>
    </div>
  );
}
