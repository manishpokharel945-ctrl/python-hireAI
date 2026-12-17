import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQuery } from '@tanstack/react-query';
import toast from 'react-hot-toast';
import { useAuth } from '@/contexts/AuthContext';
import { usePermission } from '@/hooks/usePermission';
import { api } from '@/services/api';
import type { ApiError } from '@/types';
import Button from '@/components/ui/Button';
import Card from '@/components/ui/Card';
import ConfirmDialog from '@/components/ui/ConfirmDialog';
import EmptyState from '@/components/ui/EmptyState';
import Input from '@/components/ui/Input';
import PageHeader from '@/components/ui/PageHeader';
import Select from '@/components/ui/Select';
import Switch from '@/components/ui/Switch';
import Tabs from '@/components/ui/Tabs';
import Textarea from '@/components/ui/Textarea';

const CATEGORY_LABELS: Record<string, string> = {
  clothing_fashion: 'Clothing & Fashion',
  restaurant_cafe: 'Restaurant & Cafe',
  retail_shop: 'Retail Shop',
  electronics: 'Electronics',
  educational_institute: 'Educational Institute',
  consultancy: 'Consultancy',
  ecommerce: 'E-Commerce',
  hotel_travel: 'Hotel & Travel',
  service_provider: 'Service Provider',
  digital_marketing: 'Digital Marketing Agency',
  other: 'Other',
};

