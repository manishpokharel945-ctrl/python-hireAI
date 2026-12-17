import { useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { AlertTriangle, Bot, FileText, MessageSquare, Plus, Share2, Users } from 'lucide-react';
import { useAuth } from '@/contexts/AuthContext';
import { usePermission, usePermissions } from '@/hooks/usePermission';
import { api } from '@/services/api';
import type { AISettingItem, SocialAccount } from '@/types';
import Button from '@/components/ui/Button';
import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import PageHeader from '@/components/ui/PageHeader';

export default function DashboardPage() {
  const { activeBusiness, businesses } = useAuth();
  const navigate = useNavigate();
  const canConnect = usePermission('accounts.connect');
  const canCreateContent = usePermission('content.create');
  const [canViewAssigned, canViewAll] = usePermissions([
    'inbox.view_assigned',
    'inbox.view_all',
  ]);
  const canViewInbox = canViewAssigned || canViewAll;
  const canManageTeam = usePermission('team.view');
  const canViewAccounts = usePermission('accounts.view');
  const canViewAI = usePermission('ai.view');

  const { data: accountsData } = useQuery({
    queryKey: ['social-accounts', activeBusiness?.id],
    queryFn: () => api.get<{ items: SocialAccount[]; total: number }>('/social-accounts'),
    enabled: !!activeBusiness && canViewAccounts,
  });

  const { data: unreadData } = useQuery({
    queryKey: ['unread-count', activeBusiness?.id],
    queryFn: () => api.get<{ unread_count: number }>('/conversations/unread-count'),
    enabled: !!activeBusiness && canViewInbox,
  });

  const { data: approvalCountData } = useQuery({
    queryKey: ['ai-approvals-count', activeBusiness?.id],
    queryFn: () => api.get<{ count: number }>('/ai/approvals/count'),
    enabled: !!activeBusiness && canViewAI,
  });

  const { data: aiSettingsData } = useQuery({
    queryKey: ['ai-settings', activeBusiness?.id],
    queryFn: () => api.get<AISettingItem>('/ai/settings'),
    enabled: !!activeBusiness && canViewAI,
  });

  if (businesses.length === 0) {
    return (
      <div className="p-6 max-w-4xl mx-auto">
        <EmptyState
          icon={<Plus className="w-12 h-12" />}
          title="Welcome to SocialPilot AI"
          description="Create your first business workspace to get started managing your social channels and customer conversations."
          action={<Button onClick={() => navigate('/business/new')}>Create Business Workspace</Button>}
        />
      </div>
    );
  }

  const activeAccounts = (accountsData?.items || []).filter((a) => a.status !== 'disconnected');
  const brokenAccounts = activeAccounts.filter(
    (a) => a.status !== 'connected' || a.missing_scopes.length > 0
  );

  const stats = [
    {
      label: 'Connected Accounts',
      value: String(activeAccounts.length),
      icon: Share2,
      note: activeAccounts.length === 0 ? 'No social accounts connected yet' : 'Live connected channels',
    },
    {
      label: 'Unread Messages',
      value: String(unreadData?.unread_count ?? 0),
      icon: MessageSquare,
      note: 'Across visible conversations',
    },
    {
      label: 'Pending Approvals',
      value: String(approvalCountData?.count ?? 0),
      icon: FileText,
      note: 'AI reply drafts awaiting human review',
    },
    {
      label: 'AI Assistant',
      value: aiSettingsData
        ? aiSettingsData.paused_at
          ? 'Paused'
          : aiSettingsData.automation_mode
        : '—',
      icon: Bot,
      note: aiSettingsData?.ai_usage
        ? `${aiSettingsData.ai_usage.used}/${aiSettingsData.ai_usage.limit} monthly replies`
        : 'Configure under AI Assistant',
    },
  ];

  const actions = [
    { label: 'Connect Account', icon: Share2, path: '/social-accounts', desc: 'Link Facebook or Instagram', show: canConnect },
    { label: 'View Inbox', icon: MessageSquare, path: '/inbox', desc: 'Customer messages', show: canViewInbox },
    { label: 'Create Post', icon: FileText, path: '/content', desc: 'Draft new content', show: canCreateContent },
    { label: 'Manage Team', icon: Users, path: '/team', desc: 'Invite & manage staff', show: canManageTeam },
  ].filter((a) => a.show);

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <PageHeader
        title="Overview"
        description={activeBusiness ? `${activeBusiness.name} • ${activeBusiness.timezone}` : 'Your dashboard'}
      />

      {brokenAccounts.length > 0 && (
        <div
          role="alert"
          className="p-4 rounded-xl border border-error-500/30 bg-error-50 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
        >
          <div className="flex items-start gap-3 text-sm text-error-700">
            <AlertTriangle className="w-5 h-5 shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold">
                {brokenAccounts.length} account(s) need attention
              </p>
              <p className="text-xs mt-0.5">
                Reconnect {brokenAccounts.map((a) => a.display_name || a.platform).join(', ')} to keep receiving messages.
              </p>
            </div>
          </div>
          <Button size="sm" variant="danger" onClick={() => navigate('/social-accounts')}>
            Review Accounts
          </Button>
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {stats.map((stat) => (
          <Card key={stat.label} className="flex items-start gap-4">
            <div className="p-2.5 rounded-lg bg-accent-50 shrink-0">
              <stat.icon className="w-5 h-5 text-accent-600" />
            </div>
            <div>
              <p className="text-sm text-gray-500">{stat.label}</p>
              <p className="text-2xl font-semibold text-gray-900 mt-0.5">{stat.value}</p>
              <p className="text-xs text-gray-400 mt-1">{stat.note}</p>
            </div>
          </Card>
        ))}
      </div>

      <div>
        <h2 className="text-lg font-semibold text-gray-900 mb-4">Quick Actions</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {actions.map((action) => (
            <Card
              key={action.label}
              className="hover:border-accent-300 transition-colors cursor-pointer"
              onClick={() => navigate(action.path)}
            >
              <action.icon className="w-7 h-7 text-accent-600 mb-3" />
              <h3 className="font-medium text-gray-900">{action.label}</h3>
              <p className="text-sm text-gray-500 mt-1">{action.desc}</p>
            </Card>
          ))}
        </div>
      </div>
    </div>
  );
}
