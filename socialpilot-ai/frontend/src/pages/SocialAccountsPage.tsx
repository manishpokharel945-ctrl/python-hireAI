import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  CheckCircle2,
  Facebook,
  Instagram,
  RefreshCw,
  Send,
  Terminal,
  Trash2,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { useAuth } from '@/contexts/AuthContext';
import { usePermission } from '@/hooks/usePermission';
import { useRealtimeEvents } from '@/hooks/useRealtimeEvents';
import { api } from '@/services/api';
import type { ApiError, PlatformCatalogItem, SocialAccount } from '@/types';
import Avatar from '@/components/ui/Avatar';
import Badge from '@/components/ui/Badge';
import Button from '@/components/ui/Button';
import Card from '@/components/ui/Card';
import ConfirmDialog from '@/components/ui/ConfirmDialog';
import EmptyState from '@/components/ui/EmptyState';
import ErrorState from '@/components/ui/ErrorState';
import Input from '@/components/ui/Input';
import Modal from '@/components/ui/Modal';
import PageHeader from '@/components/ui/PageHeader';
import Skeleton from '@/components/ui/Skeleton';

export default function SocialAccountsPage() {
  useRealtimeEvents();

  const { activeBusiness } = useAuth();
  const canConnect = usePermission('accounts.connect');
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  const [disconnectTarget, setDisconnectTarget] = useState<SocialAccount | null>(null);
  const [simulateAccount, setSimulateAccount] = useState<SocialAccount | null>(null);
  const [simBody, setSimBody] = useState('नमस्ते, यो कति पर्छ?');
  const [simSender, setSimSender] = useState('mock_customer_001');
  const [entitlementError, setEntitlementError] = useState<string | null>(null);

  const { data, isLoading, isError, error, refetch } = useQuery({
    queryKey: ['social-accounts', activeBusiness?.id],
    queryFn: () =>
      api.get<{
        items: SocialAccount[];
        total: number;
        available_platforms: PlatformCatalogItem[];
      }>('/social-accounts'),
    enabled: !!activeBusiness,
  });

  const connectMetaMutation = useMutation({
    mutationFn: (platform: 'facebook' | 'instagram') =>
      api.post<{ authorization_url: string }>(`/integrations/meta/connect?platform=${platform}`),
    onSuccess: (res) => {
      window.location.href = res.authorization_url;
    },
    onError: (err: ApiError) => {
      if (err.code === 'ENTITLEMENT_EXCEEDED') {
        setEntitlementError(err.message);
      } else {
        toast.error(err.message || 'Could not start Meta OAuth');
      }
    },
  });

  const connectMockMutation = useMutation({
    mutationFn: () =>
      api.post('/integrations/mock/connect', {
        display_name: 'Dev Store Page',
        username: 'dev_store',
      }),
    onSuccess: () => {
      toast.success('Development mock account connected');
      queryClient.invalidateQueries({ queryKey: ['social-accounts'] });
    },
    onError: (err: ApiError) => {
      if (err.code === 'ENTITLEMENT_EXCEEDED') {
        setEntitlementError(err.message);
      } else {
        toast.error(err.message || 'Could not connect mock account');
      }
    },
  });

  const checkMutation = useMutation({
    mutationFn: (id: string) => api.post(`/social-accounts/${id}/check`),
    onSuccess: () => {
      toast.success('Connection status checked');
      queryClient.invalidateQueries({ queryKey: ['social-accounts'] });
    },
    onError: (err: ApiError) => toast.error(err.message || 'Health check failed'),
  });

  const reconnectMutation = useMutation({
    mutationFn: (id: string) =>
      api.post<{ authorization_url: string }>(`/social-accounts/${id}/reconnect`),
    onSuccess: (res) => {
      window.location.href = res.authorization_url;
    },
    onError: (err: ApiError) => toast.error(err.message || 'Reconnect failed'),
  });

  const disconnectMutation = useMutation({
    mutationFn: (id: string) => api.delete(`/social-accounts/${id}`),
    onSuccess: () => {
      toast.success('Account disconnected');
      setDisconnectTarget(null);
      queryClient.invalidateQueries({ queryKey: ['social-accounts'] });
    },
    onError: (err: ApiError) => toast.error(err.message || 'Failed to disconnect'),
  });

  const simulateMutation = useMutation({
    mutationFn: (payload: { social_account_id: string; sender_id: string; body: string }) =>
      api.post('/integrations/mock/simulate-inbound', payload),
    onSuccess: () => {
      toast.success('Simulated customer message sent to inbox!');
      setSimulateAccount(null);
      queryClient.invalidateQueries({ queryKey: ['conversations'] });
      navigate('/inbox');
    },
    onError: (err: ApiError) => toast.error(err.message || 'Simulation failed'),
  });

  const activeAccounts = (data?.items || []).filter((a) => a.status !== 'disconnected');
  const mockAvailable = Boolean(
    import.meta.env.DEV && data?.available_platforms.some((p) => p.platform === 'mock')
  );

  return (
    <div className="p-6 max-w-6xl mx-auto space-y-8">
      <PageHeader
        title="Social Accounts"
        description="Connect official Facebook Pages and Instagram Professional accounts"
        breadcrumbs={[{ label: 'Overview', to: '/dashboard' }, { label: 'Social Accounts' }]}
      />

      {entitlementError && (
        <div
          role="alert"
          className="p-4 rounded-xl border border-warning-500/30 bg-warning-50 flex items-center justify-between gap-4"
        >
          <div className="flex items-center gap-3 text-sm text-warning-700">
            <AlertTriangle className="w-5 h-5 shrink-0" />
            <span>{entitlementError} Upgrade your plan to connect more accounts.</span>
          </div>
          <Button size="sm" variant="outline" onClick={() => navigate('/billing')}>
            View Plans
          </Button>
        </div>
      )}

      {/* Connect New Account */}
      <section>
        <h2 className="text-base font-semibold text-gray-900 mb-3">Connect a Channel</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          <Card className="flex flex-col justify-between gap-4">
            <div className="flex items-start gap-3">
              <div className="p-2.5 rounded-lg bg-blue-50 text-blue-600">
                <Facebook className="w-5 h-5" />
              </div>
              <div>
                <h3 className="font-semibold text-gray-900">Facebook Page</h3>
                <p className="text-xs text-gray-500 mt-0.5">
                  Official Messenger OAuth for customer DMs.
                </p>
              </div>
            </div>
            <Button
              size="sm"
              disabled={!canConnect}
              loading={connectMetaMutation.isPending}
              onClick={() => connectMetaMutation.mutate('facebook')}
            >
              Connect Facebook
            </Button>
          </Card>

          <Card className="flex flex-col justify-between gap-4">
            <div className="flex items-start gap-3">
              <div className="p-2.5 rounded-lg bg-pink-50 text-pink-600">
                <Instagram className="w-5 h-5" />
              </div>
              <div>
                <h3 className="font-semibold text-gray-900">Instagram Professional</h3>
                <p className="text-xs text-gray-500 mt-0.5">
                  Requires Business or Creator account linked to a Facebook Page.
                </p>
              </div>
            </div>
            <Button
              size="sm"
              disabled={!canConnect}
              loading={connectMetaMutation.isPending}
              onClick={() => connectMetaMutation.mutate('instagram')}
            >
              Connect Instagram
            </Button>
          </Card>

          {['WhatsApp Business', 'TikTok', 'LinkedIn'].map((name) => (
            <Card key={name} className="flex flex-col justify-between gap-4 opacity-75">
              <div>
                <div className="flex items-center justify-between">
                  <h3 className="font-semibold text-gray-900">{name}</h3>
                  <Badge>Coming soon</Badge>
                </div>
                <p className="text-xs text-gray-500 mt-1">
                  Planned adapter stub; not yet enabled.
                </p>
              </div>
              <Button size="sm" variant="outline" disabled>
                Coming Soon
              </Button>
            </Card>
          ))}

          {mockAvailable && (
            <Card className="flex flex-col justify-between gap-4 border-warning-500/40 bg-warning-50/30">
              <div className="flex items-start gap-3">
                <div className="p-2.5 rounded-lg bg-warning-50 text-warning-700">
                  <Terminal className="w-5 h-5" />
                </div>
                <div>
                  <div className="flex items-center gap-2">
                    <h3 className="font-semibold text-gray-900">Development Mock</h3>
                    <Badge variant="warning">Dev Only</Badge>
                  </div>
                  <p className="text-xs text-gray-600 mt-0.5">
                    Simulate inbound & outbound messages without Meta credentials.
                  </p>
                </div>
              </div>
              <Button
                size="sm"
                variant="secondary"
                disabled={!canConnect}
                loading={connectMockMutation.isPending}
                onClick={() => connectMockMutation.mutate()}
              >
                Connect Development Mock
              </Button>
            </Card>
          )}
        </div>
      </section>

      {/* Connected Accounts */}
      <section>
        <h2 className="text-base font-semibold text-gray-900 mb-3">Connected Accounts</h2>
        {isLoading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Skeleton className="h-40 w-full" />
            <Skeleton className="h-40 w-full" />
          </div>
        ) : isError ? (
          <ErrorState
            message={(error as unknown as ApiError)?.message || 'Failed to load accounts'}
            onRetry={() => refetch()}
          />
        ) : activeAccounts.length === 0 ? (
          <Card>
            <EmptyState
              title="No connected social accounts"
              description="Connect a Facebook Page or Instagram Professional account above to start receiving customer messages."
            />
          </Card>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {activeAccounts.map((acc) => {
              const needsAttention =
                acc.status !== 'connected' || acc.missing_scopes.length > 0;
              return (
                <Card key={acc.id} className="space-y-4">
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-center gap-3 min-w-0">
                      <Avatar name={acc.display_name || acc.platform} src={acc.profile_picture_url} />
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <h3 className="font-semibold text-gray-900 truncate">
                            {acc.display_name || acc.platform_account_id}
                          </h3>
                          {acc.is_mock && <Badge variant="warning">Development mock</Badge>}
                        </div>
                        <p className="text-xs text-gray-500 capitalize">
                          {acc.platform} {acc.username ? `• @${acc.username}` : ''}
                        </p>
                      </div>
                    </div>
                    <Badge
                      dot
                      variant={
                        acc.status === 'connected'
                          ? 'success'
                          : acc.status === 'revoked' || acc.status === 'error'
                            ? 'error'
                            : 'warning'
                      }
                    >
                      {acc.status}
                    </Badge>
                  </div>

                  {needsAttention && (
                    <div className="p-3 rounded-lg bg-error-50 text-error-700 text-xs space-y-1">
                      <p className="font-semibold">
                        Reconnect {acc.platform} account: {acc.last_error || 'permission check required'}
                      </p>
                      {acc.missing_scopes.length > 0 && (
                        <p>Missing permissions: {acc.missing_scopes.join(', ')}</p>
                      )}
                    </div>
                  )}

                  <div className="flex flex-wrap gap-1.5 text-xs">
                    {acc.capabilities.can_receive_messages && (
                      <Badge variant="info">
                        <CheckCircle2 className="w-3 h-3" /> Receive DMs
                      </Badge>
                    )}
                    {acc.capabilities.can_send_messages && (
                      <Badge variant="info">
                        <CheckCircle2 className="w-3 h-3" /> Send Replies
                      </Badge>
                    )}
                    {acc.capabilities.supports_attachments && <Badge>Attachments</Badge>}
                  </div>

                  <div className="text-xs text-gray-400">
                    Last checked:{' '}
                    {acc.last_synced_at ? new Date(acc.last_synced_at).toLocaleString() : 'Never'}
                  </div>

                  <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-gray-100">
                    <Button
                      size="sm"
                      variant="outline"
                      icon={<RefreshCw className="w-3.5 h-3.5" />}
                      loading={checkMutation.isPending}
                      onClick={() => checkMutation.mutate(acc.id)}
                    >
                      Check
                    </Button>
                    {canConnect && !acc.is_mock && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => reconnectMutation.mutate(acc.id)}
                      >
                        Reconnect
                      </Button>
                    )}
                    {acc.is_mock && import.meta.env.DEV && (
                      <Button
                        size="sm"
                        variant="secondary"
                        icon={<Send className="w-3.5 h-3.5" />}
                        onClick={() => setSimulateAccount(acc)}
                      >
                        Simulate Message
                      </Button>
                    )}
                    {canConnect && (
                      <Button
                        size="sm"
                        variant="ghost"
                        className="ml-auto text-error-600"
                        icon={<Trash2 className="w-3.5 h-3.5" />}
                        onClick={() => setDisconnectTarget(acc)}
                      >
                        Disconnect
                      </Button>
                    )}
                  </div>
                </Card>
              );
            })}
          </div>
        )}
      </section>

      {/* Disconnect Confirmation */}
      <ConfirmDialog
        open={!!disconnectTarget}
        onClose={() => setDisconnectTarget(null)}
        onConfirm={() =>
          disconnectTarget ? disconnectMutation.mutateAsync(disconnectTarget.id) : Promise.resolve()
        }
        title="Disconnect Social Account"
        description={`Disconnect "${disconnectTarget?.display_name}"? Tokens will be wiped immediately, while historical inbox conversations are preserved.`}
        confirmLabel="Disconnect"
        loading={disconnectMutation.isPending}
      />

      {/* Dev-only Mock Inbound Simulator Modal */}
      <Modal
        open={!!simulateAccount}
        onClose={() => setSimulateAccount(null)}
        title="Simulate Inbound Customer Message"
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!simulateAccount) return;
            simulateMutation.mutate({
              social_account_id: simulateAccount.id,
              sender_id: simSender,
              body: simBody,
            });
          }}
          className="space-y-4"
        >
          <Input
            label="Mock Customer ID"
            value={simSender}
            onChange={(e) => setSimSender(e.target.value)}
            required
          />
          <Input
            label="Message Text (EN or नेपाली)"
            value={simBody}
            onChange={(e) => setSimBody(e.target.value)}
            required
          />
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setSimulateAccount(null)}>
              Cancel
            </Button>
            <Button type="submit" loading={simulateMutation.isPending}>
              Inject Inbound Message
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