const DAYS = ['sunday', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday'];

type HoursMap = Record<string, { open: string; close: string; closed?: boolean }>;

const DEFAULT_HOURS: HoursMap = Object.fromEntries(
  DAYS.map((d) => [d, { open: '09:00', close: '18:00', closed: d === 'saturday' }])
);

export default function SettingsPage() {
  const { activeBusiness, refreshUser } = useAuth();
  const canEdit = usePermission('business.edit');
  const canDelete = usePermission('business.delete');
  const navigate = useNavigate();

  const [activeTab, setActiveTab] = useState('general');
  const [deleteOpen, setDeleteOpen] = useState(false);

  const [form, setForm] = useState({
    name: activeBusiness?.name || '',
    category: activeBusiness?.category || '',
    description: activeBusiness?.description || '',
    phone: activeBusiness?.phone || '',
    email: activeBusiness?.email || '',
    address: activeBusiness?.address || '',
    website: activeBusiness?.website || '',
    timezone: activeBusiness?.timezone || 'Asia/Kathmandu',
    currency: activeBusiness?.currency || 'NPR',
  });

  const [hours, setHours] = useState<HoursMap>(
    activeBusiness?.business_hours || DEFAULT_HOURS
  );

  useEffect(() => {
    if (activeBusiness) {
      setForm({
        name: activeBusiness.name || '',
        category: activeBusiness.category || '',
        description: activeBusiness.description || '',
        phone: activeBusiness.phone || '',
        email: activeBusiness.email || '',
        address: activeBusiness.address || '',
        website: activeBusiness.website || '',
        timezone: activeBusiness.timezone || 'Asia/Kathmandu',
        currency: activeBusiness.currency || 'NPR',
      });
      setHours(activeBusiness.business_hours || DEFAULT_HOURS);
    }
  }, [activeBusiness]);

  const { data: catData } = useQuery({
    queryKey: ['business-categories'],
    queryFn: () => api.get<{ categories: string[] }>('/businesses/categories'),
  });

  const categoryOptions = (catData?.categories || Object.keys(CATEGORY_LABELS)).map((c) => ({
    value: c,
    label: CATEGORY_LABELS[c] || c,
  }));

  const updateMutation = useMutation({
    mutationFn: (payload: Record<string, unknown>) =>
      api.patch(`/businesses/${activeBusiness?.id}`, payload),
    onSuccess: async () => {
      toast.success('Business settings saved');
      await refreshUser();
    },
    onError: (err: ApiError) => toast.error(err.message || 'Failed to save settings'),
  });

  const deleteMutation = useMutation({
    mutationFn: () => api.delete(`/businesses/${activeBusiness?.id}`),
    onSuccess: async () => {
      toast.success('Business workspace deleted');
      setDeleteOpen(false);
      await refreshUser();
      navigate('/dashboard');
    },
    onError: (err: ApiError) => toast.error(err.message || 'Failed to delete business'),
  });

  if (!activeBusiness) {
    return (
      <div className="p-6 max-w-4xl mx-auto">
        <EmptyState
          title="No active business"
          description="Create or select a business workspace first."
          action={<Button onClick={() => navigate('/business/new')}>Create Business</Button>}
        />
      </div>
    );
  }

  return (
    <div className="p-6 max-w-4xl mx-auto">
      <PageHeader
        title="Business Settings"
        description="Manage your business profile, hours, and workspace settings"
        breadcrumbs={[{ label: 'Overview', to: '/dashboard' }, { label: 'Settings' }]}
      />

      <Tabs
        tabs={[
          { id: 'general', label: 'General' },
          { id: 'hours', label: 'Business Hours' },
          ...(canDelete ? [{ id: 'danger', label: 'Danger Zone' }] : []),
        ]}
        activeTab={activeTab}
        onChange={setActiveTab}
        className="mb-6"
      />

      {activeTab === 'general' && (
        <Card>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              updateMutation.mutate(form);
            }}
            className="space-y-4"
          >
            <Input
              label="Business Name"
              value={form.name}
              onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
              disabled={!canEdit}
              required
            />
            <Select
              label="Category"
              value={form.category}
              onChange={(e) => setForm((f) => ({ ...f, category: e.target.value }))}
              options={categoryOptions}
              placeholder="Select a category"
              disabled={!canEdit}
            />
            <Textarea
              label="Description"
              value={form.description}
              onChange={(e) => setForm((f) => ({ ...f, description: e.target.value }))}
              disabled={!canEdit}
            />
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <Input
                label="Phone"
                value={form.phone}
                onChange={(e) => setForm((f) => ({ ...f, phone: e.target.value }))}
                disabled={!canEdit}
              />
              <Input
                label="Email"
                type="email"
                value={form.email}
                onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))}
                disabled={!canEdit}
              />
            </div>
            <Input
              label="Website"
              value={form.website}
              onChange={(e) => setForm((f) => ({ ...f, website: e.target.value }))}
              disabled={!canEdit}
            />
            <Textarea
              label="Address"
              value={form.address}
              onChange={(e) => setForm((f) => ({ ...f, address: e.target.value }))}
              disabled={!canEdit}
            />
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <Select
                label="Timezone"
                value={form.timezone}
                onChange={(e) => setForm((f) => ({ ...f, timezone: e.target.value }))}
                options={[
                  { value: 'Asia/Kathmandu', label: 'Nepal (UTC+05:45)' },
                  { value: 'Asia/Kolkata', label: 'India (UTC+05:30)' },
                  { value: 'UTC', label: 'UTC' },
                ]}
                disabled={!canEdit}
              />
              <Select
                label="Currency"
                value={form.currency}
                onChange={(e) => setForm((f) => ({ ...f, currency: e.target.value }))}
                options={[
                  { value: 'NPR', label: 'NPR - Nepalese Rupee' },
                  { value: 'INR', label: 'INR - Indian Rupee' },
                  { value: 'USD', label: 'USD - US Dollar' },
                ]}
                disabled={!canEdit}
              />
            </div>
            {canEdit && (
              <div className="flex justify-end pt-2">
                <Button type="submit" loading={updateMutation.isPending}>
                  Save Changes
                </Button>
              </div>
            )}
          </form>
        </Card>
      )}

      {activeTab === 'hours' && (
        <Card>
          <div className="space-y-3">
            {DAYS.map((day) => {
              const entry = hours[day] || { open: '09:00', close: '18:00', closed: false };
              return (
                <div
                  key={day}
                  className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 py-2 border-b border-gray-100 last:border-0"
                >
                  <span className="text-sm font-medium text-gray-800 capitalize w-28">{day}</span>
                  <div className="flex items-center gap-3">
                    <Switch
                      checked={!entry.closed}
                      onChange={(isOpen) =>
                        setHours((h) => ({ ...h, [day]: { ...entry, closed: !isOpen } }))
                      }
                      disabled={!canEdit}
                      label={entry.closed ? 'Closed' : 'Open'}
                    />
                  </div>
                  {!entry.closed && (
                    <div className="flex items-center gap-2">
                      <input
                        type="time"
                        value={entry.open}
                        disabled={!canEdit}
                        onChange={(e) =>
                          setHours((h) => ({ ...h, [day]: { ...entry, open: e.target.value } }))
                        }
                        className="rounded-lg border border-gray-300 px-2.5 py-1.5 text-sm"
                      />
                      <span className="text-gray-400 text-xs">to</span>
                      <input
                        type="time"
                        value={entry.close}
                        disabled={!canEdit}
                        onChange={(e) =>
                          setHours((h) => ({ ...h, [day]: { ...entry, close: e.target.value } }))
                        }
                        className="rounded-lg border border-gray-300 px-2.5 py-1.5 text-sm"
                      />
                    </div>
                  )}
                </div>
              );
            })}
          </div>
          {canEdit && (
            <div className="flex justify-end pt-4 mt-4 border-t border-gray-100">
              <Button
                loading={updateMutation.isPending}
                onClick={() => updateMutation.mutate({ business_hours: hours })}
              >
                Save Business Hours
              </Button>
            </div>
          )}
        </Card>
      )}

      {activeTab === 'danger' && canDelete && (
        <Card className="border-error-500/30">
          <h3 className="text-base font-semibold text-error-700 mb-1">Delete Business Workspace</h3>
          <p className="text-sm text-gray-600 mb-4">
            Soft-deleting this workspace disables access for all team members.
          </p>
          <Button variant="danger" onClick={() => setDeleteOpen(true)}>
            Delete Business
          </Button>
        </Card>
      )}

      <ConfirmDialog
        open={deleteOpen}
        onClose={() => setDeleteOpen(false)}
        onConfirm={() => deleteMutation.mutateAsync()}
        title="Delete Business Workspace"
        description={`This will disable "${activeBusiness.name}" and remove access for all members.`}
        confirmLabel="Delete Workspace"
        requireTypedText={activeBusiness.name}
        loading={deleteMutation.isPending}
      />
    </div>
  );
}
