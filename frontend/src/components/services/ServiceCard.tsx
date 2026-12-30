import { Edit2, Clock, MessageSquareQuote, Trash2 } from 'lucide-react';
import { Card, CardContent } from '../ui/Card';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { formatCurrency } from '../../lib/format';
import type { ServiceCatalogItem } from '../../types/api';

interface ServiceCardProps {
  service: ServiceCatalogItem;
  onEdit: (service: ServiceCatalogItem) => void;
  onDelete: (service: ServiceCatalogItem) => void;
}

export function ServiceCard({ service, onEdit, onDelete }: ServiceCardProps) {
  return (
    <Card className="flex h-full flex-col justify-between transition-colors hover:border-indigo-200">
      <CardContent className="flex h-full flex-col justify-between space-y-4">
        <div className="space-y-2.5">
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <h3 className="truncate text-sm font-semibold text-slate-900">
                {service.name}
              </h3>
              <p className="text-[11px] text-slate-500">{service.category}</p>
            </div>
            <Badge variant={service.active ? 'success' : 'neutral'}>
              {service.active ? 'Active' : 'Inactive'}
            </Badge>
          </div>

          <p className="line-clamp-2 text-xs text-slate-600 leading-relaxed">
            {service.description || 'No description provided.'}
          </p>

          <div className="grid grid-cols-2 gap-2 rounded-lg border border-slate-100 bg-slate-50 p-2.5 text-[11px] tabular-nums">
            <div>
              <span className="block text-[10px] text-slate-400">INR Target / Floor</span>
              <strong className="text-slate-900">
                {formatCurrency(service.target_price_inr, 'INR')}
              </strong>
              <span className="text-slate-400">
                {' '}/ {formatCurrency(service.floor_price_inr, 'INR')}
              </span>
            </div>
            <div>
              <span className="block text-[10px] text-slate-400">USD Target / Floor</span>
              <strong className="text-slate-900">
                {formatCurrency(service.target_price_usd, 'USD')}
              </strong>
              <span className="text-slate-400">
                {' '}/ {formatCurrency(service.floor_price_usd, 'USD')}
              </span>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-500 tabular-nums">
            <Badge variant="warning">Max disc: {service.max_discount_pct}%</Badge>
            <span className="inline-flex items-center gap-1">
              <Clock className="h-3 w-3" /> {service.delivery_time || `${service.delivery_days} days`}
            </span>
            <span className="inline-flex items-center gap-1">
              <MessageSquareQuote className="h-3 w-3" /> {service.objection_scripts?.length || 0} scripts
            </span>
          </div>
        </div>

        <div className="flex items-center justify-end gap-2 border-t border-slate-100 pt-3">
          {!service.is_default && (
            <Button
              size="xs"
              variant="ghost"
              className="text-rose-600 hover:bg-rose-50 hover:text-rose-700"
              onClick={() => onDelete(service)}
            >
              <Trash2 className="h-3 w-3" />
              Delete
            </Button>
          )}
          <Button size="xs" variant="outline" onClick={() => onEdit(service)}>
            <Edit2 className="h-3 w-3" />
            Edit Playbook
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}
