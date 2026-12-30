import { useState, type FormEvent } from 'react';
import { Dialog } from '../ui/Dialog';
import { Button } from '../ui/Button';
import { FieldLabel, Input, Select, Textarea } from '../ui/Input';
import { useToast } from '../../hooks/useToast';
import { api } from '../../lib/apiClient';
import type { Currency } from '../../types/api';

interface ManualLeadModalProps {
  open: boolean;
  onClose: () => void;
  onCreated: () => void;
}

export function ManualLeadModal({ open, onClose, onCreated }: ManualLeadModalProps) {
  const { toast } = useToast();
  const [submitting, setSubmitting] = useState(false);
  const [form, setForm] = useState({
    business_name: '',
    contact_name: '',
    email: '',
    phone: '',
    city: '',
    country: 'India',
    website: '',
    linkedin_url: '',
    instagram_handle: '',
    estimated_value: '',
    currency: 'INR' as Currency,
    preferred_language: 'en',
    notes: '',
  });

  const setField = (key: keyof typeof form, value: string) =>
    setForm((prev) => ({ ...prev, [key]: value }));

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!form.business_name.trim()) {
      toast('Business name is required', { variant: 'warning' });
      return;
    }
    setSubmitting(true);
    try {
      const socials: Record<string, string> = {};
      if (form.linkedin_url.trim()) socials.linkedin = form.linkedin_url.trim();
      if (form.instagram_handle.trim()) socials.instagram = form.instagram_handle.trim();
      await api.post('/leads', {
        business_name: form.business_name.trim(),
        contact_name: form.contact_name.trim() || null,
        email: form.email.trim() || null,
        phone: form.phone.trim() || null,
        city: form.city.trim() || null,
        website: form.website.trim() || null,
        socials,
        language: form.preferred_language || 'en',
        raw_text: form.notes.trim() || null,
      });
      toast('Lead added to CRM', { variant: 'success' });
      setForm({
        business_name: '',
        contact_name: '',
        email: '',
        phone: '',
        city: '',
        country: 'India',
        website: '',
        linkedin_url: '',
        instagram_handle: '',
        estimated_value: '',
        currency: 'INR',
        preferred_language: 'en',
        notes: '',
      });
      onCreated();
      onClose();
    } catch (err) {
      toast('Failed to create lead', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="Add Lead Manually"
      description="Create a single business lead directly in the SQLite CRM."
      size="lg"
      footer={
        <>
          <Button variant="outline" size="sm" onClick={onClose}>
            Cancel
          </Button>
          <Button size="sm" type="submit" form="manual-lead-form" loading={submitting}>
            Create Lead
          </Button>
        </>
      }
    >
      <form id="manual-lead-form" onSubmit={handleSubmit} className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <div className="sm:col-span-2">
          <FieldLabel htmlFor="lead-bname">Business Name *</FieldLabel>
          <Input
            id="lead-bname"
            required
            placeholder="e.g. Sharma Electronics"
            value={form.business_name}
            onChange={(e) => setField('business_name', e.target.value)}
          />
        </div>
        <div>
          <FieldLabel htmlFor="lead-cname">Contact Name</FieldLabel>
          <Input
            id="lead-cname"
            placeholder="Owner / Manager"
            value={form.contact_name}
            onChange={(e) => setField('contact_name', e.target.value)}
          />
        </div>
        <div>
          <FieldLabel htmlFor="lead-email">Email</FieldLabel>
          <Input
            id="lead-email"
            type="email"
            placeholder="owner@business.com"
            value={form.email}
            onChange={(e) => setField('email', e.target.value)}
          />
        </div>
        <div>
          <FieldLabel htmlFor="lead-phone">Phone / WhatsApp</FieldLabel>
          <Input
            id="lead-phone"
            placeholder="+91 98765 43210"
            value={form.phone}
            onChange={(e) => setField('phone', e.target.value)}
          />
        </div>
        <div>
          <FieldLabel htmlFor="lead-city">City</FieldLabel>
          <Input
            id="lead-city"
            placeholder="Mumbai"
            value={form.city}
            onChange={(e) => setField('city', e.target.value)}
          />
        </div>
        <div>
          <FieldLabel htmlFor="lead-web">Website</FieldLabel>
          <Input
            id="lead-web"
            placeholder="https://example.com"
            value={form.website}
            onChange={(e) => setField('website', e.target.value)}
          />
        </div>
        <div>
          <FieldLabel htmlFor="lead-lang">Language</FieldLabel>
          <Select
            id="lead-lang"
            value={form.preferred_language}
            onChange={(e) => setField('preferred_language', e.target.value)}
          >
            <option value="en">English</option>
            <option value="hi">Hindi</option>
            <option value="hinglish">Hinglish</option>
          </Select>
        </div>
        <div>
          <FieldLabel htmlFor="lead-val">Estimated Value</FieldLabel>
          <Input
            id="lead-val"
            type="number"
            min={0}
            placeholder="25000"
            value={form.estimated_value}
            onChange={(e) => setField('estimated_value', e.target.value)}
          />
        </div>
        <div>
          <FieldLabel htmlFor="lead-cur">Currency</FieldLabel>
          <Select
            id="lead-cur"
            value={form.currency}
            onChange={(e) => setField('currency', e.target.value)}
          >
            <option value="INR">INR (₹)</option>
            <option value="USD">USD ($)</option>
          </Select>
        </div>
        <div>
          <FieldLabel htmlFor="lead-li">LinkedIn URL</FieldLabel>
          <Input
            id="lead-li"
            placeholder="https://linkedin.com/in/..."
            value={form.linkedin_url}
            onChange={(e) => setField('linkedin_url', e.target.value)}
          />
        </div>
        <div>
          <FieldLabel htmlFor="lead-ig">Instagram Handle</FieldLabel>
          <Input
            id="lead-ig"
            placeholder="@businesshandle"
            value={form.instagram_handle}
            onChange={(e) => setField('instagram_handle', e.target.value)}
          />
        </div>
        <div className="sm:col-span-2">
          <FieldLabel htmlFor="lead-notes">Notes</FieldLabel>
          <Textarea
            id="lead-notes"
            placeholder="Business details, pain points, or referral source..."
            value={form.notes}
            onChange={(e) => setField('notes', e.target.value)}
          />
        </div>
      </form>
    </Dialog>
  );
}
