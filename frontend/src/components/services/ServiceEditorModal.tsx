import { useEffect, useState, type FormEvent } from 'react';
import { Dialog } from '../ui/Dialog';
import { Button } from '../ui/Button';
import { FieldLabel, Input, Select, Switch, Textarea } from '../ui/Input';
import { ObjectionEditor } from './ObjectionEditor';
import { useToast } from '../../hooks/useToast';
import { api } from '../../lib/apiClient';
import { toBackendServicePayload } from '../../lib/adapters';
import type { ObjectionScript, ServiceCatalogItem } from '../../types/api';

interface ServiceEditorModalProps {
  open: boolean;
  service: ServiceCatalogItem | null;
  onClose: () => void;
  onSaved: () => void;
}

export function ServiceEditorModal({
  open,
  service,
  onClose,
  onSaved,
}: ServiceEditorModalProps) {
  const { toast } = useToast();
  const [saving, setSaving] = useState(false);

  const [name, setName] = useState('');
  const [category, setCategory] = useState('Custom Service');
  const [active, setActive] = useState(true);
  const [description, setDescription] = useState('');
  const [targetInr, setTargetInr] = useState('25000');
  const [floorInr, setFloorInr] = useState('18000');
  const [targetUsd, setTargetUsd] = useState('500');
  const [floorUsd, setFloorUsd] = useState('350');
  const [maxDiscountPct, setMaxDiscountPct] = useState('15');
  const [deliveryDays, setDeliveryDays] = useState('14');
  const [deliverablesText, setDeliverablesText] = useState('');
  const [toneGuidance, setToneGuidance] = useState('');
  const [languageMode, setLanguageMode] = useState<'auto_match' | 'en' | 'hi' | 'hinglish'>('auto_match');
  const [scripts, setScripts] = useState<ObjectionScript[]>([]);

  useEffect(() => {
    if (!open) return;
    if (service) {
      setName(service.name);
      setCategory(service.category);
      setActive(service.active);
      setDescription(service.description || '');
      setTargetInr(String(service.target_price_inr ?? 0));
      setFloorInr(String(service.floor_price_inr ?? 0));
      setTargetUsd(String(service.target_price_usd ?? 0));
      setFloorUsd(String(service.floor_price_usd ?? 0));
      setMaxDiscountPct(String(service.max_discount_pct ?? 10));
      setDeliveryDays(String(service.delivery_days ?? 14));
      setDeliverablesText((service.deliverables || []).join('\n'));
      setToneGuidance(service.tone_guidance || '');
      setLanguageMode(service.language_mode || 'auto_match');
      setScripts(service.objection_scripts || []);
    } else {
      setName('');
      setCategory('Custom Service');
      setActive(true);
      setDescription('');
      setTargetInr('25000');
      setFloorInr('18000');
      setTargetUsd('500');
      setFloorUsd('350');
      setMaxDiscountPct('15');
      setDeliveryDays('14');
      setDeliverablesText('');
      setToneGuidance('Consultative, clear ROI, zero pushiness');
      setLanguageMode('auto_match');
      setScripts([]);
    }
  }, [open, service]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!name.trim()) {
      toast('Service name is required', { variant: 'warning' });
      return;
    }

    const tInr = Number(targetInr) || 0;
    const fInr = Number(floorInr) || 0;
    const tUsd = Number(targetUsd) || 0;
    const fUsd = Number(floorUsd) || 0;
    if (fInr > tInr || fUsd > tUsd) {
      toast('Floor price cannot exceed target price', { variant: 'warning' });
      return;
    }

    const payload = {
      name: name.trim(),
      category: category.trim() || 'Custom Service',
      active,
      description: description.trim(),
      target_price_inr: tInr,
      floor_price_inr: fInr,
      target_price_usd: tUsd,
      floor_price_usd: fUsd,
      max_discount_pct: Math.min(100, Math.max(0, Number(maxDiscountPct) || 0)),
      delivery_days: Math.max(1, Number(deliveryDays) || 14),
      delivery_time: `${Math.max(1, Number(deliveryDays) || 14)} days`,
      deliverables: deliverablesText
        .split('\n')
        .map((s) => s.trim())
        .filter(Boolean),
      tone_guidance: toneGuidance.trim(),
      language_mode: languageMode,
      objection_scripts: scripts.filter((s) => s.objection.trim() && s.response.trim()),
    };

    const backendPayload = toBackendServicePayload({
      name: payload.name,
      category: payload.category,
      active: payload.active,
      description: payload.description,
      target_price_inr: payload.target_price_inr,
      floor_price_inr: payload.floor_price_inr,
      max_discount_pct: payload.max_discount_pct,
      delivery_days: payload.delivery_days,
      deliverables: payload.deliverables,
      objection_scripts: payload.objection_scripts,
      currency: 'INR',
    });

    setSaving(true);
    try {
      if (service) {
        await api.put(`/services/${encodeURIComponent(service.id)}`, backendPayload);
        toast('Service playbook updated', { variant: 'success' });
      } else {
        await api.post('/services', backendPayload);
        toast('Custom service added', { variant: 'success' });
      }
      onSaved();
      onClose();
    } catch (err) {
      toast('Failed to save service', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={service ? `Edit Playbook — ${service.name}` : 'Add Custom Service'}
      description="Configure dual-currency target/floor prices, max discount guardrails, deliverables, and objection scripts."
      size="xl"
      footer={
        <>
          <Button variant="outline" size="sm" onClick={onClose}>
            Cancel
          </Button>
          <Button size="sm" type="submit" form="service-editor-form" loading={saving}>
            {service ? 'Save Playbook' : 'Create Service'}
          </Button>
        </>
      }
    >
      <form id="service-editor-form" onSubmit={handleSubmit} className="space-y-5">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div className="sm:col-span-2">
            <FieldLabel htmlFor="srv-name">Service Name *</FieldLabel>
            <Input
              id="srv-name"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="e.g. Website Development"
            />
          </div>
          <div>
            <FieldLabel htmlFor="srv-cat">Category</FieldLabel>
            <Input
              id="srv-cat"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
            />
          </div>
        </div>

        <Switch
          checked={active}
          onChange={setActive}
          label="Active in Sales Brain"
          description="Only active services are matched to incoming leads."
        />

        <div>
          <FieldLabel htmlFor="srv-desc">Description</FieldLabel>
          <Textarea
            id="srv-desc"
            rows={2}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
        </div>

        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
          <div>
            <FieldLabel htmlFor="srv-tinr">Target (₹)</FieldLabel>
            <Input id="srv-tinr" type="number" min={0} value={targetInr} onChange={(e) => setTargetInr(e.target.value)} />
          </div>
          <div>
            <FieldLabel htmlFor="srv-finr">Floor (₹)</FieldLabel>
            <Input id="srv-finr" type="number" min={0} value={floorInr} onChange={(e) => setFloorInr(e.target.value)} />
          </div>
          <div>
            <FieldLabel htmlFor="srv-tusd">Target ($)</FieldLabel>
            <Input id="srv-tusd" type="number" min={0} value={targetUsd} onChange={(e) => setTargetUsd(e.target.value)} />
          </div>
          <div>
            <FieldLabel htmlFor="srv-fusd">Floor ($)</FieldLabel>
            <Input id="srv-fusd" type="number" min={0} value={floorUsd} onChange={(e) => setFloorUsd(e.target.value)} />
          </div>
          <div>
            <FieldLabel htmlFor="srv-disc">Max Disc. %</FieldLabel>
            <Input id="srv-disc" type="number" min={0} max={100} value={maxDiscountPct} onChange={(e) => setMaxDiscountPct(e.target.value)} />
          </div>
          <div>
            <FieldLabel htmlFor="srv-days">Delivery Days</FieldLabel>
            <Input id="srv-days" type="number" min={1} value={deliveryDays} onChange={(e) => setDeliveryDays(e.target.value)} />
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <FieldLabel htmlFor="srv-deliv" hint="One per line">
              Deliverables
            </FieldLabel>
            <Textarea
              id="srv-deliv"
              rows={3}
              value={deliverablesText}
              onChange={(e) => setDeliverablesText(e.target.value)}
              placeholder={'Responsive design\nSEO basics\nDeployment & handover'}
            />
          </div>
          <div className="space-y-3">
            <div>
              <FieldLabel htmlFor="srv-lang">Language Mode</FieldLabel>
              <Select
                id="srv-lang"
                value={languageMode}
                onChange={(e) => setLanguageMode(e.target.value as typeof languageMode)}
              >
                <option value="auto_match">Auto-match lead language</option>
                <option value="en">English</option>
                <option value="hi">Hindi</option>
                <option value="hinglish">Hinglish</option>
              </Select>
            </div>
            <div>
              <FieldLabel htmlFor="srv-tone">Tone Guidance</FieldLabel>
              <Input
                id="srv-tone"
                value={toneGuidance}
                onChange={(e) => setToneGuidance(e.target.value)}
                placeholder="Professional, concise, ROI-focused"
              />
            </div>
          </div>
        </div>

        <div className="border-t border-slate-100 pt-4">
          <ObjectionEditor scripts={scripts} onChange={setScripts} />
        </div>
      </form>
    </Dialog>
  );
}
