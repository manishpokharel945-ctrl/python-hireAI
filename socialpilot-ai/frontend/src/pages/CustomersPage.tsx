import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, Search } from 'lucide-react';
import toast from 'react-hot-toast';
import { useAuth } from '@/contexts/AuthContext';
import { usePermission } from '@/hooks/usePermission';
import { api } from '@/services/api';
import type { ApiError, CustomerItem, LeadItem } from '@/types';
import Badge from '@/components/ui/Badge';
import Button from '@/components/ui/Button';
import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import Input from '@/components/ui/Input';
import Modal from '@/components/ui/Modal';
import PageHeader from '@/components/ui/PageHeader';
import Tabs from '@/components/ui/Tabs';
import Textarea from '@/components/ui/Textarea';

const LEAD_COLUMNS = ['new', 'interested', 'contacted', 'negotiating', 'converted', 'lost'];

export default function CustomersPage() {
  const { activeBusiness } = useAuth();
  const queryClient = useQueryClient();
  const canEdit = usePermission('customers.edit');
  const [tab, setTab] = useState('customers');
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState<CustomerItem | null>(null);
  const [note, setNote] = useState('');
  const [leadModal, setLeadModal] = useState(false);
  const [leadForm, setLeadForm] = useState({ interest_text: '', source: 'organic', follow_up_at: '' });

  const customersQuery = useQuery({
    queryKey: ['customers', activeBusiness?.id, search],
    queryFn: () => api.get<{ items: CustomerItem[]; total: number }>(`/customers${search ? `?q=${encodeURIComponent(search)}` : ''}`),
    enabled: !!activeBusiness,
  });
  const leadsQuery = useQuery({
    queryKey: ['leads', activeBusiness?.id],
    queryFn: () => api.get<{ items: LeadItem[]; total: number }>('/leads'),
    enabled: !!activeBusiness,
  });

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ['customers'] });
    void queryClient.invalidateQueries({ queryKey: ['leads'] });
  };

  const noteMutation = useMutation({
    mutationFn: () => api.post(`/customers/${selected?.id}/notes`, { note }),
    onSuccess: () => {
      toast.success('Note added.');
      setNote('');
      invalidate();
    },
    onError: (error: ApiError) => toast.error(error.message),
  });

  const leadMutation = useMutation({
    mutationFn: () =>
      api.post<LeadItem>('/leads', {
        customer_id: selected?.id || null,
        source: leadForm.source,
        interest_text: leadForm.interest_text,
        follow_up_at: leadForm.follow_up_at ? new Date(leadForm.follow_up_at).toISOString() : null,
      }),
    onSuccess: () => {
      toast.success('Lead created.');
      setLeadModal(false);
      invalidate();
    },
    onError: (error: ApiError) => toast.error(error.message),
  });

  const updateLeadMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) =>
      api.patch<LeadItem>(`/leads/${id}`, { status }),
    onSuccess: invalidate,
    onError: (error: ApiError) => toast.error(error.message),
  });

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <PageHeader
        title="Customers & Leads"
        description="Lightweight CRM profiles, notes, and human-managed lead lifecycle."
        actions={canEdit ? <Button icon={<Plus className="w-4 h-4" />} onClick={() => setLeadModal(true)}>New Lead</Button> : undefined}
      />
      <Tabs
        tabs={[{ id: 'customers', label: 'Customers' }, { id: 'leads', label: 'Lead board' }]}
        activeTab={tab}
        onChange={setTab}
      />

      {tab === 'customers' && (
        <div className="space-y-4">
          <div className="w-full sm:w-80"><Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search customers..." leftIcon={<Search className="w-4 h-4" />} /></div>
          {customersQuery.isLoading ? null : (customersQuery.data?.items || []).length === 0 ? (
            <EmptyState title="No customers found" description="Customers appear when supported social conversations are received." />
          ) : (
            <div className="grid gap-3 md:grid-cols-2">
              {customersQuery.data?.items.map((customer) => (
                <Card key={customer.id} className="p-4 cursor-pointer" onClick={() => setSelected(customer)}>
                  <div className="flex items-center justify-between">
                    <div>
                      <p className="font-semibold text-gray-900">{customer.display_name || 'Unknown customer'}</p>
                      <p className="text-xs text-gray-500 capitalize">{customer.platform || 'Unknown platform'}</p>
                    </div>
                    <Badge>{customer.conversation_count} conversations</Badge>
                  </div>
                  <p className="text-xs text-gray-500 mt-3">{customer.message_count} messages</p>
                </Card>
              ))}
            </div>
          )}
        </div>
      )}

      {tab === 'leads' && (
        <div className="overflow-x-auto">
          <div className="grid grid-cols-6 gap-3 min-w-[960px]">
            {LEAD_COLUMNS.map((status) => (
              <div key={status} className="rounded-lg border border-gray-200 bg-gray-50 p-2" onDragOver={(e) => e.preventDefault()} onDrop={(e) => {
                const id = e.dataTransfer.getData('lead-id');
                if (id) updateLeadMutation.mutate({ id, status });
              }}>
                <p className="text-xs font-semibold uppercase text-gray-500 px-1 mb-2">{status}</p>
                {(leadsQuery.data?.items || []).filter((lead) => lead.status === status).map((lead) => (
                  <Card key={lead.id} className="p-3 mb-2" draggable={canEdit} onDragStart={(e) => e.dataTransfer.setData('lead-id', lead.id)}>
                    <p className="text-sm font-medium text-gray-900">{lead.interest_text || 'New lead'}</p>
                    {lead.created_by_type === 'ai_suggestion' && <Badge size="sm" variant="warning">AI suggested</Badge>}
                    {lead.follow_up_at && <p className="text-xs text-gray-500 mt-2">Follow up {new Date(lead.follow_up_at).toLocaleDateString()}</p>}
                    {lead.status === 'suggested' && (
                      <div className="flex gap-1 mt-2">
                        <Button size="sm" onClick={() => api.post(`/leads/${lead.id}/confirm`).then(invalidate)}>Confirm</Button>
                        <Button size="sm" variant="outline" onClick={() => api.post(`/leads/${lead.id}/dismiss`).then(invalidate)}>Dismiss</Button>
                      </div>
                    )}
                  </Card>
                ))}
              </div>
            ))}
          </div>
        </div>
      )}

      <Modal open={!!selected} onClose={() => setSelected(null)} title={selected?.display_name || 'Customer'} size="lg">
        {selected && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3 text-sm">
              <p><span className="text-gray-500">Platform:</span> {selected.platform || '—'}</p>
              <p><span className="text-gray-500">Phone:</span> {selected.phone || '—'}</p>
              <p><span className="text-gray-500">Email:</span> {selected.email || '—'}</p>
              <p><span className="text-gray-500">Messages:</span> {selected.message_count}</p>
            </div>
            <Textarea label="Add note" value={note} onChange={(e) => setNote(e.target.value)} />
            {canEdit && <Button loading={noteMutation.isPending} disabled={!note.trim()} onClick={() => noteMutation.mutate()}>Save Note</Button>}
            <div>
              <p className="text-xs font-semibold uppercase text-gray-500 mb-2">Notes history</p>
              {(selected.notes_history || []).length === 0 ? <p className="text-sm text-gray-400">No notes yet.</p> : selected.notes_history.map((item) => (
                <div key={item.id} className="border-t border-gray-100 py-2 text-sm">
                  <p>{item.note}</p>
                  <p className="text-xs text-gray-400">{new Date(item.created_at).toLocaleString()}</p>
                </div>
              ))}
            </div>
          </div>
        )}
      </Modal>

      <Modal open={leadModal} onClose={() => setLeadModal(false)} title="Create Lead">
        <div className="space-y-3">
          <Input label="Interest / product" value={leadForm.interest_text} onChange={(e) => setLeadForm({ ...leadForm, interest_text: e.target.value })} />
          <Input label="Source" value={leadForm.source} onChange={(e) => setLeadForm({ ...leadForm, source: e.target.value })} />
          <Input label="Follow-up date" type="datetime-local" value={leadForm.follow_up_at} onChange={(e) => setLeadForm({ ...leadForm, follow_up_at: e.target.value })} />
          <div className="flex justify-end gap-2"><Button variant="outline" onClick={() => setLeadModal(false)}>Cancel</Button><Button loading={leadMutation.isPending} onClick={() => leadMutation.mutate()}>Create Lead</Button></div>
        </div>
      </Modal>
    </div>
  );
}
