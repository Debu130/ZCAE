import { useCallback, useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Inbox, RefreshCw, MessageSquarePlus } from 'lucide-react';
import { Button } from '../components/ui/Button';
import { Dialog } from '../components/ui/Dialog';
import { FieldLabel, Select, Textarea } from '../components/ui/Input';
import { EmptyState } from '../components/ui/EmptyState';
import { Skeleton } from '../components/ui/Skeleton';
import { ThreadList } from '../components/conversations/ThreadList';
import { MessageTimeline } from '../components/conversations/MessageTimeline';
import { Composer } from '../components/conversations/Composer';
import { useToast } from '../hooks/useToast';
import { api } from '../lib/apiClient';
import {
  adaptLeadFromApi,
  adaptMessageFromApi,
  adaptServiceFromApi,
  adaptSidecarStatusFromApi,
} from '../lib/adapters';
import type {
  ChannelType,
  ConversationThread,
  Lead,
  Message,
  ServiceCatalogItem,
} from '../types/api';

export function ConversationsPage() {
  const { toast } = useToast();
  const [searchParams] = useSearchParams();
  const [messages, setMessages] = useState<Message[]>([]);
  const [leads, setLeads] = useState<Lead[]>([]);
  const [services, setServices] = useState<ServiceCatalogItem[]>([]);
  const [bookingUrl, setBookingUrl] = useState('');
  const [baileysConnected, setBaileysConnected] = useState(false);
  const [selectedLeadId, setSelectedLeadId] = useState<string | null>(searchParams.get('lead_id'));
  const [search, setSearch] = useState('');
  const [channelFilter, setChannelFilter] = useState<'all' | ChannelType>('all');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [inboundOpen, setInboundOpen] = useState(false);
  const [inboundChannel, setInboundChannel] = useState<ChannelType>('whatsapp_click');
  const [inboundBody, setInboundBody] = useState('');

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [msgRes, leadRes, srvRes, setRes, bRes] = await Promise.allSettled([
        api.get<{ items: unknown[] } | unknown[]>('/messages'),
        api.get<{ items: unknown[] } | unknown[]>('/leads'),
        api.get<{ items: unknown[] } | unknown[]>('/services'),
        api.get<{ settings?: { booking_url?: string }; booking?: { booking_url?: string } }>('/settings'),
        api.get<unknown>('/channels/baileys/status'),
      ]);

      const leadNameMap = new Map<string, string>();
      if (leadRes.status === 'fulfilled' && leadRes.value) {
        const rawLeads = Array.isArray(leadRes.value) ? leadRes.value : leadRes.value.items || [];
        const list = rawLeads.map(adaptLeadFromApi);
        for (const l of list) leadNameMap.set(l.id, l.business_name);
        setLeads(list);
        setSelectedLeadId((prev) => prev || list[0]?.id || null);
      }
      if (msgRes.status === 'fulfilled' && msgRes.value) {
        const rawMsgs = Array.isArray(msgRes.value) ? msgRes.value : msgRes.value.items || [];
        setMessages(rawMsgs.map((m) => adaptMessageFromApi(m, leadNameMap)));
      }
      if (srvRes.status === 'fulfilled' && srvRes.value) {
        const rawSrvs = Array.isArray(srvRes.value) ? srvRes.value : srvRes.value.items || [];
        setServices(rawSrvs.map(adaptServiceFromApi));
      }
      if (setRes.status === 'fulfilled' && setRes.value) {
        setBookingUrl(setRes.value.settings?.booking_url || setRes.value.booking?.booking_url || '');
      }
      if (bRes.status === 'fulfilled' && bRes.value) {
        setBaileysConnected(adaptSidecarStatusFromApi(bRes.value).state === 'connected');
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const threads = useMemo<ConversationThread[]>(() => {
    const byLead = new Map<string, Message[]>();
    for (const m of messages) {
      const list = byLead.get(m.lead_id) || [];
      list.push(m);
      byLead.set(m.lead_id, list);
    }

    const items: ConversationThread[] = [];
    for (const lead of leads) {
      const list = byLead.get(lead.id) || [];
      const sorted = [...list].sort(
        (a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
      );
      const last = sorted[0];
      if (!last && search === '' && channelFilter === 'all' && lead.id !== selectedLeadId) {
        continue;
      }
      if (channelFilter !== 'all' && (!last || last.channel !== channelFilter)) continue;
      if (search.trim()) {
        const q = search.trim().toLowerCase();
        if (
          !lead.business_name.toLowerCase().includes(q) &&
          !(last?.body || '').toLowerCase().includes(q)
        ) {
          continue;
        }
      }
      items.push({
        lead_id: lead.id,
        lead_name: lead.business_name,
        stage: lead.stage,
        is_opted_out: lead.is_opted_out,
        primary_channel: last?.channel || 'gmail',
        last_message_preview: last?.body || 'No messages yet',
        last_message_at: last?.created_at || lead.updated_at,
        unread_count: 0,
        pending_approval_count: 0,
      });
    }

    return items.sort(
      (a, b) => new Date(b.last_message_at).getTime() - new Date(a.last_message_at).getTime()
    );
  }, [leads, messages, search, channelFilter, selectedLeadId]);

  const activeLead = leads.find((l) => l.id === selectedLeadId) || null;
  const activeMessages = useMemo(
    () =>
      messages
        .filter((m) => m.lead_id === selectedLeadId)
        .sort((a, b) => new Date(a.created_at).getTime() - new Date(b.created_at).getTime()),
    [messages, selectedLeadId]
  );

  const handleDraftWithAi = async (channel: ChannelType): Promise<string | null> => {
    if (!selectedLeadId) return null;
    setBusy(true);
    try {
      const res = await api.post<{ body?: string; message?: Message }>('/messages/draft', {
        lead_id: selectedLeadId,
        channel,
      });
      return res.body || res.message?.body || null;
    } catch (err) {
      toast('AI draft failed', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
      return null;
    } finally {
      setBusy(false);
    }
  };

  const handleSend = async (channel: ChannelType, subject: string, body: string) => {
    if (!selectedLeadId) return;
    setBusy(true);
    try {
      const draft = await api.post<{ id?: string; message?: Message }>('/messages/draft', {
        lead_id: selectedLeadId,
        channel,
        subject: subject || null,
        body,
      });
      const msgId = draft.id || draft.message?.id;
      if (msgId && (channel === 'gmail' || channel === 'whatsapp_baileys')) {
        await api.post(`/messages/${encodeURIComponent(msgId)}/send`, {});
        toast('Message sent', { variant: 'success' });
      } else {
        toast('Draft saved', { variant: 'success' });
      }
      await loadAll();
    } catch (err) {
      toast('Send failed', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setBusy(false);
    }
  };

  const handleToggleOptOut = async () => {
    if (!activeLead) return;
    setBusy(true);
    try {
      if (activeLead.is_opted_out) {
        await api.patch(`/leads/${encodeURIComponent(activeLead.id)}`, {
          do_not_contact: false,
          dnc_reason: null,
          status: 'replied',
        });
      } else {
        await api.post(`/leads/${encodeURIComponent(activeLead.id)}/opt-out`, {
          reason: 'Manual opt-out from Conversations',
        });
      }
      toast('Opt-out status updated', { variant: 'info' });
      await loadAll();
    } catch (err) {
      toast('Failed to update opt-out', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setBusy(false);
    }
  };

  const handleLogInbound = async () => {
    if (!selectedLeadId || !inboundBody.trim()) return;
    setBusy(true);
    try {
      await api.post('/messages/inbound/simulate', {
        lead_id: selectedLeadId,
        channel: inboundChannel,
        body: inboundBody.trim(),
      });
      toast('Inbound reply logged & analyzed', { variant: 'success' });
      setInboundBody('');
      setInboundOpen(false);
      await loadAll();
    } catch (err) {
      toast('Failed to log inbound reply', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setBusy(false);
    }
  };

  if (loading) {
    return <Skeleton className="h-[540px] w-full rounded-xl" />;
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-slate-500">
          Unified inbox across Gmail, <code className="font-mono">wa.me</code>, Baileys, LinkedIn
          DM, and Instagram DM.
        </p>
        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled={!selectedLeadId}
            onClick={() => setInboundOpen(true)}
          >
            <MessageSquarePlus className="h-3.5 w-3.5" />
            Log Inbound Reply
          </Button>
          <Button variant="ghost" size="sm" onClick={() => void loadAll()}>
            <RefreshCw className="h-3.5 w-3.5" />
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div className="lg:col-span-4">
          <ThreadList
            threads={threads}
            selectedLeadId={selectedLeadId}
            search={search}
            channelFilter={channelFilter}
            onSearchChange={setSearch}
            onChannelChange={setChannelFilter}
            onSelect={setSelectedLeadId}
          />
        </div>

        <div className="lg:col-span-8">
          {!activeLead ? (
            <EmptyState
              icon={<Inbox className="h-5 w-5" />}
              title="Select a conversation"
              description="Choose a lead from the left pane or add leads in the CRM to start messaging."
            />
          ) : (
            <div className="flex flex-col gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-card">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
                <div>
                  <h3 className="text-sm font-semibold text-slate-900">
                    {activeLead.business_name}
                  </h3>
                  <p className="text-xs text-slate-500">
                    {[activeLead.email, activeLead.phone].filter(Boolean).join(' • ') ||
                      'No contact info'}
                  </p>
                </div>
              </div>

              <MessageTimeline messages={activeMessages} />

              <Composer
                lead={activeLead}
                services={services}
                bookingUrl={bookingUrl}
                baileysConnected={baileysConnected}
                busy={busy}
                onDraftWithAi={handleDraftWithAi}
                onSend={handleSend}
                onToggleOptOut={handleToggleOptOut}
              />
            </div>
          )}
        </div>
      </div>

      <Dialog
        open={inboundOpen}
        onClose={() => setInboundOpen(false)}
        title="Log Inbound Reply"
        description="Paste a WhatsApp/Social DM reply or simulate an inbound message to trigger opt-out & objection analysis."
        size="md"
        footer={
          <>
            <Button variant="outline" size="sm" onClick={() => setInboundOpen(false)}>
              Cancel
            </Button>
            <Button size="sm" loading={busy} onClick={() => void handleLogInbound()}>
              Log Reply
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          <div>
            <FieldLabel htmlFor="in-ch">Channel</FieldLabel>
            <Select
              id="in-ch"
              value={inboundChannel}
              onChange={(e) => setInboundChannel(e.target.value as ChannelType)}
            >
              <option value="whatsapp_click">WhatsApp (wa.me)</option>
              <option value="gmail">Gmail</option>
              <option value="linkedin_dm">LinkedIn DM</option>
              <option value="instagram_dm">Instagram DM</option>
              <option value="whatsapp_baileys">WhatsApp (Baileys)</option>
            </Select>
          </div>
          <div>
            <FieldLabel htmlFor="in-body">Inbound Message Text</FieldLabel>
            <Textarea
              id="in-body"
              rows={4}
              placeholder="e.g. Can you do this for ₹15,000? or Stop messaging me."
              value={inboundBody}
              onChange={(e) => setInboundBody(e.target.value)}
            />
          </div>
        </div>
      </Dialog>
    </div>
  );
}
