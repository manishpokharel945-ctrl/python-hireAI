import { useState } from 'react';
import { Bell, Inbox, MoreVertical, Plus } from 'lucide-react';
import toast from 'react-hot-toast';
import {
  Avatar,
  Badge,
  Button,
  Card,
  Checkbox,
  ConfirmDialog,
  DatePicker,
  Drawer,
  DropdownMenu,
  EmptyState,
  ErrorState,
  FormField,
  Input,
  Modal,
  PageHeader,
  RadioGroup,
  SearchInput,
  Select,
  Skeleton,
  Spinner,
  Stepper,
  Switch,
  Table,
  Tabs,
  Textarea,
  Tooltip,
} from '@/components/ui';

export default function DesignSystemPage() {
  const [switchVal, setSwitchVal] = useState(true);
  const [checkVal, setCheckVal] = useState(true);
  const [radioVal, setRadioVal] = useState('assisted');
  const [tab, setTab] = useState('all');
  const [search, setSearch] = useState('');
  const [modalOpen, setModalOpen] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [page, setPage] = useState(1);

  return (
    <div className="p-6 max-w-6xl mx-auto space-y-8">
      <PageHeader
        title="SocialPilot AI — Design System"
        description="Development preview of all UI components, variants, and states (including Devanagari: नमस्ते नेपाल)"
        breadcrumbs={[{ label: 'Dev' }, { label: 'Design System' }]}
        actions={
          <Button icon={<Bell className="w-4 h-4" />} onClick={() => toast.success('Sample toast notification')}>
            Trigger Toast
          </Button>
        }
      />

      {/* Buttons */}
      <Card className="space-y-4">
        <h2 className="text-lg font-semibold">Buttons</h2>
        <div className="flex flex-wrap gap-3">
          <Button variant="primary">Primary</Button>
          <Button variant="secondary">Secondary</Button>
          <Button variant="outline">Outline</Button>
          <Button variant="ghost">Ghost</Button>
          <Button variant="danger">Danger</Button>
          <Button loading>Loading</Button>
          <Button icon={<Plus className="w-4 h-4" />}>With Icon</Button>
        </div>
      </Card>

      {/* Form Controls */}
      <Card className="space-y-4">
        <h2 className="text-lg font-semibold">Form Controls</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <Input label="Standard Input" placeholder="Enter text or नेपाली पाठ" />
          <Input label="Input with Error" defaultValue="bad@" error="Invalid email format" />
          <Select
            label="Select"
            placeholder="Choose category"
            options={[
              { value: 'retail', label: 'Retail Shop' },
              { value: 'cafe', label: 'Restaurant & Cafe' },
            ]}
          />
          <DatePicker label="Date Picker" />
          <SearchInput value={search} onValueChange={setSearch} placeholder="Search..." />
          <FormField label="Custom FormField" required hint="Helper text">
            <Input placeholder="Inside FormField" />
          </FormField>
        </div>
        <Textarea label="Textarea" placeholder="Multi-line content..." />
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6 pt-2">
          <div className="space-y-3">
            <Checkbox
              label="Enable notifications"
              description="Receive alerts for new customer inquiries"
              checked={checkVal}
              onChange={(e) => setCheckVal(e.target.checked)}
            />
            <Switch
              label="Auto-reply active"
              description="Respect business hours"
              checked={switchVal}
              onChange={setSwitchVal}
            />
          </div>
          <RadioGroup
            name="mode"
            label="Automation Mode"
            value={radioVal}
            onChange={setRadioVal}
            options={[
              { value: 'manual', label: 'Manual', description: 'Human replies only' },
              { value: 'assisted', label: 'Assisted', description: 'AI drafts suggestions' },
            ]}
          />
        </div>
      </Card>

      {/* Badges, Avatars, Tooltip, Dropdown */}
      <Card className="space-y-4">
        <h2 className="text-lg font-semibold">Badges, Avatars, Tooltips & Dropdowns</h2>
        <div className="flex flex-wrap items-center gap-3">
          <Badge>Default</Badge>
          <Badge variant="success" dot>Active</Badge>
          <Badge variant="warning" dot>Pending</Badge>
          <Badge variant="error" dot>Error</Badge>
          <Badge variant="info">Owner</Badge>
          <Avatar name="Sita Sharma" size="sm" />
          <Avatar name="Ram Bahadur" size="md" />
          <Tooltip content="Helpful tooltip text">
            <Button variant="outline" size="sm">Hover me</Button>
          </Tooltip>
          <DropdownMenu
            trigger={
              <Button variant="outline" size="sm" icon={<MoreVertical className="w-4 h-4" />}>
                Menu
              </Button>
            }
            items={[
              { label: 'Edit', onClick: () => toast('Clicked Edit') },
              { label: 'Delete', danger: true, onClick: () => toast.error('Clicked Delete') },
            ]}
          />
        </div>
      </Card>

      {/* Tabs & Stepper */}
      <Card className="space-y-6">
        <h2 className="text-lg font-semibold">Tabs & Stepper</h2>
        <Tabs
          tabs={[
            { id: 'all', label: 'All' },
            { id: 'open', label: 'Open' },
            { id: 'resolved', label: 'Resolved' },
          ]}
          activeTab={tab}
          onChange={setTab}
        />
        <Stepper
          currentStep={1}
          steps={[
            { id: '1', title: 'Account', description: 'Done' },
            { id: '2', title: 'Business Info', description: 'Current' },
            { id: '3', title: 'Invite Team', description: 'Optional' },
          ]}
        />
      </Card>

      {/* Overlays */}
      <Card className="space-y-4">
        <h2 className="text-lg font-semibold">Modal, Confirmation Dialog & Drawer</h2>
        <div className="flex flex-wrap gap-3">
          <Button variant="outline" onClick={() => setModalOpen(true)}>Open Modal</Button>
          <Button variant="danger" onClick={() => setConfirmOpen(true)}>Open Confirm Dialog</Button>
          <Button variant="secondary" onClick={() => setDrawerOpen(true)}>Open Drawer</Button>
        </div>
      </Card>

      {/* Table with Pagination */}
      <Card padding="none">
        <div className="px-6 py-4 border-b border-gray-200">
          <h2 className="text-lg font-semibold">Table with Pagination</h2>
        </div>
        <Table
          columns={[
            { key: 'name', header: 'Name', render: (r) => r.name },
            { key: 'status', header: 'Status', render: (r) => <Badge variant="success">{r.status}</Badge> },
          ]}
          data={[
            { id: '1', name: 'Himalayan Store', status: 'Active' },
            { id: '2', name: 'Kathmandu Cafe', status: 'Active' },
          ]}
          rowKey={(r) => r.id}
          page={page}
          pageSize={1}
          total={2}
          onPageChange={setPage}
        />
      </Card>

      {/* Feedback States */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <Card className="space-y-3">
          <h2 className="text-lg font-semibold">Skeleton & Spinner</h2>
          <div className="flex items-center gap-3">
            <Spinner size="sm" />
            <Spinner size="md" />
          </div>
          <Skeleton className="h-4 w-3/4" />
          <Skeleton className="h-4 w-1/2" />
        </Card>
        <Card>
          <EmptyState
            icon={<Inbox className="w-10 h-10" />}
            title="Empty State"
            description="Honest message when no items exist."
          />
        </Card>
      </div>

      <ErrorState onRetry={() => toast('Retrying...')} />

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Example Modal">
        <p className="text-sm text-gray-600">Accessible modal with Escape key support.</p>
      </Modal>
      <ConfirmDialog
        open={confirmOpen}
        onClose={() => setConfirmOpen(false)}
        onConfirm={() => setConfirmOpen(false)}
        title="Confirm Action"
        description="Are you sure you want to proceed?"
      />
      <Drawer open={drawerOpen} onClose={() => setDrawerOpen(false)} title="Example Drawer">
        <p className="text-sm text-gray-600">Slide-over drawer content.</p>
      </Drawer>
    </div>
  );
}
