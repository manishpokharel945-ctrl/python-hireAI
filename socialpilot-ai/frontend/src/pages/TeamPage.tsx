import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Shield, Trash2, UserPlus, Users } from 'lucide-react';
import toast from 'react-hot-toast';
import { useAuth } from '@/contexts/AuthContext';
import { usePermission } from '@/hooks/usePermission';
import { api } from '@/services/api';
import type { ApiError, BusinessMember } from '@/types';
import Avatar from '@/components/ui/Avatar';
import Badge from '@/components/ui/Badge';
import Button from '@/components/ui/Button';
import Card from '@/components/ui/Card';
import Checkbox from '@/components/ui/Checkbox';
import ConfirmDialog from '@/components/ui/ConfirmDialog';
import Drawer from '@/components/ui/Drawer';
import EmptyState from '@/components/ui/EmptyState';
import ErrorState from '@/components/ui/ErrorState';
import Input from '@/components/ui/Input';
import Modal from '@/components/ui/Modal';
import PageHeader from '@/components/ui/PageHeader';
import SearchInput from '@/components/ui/SearchInput';
import Select from '@/components/ui/Select';
import Skeleton from '@/components/ui/Skeleton';
import Table, { type Column } from '@/components/ui/Table';

const CUSTOMIZABLE_PERMISSIONS = [
  { key: 'business.edit', label: 'Edit business profile' },
  { key: 'inbox.view_all', label: 'View all inbox conversations' },
  { key: 'inbox.assign', label: 'Assign conversations' },
  { key: 'ai.configure', label: 'Configure AI assistant' },
  { key: 'ai.pause', label: 'Pause/resume AI' },
  { key: 'content.approve', label: 'Approve content posts' },
  { key: 'content.publish', label: 'Publish/schedule posts' },
  { key: 'leads.manage', label: 'Manage leads' },
  { key: 'knowledge.manage', label: 'Manage knowledge base' },
];

