import { useCallback, useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { UploadCloud, UserPlus, RefreshCw } from 'lucide-react';
import { Button } from '../components/ui/Button';
import { Skeleton } from '../components/ui/Skeleton';
import { LeadFilters, type LeadFilterState } from '../components/leads/LeadFilters';
import { LeadTable } from '../components/leads/LeadTable';
import { PdfUploadModal } from '../components/leads/PdfUploadModal';
import { ManualLeadModal } from '../components/leads/ManualLeadModal';
import { LeadDetailDrawer } from '../components/leads/LeadDetailDrawer';
import { api } from '../lib/apiClient';
import { adaptLeadFromApi, adaptServiceFromApi } from '../lib/adapters';
import type { Lead, ServiceCatalogItem } from '../types/api';

export function LeadsPage() {
  const [searchParams] = useSearchParams();
  const [leads, setLeads] = useState<Lead[]>([]);
  const [services, setServices] = useState<ServiceCatalogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [manualOpen, setManualOpen] = useState(false);
  const [selectedLead, setSelectedLead] = useState<Lead | null>(null);

  const [filters, setFilters] = useState<LeadFilterState>({
    search: searchParams.get('q') || '',
    stage: '',
    serviceId: '',
    language: '',
    optedOutOnly: false,
    duplicatesOnly: false,
    enrichedOnly: false,
  });

  const loadLeads = useCallback(async () => {
    setLoading(true);
    try {
      const [leadsRes, srvRes] = await Promise.allSettled([
        api.get<{ items: unknown[] } | unknown[]>('/leads'),
        api.get<{ items: unknown[] } | unknown[]>('/services'),
      ]);
      if (leadsRes.status === 'fulfilled' && leadsRes.value) {
        const list = Array.isArray(leadsRes.value) ? leadsRes.value : leadsRes.value.items || [];
        setLeads(list.map(adaptLeadFromApi));
      }
      if (srvRes.status === 'fulfilled' && srvRes.value) {
        const list = Array.isArray(srvRes.value) ? srvRes.value : srvRes.value.items || [];
        setServices(list.map(adaptServiceFromApi));
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadLeads();
  }, [loadLeads]);

  const filtered = useMemo(() => {
    const q = filters.search.trim().toLowerCase();
    return leads.filter((lead) => {
      if (q) {
        const hay = [
          lead.business_name,
          lead.contact_name,
          lead.email,
          lead.phone,
          lead.city,
        ]
          .filter(Boolean)
          .join(' ')
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }
      if (filters.stage && lead.stage !== filters.stage) return false;
      if (filters.serviceId) {
        const matched =
          lead.matched_service_id === filters.serviceId ||
          lead.strategy?.primary_service_id === filters.serviceId;
        if (!matched) return false;
      }
      if (filters.language && lead.preferred_language !== filters.language) return false;
      if (filters.optedOutOnly && !lead.is_opted_out) return false;
      if (filters.duplicatesOnly && !lead.is_duplicate) return false;
      if (filters.enrichedOnly && !lead.enrichment?.enriched_at) return false;
      return true;
    });
  }, [leads, filters]);

  const handleUpdated = (updated: Lead) => {
    setLeads((prev) => prev.map((l) => (l.id === updated.id ? updated : l)));
    setSelectedLead(updated);
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-xs text-slate-500">
            Showing <strong className="text-slate-900 tabular-nums">{filtered.length}</strong> of{' '}
            <span className="tabular-nums">{leads.length}</span> leads
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="ghost" size="sm" onClick={() => void loadLeads()} title="Refresh">
            <RefreshCw className="h-3.5 w-3.5" />
          </Button>
          <Button variant="outline" size="sm" onClick={() => setManualOpen(true)}>
            <UserPlus className="h-3.5 w-3.5" />
            Add Lead
          </Button>
          <Button size="sm" onClick={() => setUploadOpen(true)}>
            <UploadCloud className="h-3.5 w-3.5" />
            Upload PDF
          </Button>
        </div>
      </div>

      <LeadFilters filters={filters} services={services} onChange={setFilters} />

      {loading ? (
        <Skeleton className="h-80 w-full rounded-xl" />
      ) : (
        <LeadTable
          leads={filtered}
          onSelectLead={setSelectedLead}
          onUploadPdf={() => setUploadOpen(true)}
          onAddManual={() => setManualOpen(true)}
        />
      )}

      <PdfUploadModal
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
        onUploaded={() => void loadLeads()}
      />

      <ManualLeadModal
        open={manualOpen}
        onClose={() => setManualOpen(false)}
        onCreated={() => void loadLeads()}
      />

      <LeadDetailDrawer
        lead={selectedLead}
        open={Boolean(selectedLead)}
        onClose={() => setSelectedLead(null)}
        onUpdated={handleUpdated}
      />
    </div>
  );
}
