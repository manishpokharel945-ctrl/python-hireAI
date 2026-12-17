import { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import toast from 'react-hot-toast';
import { api } from '@/services/api';
import type { ApiError } from '@/types';
import Button from '@/components/ui/Button';
import Card from '@/components/ui/Card';
import Checkbox from '@/components/ui/Checkbox';
import ErrorState from '@/components/ui/ErrorState';
import PageHeader from '@/components/ui/PageHeader';
import Spinner from '@/components/ui/Spinner';

interface DiscoveredPage {
  platform: string;
  platform_account_id: string;
  display_name: string;
  username: string | null;
  warning: string | null;
  already_connected_elsewhere: boolean;
  linked_instagram: {
    platform_account_id: string;
    display_name: string;
    username: string | null;
    already_connected_elsewhere: boolean;
  } | null;
}

interface CallbackResult {
  selection_token: string;
  granted_scopes: string[];
  missing_scopes: string[];
  accounts: DiscoveredPage[];
}

export default function MetaCallbackPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');
  const [data, setData] = useState<CallbackResult | null>(null);
  const [selected, setSelected] = useState<Record<string, boolean>>({});

  useEffect(() => {
    const code = params.get('code');
    const state = params.get('state');
    const error = params.get('error');
    const errorDesc = params.get('error_description');

    (async () => {
      try {
        const qs = new URLSearchParams();
        if (code) qs.set('code', code);
        if (state) qs.set('state', state);
        if (error) qs.set('error', error);
        if (errorDesc) qs.set('error_description', errorDesc);
        const res = await api.get<CallbackResult>(`/integrations/meta/callback?${qs.toString()}`);
        setData(res);
      } catch (err) {
        setErrorMsg((err as ApiError).message || 'Meta OAuth callback failed');
      } finally {
        setLoading(false);
      }
    })();
  }, [params]);

  const selectMutation = useMutation({
    mutationFn: () => {
      if (!data) return Promise.resolve([]);
      const accounts = Object.entries(selected)
        .filter(([, checked]) => checked)
        .map(([key]) => {
          const [platform, platform_account_id] = key.split(':');
          return { platform: platform as 'facebook' | 'instagram', platform_account_id };
        });
      return api.post('/integrations/meta/accounts/select', {
        selection_token: data.selection_token,
        accounts,
      });
    },
    onSuccess: () => {
      toast.success('Selected social accounts connected!');
      queryClient.invalidateQueries({ queryKey: ['social-accounts'] });
      navigate('/social-accounts');
    },
    onError: (err: ApiError) => toast.error(err.message || 'Failed to connect accounts'),
  });

  if (loading) {
    return (
      <div className="p-12 flex flex-col items-center gap-3">
        <Spinner size="lg" />
        <p className="text-sm text-gray-600">Finishing Meta authorization...</p>
      </div>
    );
  }

  if (errorMsg || !data) {
    return (
      <div className="p-6 max-w-2xl mx-auto">
        <ErrorState
          title="Connection Failed"
          message={errorMsg}
          onRetry={() => navigate('/social-accounts')}
        />
      </div>
    );
  }

  const anySelected = Object.values(selected).some(Boolean);

  return (
    <div className="p-6 max-w-3xl mx-auto space-y-6">
      <PageHeader
        title="Select Accounts to Connect"
        description="Choose the Facebook Pages and linked Instagram Professional accounts for this workspace."
      />

      {data.missing_scopes.length > 0 && (
        <div className="p-4 rounded-xl bg-warning-50 text-warning-700 text-sm">
          Some requested permissions were not granted ({data.missing_scopes.join(', ')}).
          Messaging may be limited until you reconnect and approve them.
        </div>
      )}

      <div className="space-y-4">
        {data.accounts.map((page) => {
          const fbKey = `facebook:${page.platform_account_id}`;
          const ig = page.linked_instagram;
          const igKey = ig ? `instagram:${ig.platform_account_id}` : '';
          return (
            <Card key={page.platform_account_id} className="space-y-3">
              <Checkbox
                label={`Facebook Page: ${page.display_name}`}
                description={
                  page.already_connected_elsewhere
                    ? 'Already connected to another workspace in SocialPilot AI'
                    : page.username
                      ? `@${page.username}`
                      : undefined
                }
                disabled={page.already_connected_elsewhere}
                checked={Boolean(selected[fbKey])}
                onChange={(e) => setSelected((s) => ({ ...s, [fbKey]: e.target.checked }))}
              />

              {ig ? (
                <div className="pl-6 pt-2 border-t border-gray-100">
                  <Checkbox
                    label={`Linked Instagram: ${ig.display_name}`}
                    description={
                      ig.already_connected_elsewhere
                        ? 'Already connected to another workspace in SocialPilot AI'
                        : ig.username
                          ? `@${ig.username}`
                          : undefined
                    }
                    disabled={ig.already_connected_elsewhere}
                    checked={Boolean(selected[igKey])}
                    onChange={(e) => setSelected((s) => ({ ...s, [igKey]: e.target.checked }))}
                  />
                </div>
              ) : (
                page.warning && <p className="text-xs text-gray-500 pl-6">{page.warning}</p>
              )}
            </Card>
          );
        })}
      </div>

      <div className="flex justify-end gap-3">
        <Button variant="outline" onClick={() => navigate('/social-accounts')}>
          Cancel
        </Button>
        <Button
          disabled={!anySelected}
          loading={selectMutation.isPending}
          onClick={() => selectMutation.mutate()}
        >
          Connect Selected Accounts
        </Button>
      </div>
    </div>
  );
}
