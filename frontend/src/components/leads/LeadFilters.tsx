import { Search } from 'lucide-react';
import { Input, Select } from '../ui/Input';
import { STAGE_LABELS } from '../../lib/format';
import type { DealStage, ServiceCatalogItem } from '../../types/api';

export interface LeadFilterState {
  search: string;
  stage: string;
  serviceId: string;
  language: string;
  optedOutOnly: boolean;
  duplicatesOnly: boolean;
  enrichedOnly: boolean;
}

interface LeadFiltersProps {
  filters: LeadFilterState;
  services: ServiceCatalogItem[];
  onChange: (next: LeadFilterState) => void;
}

export function LeadFilters({ filters, services, onChange }: LeadFiltersProps) {
  const update = <K extends keyof LeadFilterState>(key: K, value: LeadFilterState[K]) =>
    onChange({ ...filters, [key]: value });

  return (
    <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-3.5 shadow-card">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div className="relative">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
          <Input
            type="search"
            placeholder="Search business, email, phone..."
            value={filters.search}
            onChange={(e) => update('search', e.target.value)}
            className="pl-8"
          />
        </div>

        <Select value={filters.stage} onChange={(e) => update('stage', e.target.value)}>
          <option value="">All Stages</option>
          {(Object.keys(STAGE_LABELS) as DealStage[]).map((stage) => (
            <option key={stage} value={stage}>
              {STAGE_LABELS[stage]}
            </option>
          ))}
        </Select>

        <Select value={filters.serviceId} onChange={(e) => update('serviceId', e.target.value)}>
          <option value="">All Services</option>
          {services.map((srv) => (
            <option key={srv.id} value={srv.id}>
              {srv.name}
            </option>
          ))}
        </Select>

        <Select value={filters.language} onChange={(e) => update('language', e.target.value)}>
          <option value="">All Languages</option>
          <option value="en">English</option>
          <option value="hi">Hindi</option>
          <option value="hinglish">Hinglish</option>
        </Select>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {[
          { key: 'optedOutOnly' as const, label: 'DNC / Opted-out only' },
          { key: 'duplicatesOnly' as const, label: 'Duplicates only' },
          { key: 'enrichedOnly' as const, label: 'Enriched only' },
        ].map((chip) => {
          const active = filters[chip.key];
          return (
            <button
              key={chip.key}
              type="button"
              onClick={() => update(chip.key, !active)}
              className={`rounded-full border px-2.5 py-1 text-[11px] font-medium transition-colors ${
                active
                  ? 'border-indigo-300 bg-indigo-50 text-indigo-700'
                  : 'border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100'
              }`}
            >
              {chip.label}
            </button>
          );
        })}
      </div>
    </div>
  );
}