export default function TeamPage() {
  const [inviteOpen, setInviteOpen] = useState(false);
  const [inviteEmail, setInviteEmail] = useState('');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [editingMember, setEditingMember] = useState<BusinessMember | null>(null);
  const [grantedPerms, setGrantedPerms] = useState<string[]>([]);
  const [removingMember, setRemovingMember] = useState<BusinessMember | null>(null);

  const canManage = usePermission('team.manage');
  const canManagePerms = usePermission('team.manage_permissions');
  const { activeBusiness } = useAuth();
  const queryClient = useQueryClient();

  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['team-members', activeBusiness?.id],
    queryFn: () => api.get<{ items: BusinessMember[]; total: number }>('/team/members'),
    enabled: !!activeBusiness,
  });

  const inviteMutation = useMutation({
    mutationFn: (body: { email: string; role: string }) => api.post('/team/invite', body),
    onSuccess: () => {
      toast.success('Invitation sent!');
      setInviteOpen(false);
      setInviteEmail('');
      queryClient.invalidateQueries({ queryKey: ['team-members'] });
    },
    onError: (err: ApiError) => toast.error(err.message || 'Failed to send invitation'),
  });

  const roleMutation = useMutation({
    mutationFn: ({ id, role }: { id: string; role: string }) =>
      api.patch(`/team/members/${id}/role`, { role }),
    onSuccess: () => {
      toast.success('Role updated');
      queryClient.invalidateQueries({ queryKey: ['team-members'] });
    },
    onError: (err: ApiError) => toast.error(err.message || 'Failed to update role'),
  });

  const permsMutation = useMutation({
    mutationFn: ({ id, granted }: { id: string; granted: string[] }) =>
      api.patch(`/team/members/${id}/permissions`, {
        permissions: { granted, revoked: [] },
      }),
    onSuccess: () => {
      toast.success('Permissions updated');
      setEditingMember(null);
      queryClient.invalidateQueries({ queryKey: ['team-members'] });
    },
    onError: (err: ApiError) => toast.error(err.message || 'Failed to update permissions'),
  });

  const removeMutation = useMutation({
    mutationFn: (memberId: string) => api.delete(`/team/members/${memberId}`),
    onSuccess: () => {
      toast.success('Member removed');
      setRemovingMember(null);
      queryClient.invalidateQueries({ queryKey: ['team-members'] });
    },
    onError: (err: ApiError) => toast.error(err.message || 'Failed to remove member'),
  });

  const filtered = useMemo(() => {
    const items = data?.items || [];
    if (!search.trim()) return items;
    const q = search.toLowerCase();
    return items.filter(
      (m) =>
        (m.user_full_name || '').toLowerCase().includes(q) ||
        (m.user_email || m.invitation_email || '').toLowerCase().includes(q)
    );
  }, [data, search]);

  const pageSize = 10;
  const paged = filtered.slice((page - 1) * pageSize, page * pageSize);

  const columns: Column<BusinessMember>[] = [
    {
      key: 'member',
      header: 'Member',
      render: (m) => (
        <div className="flex items-center gap-3">
          <Avatar name={m.user_full_name || m.invitation_email || ''} src={m.user_avatar_url} size="sm" />
          <div>
            <p className="font-medium text-gray-900">{m.user_full_name || 'Pending Invitation'}</p>
            <p className="text-xs text-gray-500">{m.user_email || m.invitation_email}</p>
          </div>
        </div>
      ),
    },
    {
      key: 'role',
      header: 'Role',
      render: (m) =>
        canManage && m.role !== 'owner' && m.status === 'active' ? (
          <Select
            aria-label="Member role"
            value={m.role}
            onChange={(e) => roleMutation.mutate({ id: m.id, role: e.target.value })}
            options={[
              { value: 'staff', label: 'Staff' },
              { value: 'owner', label: 'Owner' },
            ]}
            className="w-28 py-1 text-xs"
          />
        ) : (
          <Badge variant={m.role === 'owner' ? 'info' : 'default'}>{m.role}</Badge>
        ),
    },
    {
      key: 'status',
      header: 'Status',
      render: (m) => (
        <Badge
          dot
          variant={
            m.status === 'active' ? 'success' : m.status === 'invited' ? 'warning' : 'error'
          }
        >
          {m.status}
        </Badge>
      ),
    },
    {
      key: 'joined',
      header: 'Joined',
      render: (m) => (
        <span className="text-gray-500">
          {m.joined_at ? new Date(m.joined_at).toLocaleDateString() : '—'}
        </span>
      ),
    },
    ...(canManage || canManagePerms
      ? [
          {
            key: 'actions',
            header: 'Actions',
            align: 'right' as const,
            render: (m: BusinessMember) =>
              m.role !== 'owner' ? (
                <div className="flex items-center justify-end gap-1">
                  {canManagePerms && (
                    <Button
                      variant="ghost"
                      size="sm"
                      aria-label="Edit permissions"
                      onClick={() => {
                        setEditingMember(m);
                        setGrantedPerms(m.permissions?.granted || []);
                      }}
                    >
                      <Shield className="w-4 h-4 text-gray-600" />
                    </Button>
                  )}
                  {canManage && m.status !== 'suspended' && (
                    <Button
                      variant="ghost"
                      size="sm"
                      aria-label="Remove member"
                      onClick={() => setRemovingMember(m)}
                    >
                      <Trash2 className="w-4 h-4 text-error-500" />
                    </Button>
                  )}
                </div>
              ) : null,
          },
        ]
      : []),
  ];

  return (
    <div className="p-6 max-w-5xl mx-auto">
      <PageHeader
        title="Team Management"
        description="Invite staff and manage role-based permissions"
        breadcrumbs={[{ label: 'Overview', to: '/dashboard' }, { label: 'Team Management' }]}
        actions={
          canManage ? (
            <Button icon={<UserPlus className="w-4 h-4" />} onClick={() => setInviteOpen(true)}>
              Invite Member
            </Button>
          ) : undefined
        }
      />

      {isLoading ? (
        <Card className="space-y-3">
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-12 w-full" />
          <Skeleton className="h-12 w-full" />
        </Card>
      ) : isError ? (
        <ErrorState
          message={(error as unknown as ApiError)?.message || 'Could not load team members.'}
          onRetry={() => refetch()}
        />
      ) : filtered.length === 0 && !search ? (
        <Card>
          <EmptyState
            icon={<Users className="w-12 h-12" />}
            title="No team members yet"
            description="Invite staff to collaborate on customer conversations and content."
            action={
              canManage ? <Button onClick={() => setInviteOpen(true)}>Invite Member</Button> : undefined
            }
          />
        </Card>
      ) : (
        <Card padding="none">
          <div className="p-4 border-b border-gray-200">
            <SearchInput
              value={search}
              onValueChange={(v) => {
                setSearch(v);
                setPage(1);
              }}
              placeholder="Search members by name or email..."
              className="max-w-sm"
            />
          </div>
          <Table
            columns={columns}
            data={paged}
            rowKey={(m) => m.id}
            page={page}
            pageSize={pageSize}
            total={filtered.length}
            onPageChange={setPage}
          />
        </Card>
      )}

      {/* Invite Modal */}
      <Modal open={inviteOpen} onClose={() => setInviteOpen(false)} title="Invite Team Member">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            inviteMutation.mutate({ email: inviteEmail, role: 'staff' });
          }}
          className="space-y-4"
        >
          <Input
            label="Email Address"
            type="email"
            value={inviteEmail}
            onChange={(e) => setInviteEmail(e.target.value)}
            required
            placeholder="colleague@business.com"
          />
          <Select
            label="Role"
            value="staff"
            disabled
            options={[{ value: 'staff', label: 'Staff Member' }]}
          />
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setInviteOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" loading={inviteMutation.isPending}>
              Send Invitation
            </Button>
          </div>
        </form>
      </Modal>

      {/* Edit Staff Permissions Drawer */}
      <Drawer
        open={!!editingMember}
        onClose={() => setEditingMember(null)}
        title={`Permissions — ${editingMember?.user_full_name || editingMember?.invitation_email || ''}`}
      >
        <p className="text-sm text-gray-500 mb-4">
          Grant additional permissions beyond default staff access.
        </p>
        <div className="space-y-3">
          {CUSTOMIZABLE_PERMISSIONS.map((perm) => (
            <Checkbox
              key={perm.key}
              label={perm.label}
              description={perm.key}
              checked={grantedPerms.includes(perm.key)}
              onChange={(e) => {
                if (e.target.checked) {
                  setGrantedPerms((p) => [...p, perm.key]);
                } else {
                  setGrantedPerms((p) => p.filter((k) => k !== perm.key));
                }
              }}
            />
          ))}
        </div>
        <div className="flex justify-end gap-2 mt-6 pt-4 border-t border-gray-200">
          <Button variant="outline" onClick={() => setEditingMember(null)}>
            Cancel
          </Button>
          <Button
            loading={permsMutation.isPending}
            onClick={() =>
              editingMember &&
              permsMutation.mutate({ id: editingMember.id, granted: grantedPerms })
            }
          >
            Save Permissions
          </Button>
        </div>
      </Drawer>

      {/* Remove Member Confirmation */}
      <ConfirmDialog
        open={!!removingMember}
        onClose={() => setRemovingMember(null)}
        onConfirm={() =>
          removingMember ? removeMutation.mutateAsync(removingMember.id) : Promise.resolve()
        }
        title="Remove Team Member"
        description={`Remove ${removingMember?.user_full_name || removingMember?.invitation_email} from this workspace?`}
        confirmLabel="Remove Member"
        loading={removeMutation.isPending}
      />
    </div>
  );
}
