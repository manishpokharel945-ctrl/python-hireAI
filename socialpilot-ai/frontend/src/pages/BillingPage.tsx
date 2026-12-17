import { useMutation, useQuery } from '@tanstack/react-query';
import toast from 'react-hot-toast';
import { useAuth } from '@/contexts/AuthContext';
import { api } from '@/services/api';
import Badge from '@/components/ui/Badge';
import Button from '@/components/ui/Button';
import Card from '@/components/ui/Card';
import PageHeader from '@/components/ui/PageHeader';
import Spinner from '@/components/ui/Spinner';

export default function BillingPage() {
  const { activeBusiness } = useAuth();
  const subscription = useQuery({
    queryKey: ['billing-subscription', activeBusiness?.id],
    queryFn: () => api.get<{ status: string; plan: { name: string } | null; cancel_at_period_end: boolean }>('/billing/subscription'),
    enabled: !!activeBusiness,
  });
  const plans = useQuery({
    queryKey: ['billing-plans'],
    queryFn: () => api.get<{ items: Array<{ code: string; name: string; currency: string; price_amount: number; billing_interval: string }> }>('/billing/plans'),
  });
  const usage = useQuery({
    queryKey: ['billing-usage', activeBusiness?.id],
    queryFn: () => api.get<{ items: Array<{ metric: string; count: number; limit: number | null; percentage: number | null; warning: 'ok' | 'warning' | 'limit' }> }>('/billing/usage'),
    enabled: !!activeBusiness,
  });
  const invoices = useQuery({
    queryKey: ['billing-invoices', activeBusiness?.id],
    queryFn: () => api.get<{ items: Array<{ id: string; invoice_number: string; currency: string; amount: number; status: string }> }>('/billing/invoices'),
    enabled: !!activeBusiness,
  });
  const cancelMutation = useMutation({
    mutationFn: () => api.post('/billing/cancel'),
    onSuccess: () => toast.success('Cancellation scheduled for the end of the period.'),
  });

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <PageHeader title="Billing & Subscription" description="Current plan, usage allowances, invoices, and cancellation." />
      {subscription.isLoading ? <Spinner /> : (
        <Card className="p-5">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <p className="text-xs uppercase text-gray-500">Current plan</p>
              <h2 className="text-xl font-semibold text-gray-900">{subscription.data?.plan?.name || 'No paid plan'}</h2>
              <Badge variant={subscription.data?.status === 'active' ? 'success' : 'warning'}>{subscription.data?.status || 'unknown'}</Badge>
            </div>
            {subscription.data?.status && subscription.data.status !== 'none' && (
              <Button variant="outline" loading={cancelMutation.isPending} onClick={() => cancelMutation.mutate()} disabled={subscription.data?.cancel_at_period_end}>
                {subscription.data?.cancel_at_period_end ? 'Cancellation scheduled' : 'Cancel at period end'}
              </Button>
            )}
          </div>
        </Card>
      )}

      <div className="grid md:grid-cols-2 gap-4">
        <Card className="p-5">
          <h3 className="font-semibold mb-4">Usage</h3>
          {(usage.data?.items || []).length === 0 ? (
            <p className="text-sm text-gray-500">No usage recorded for the current billing period.</p>
          ) : usage.data?.items.map((item) => (
            <div key={item.metric} className="mb-4">
              <div className="flex justify-between text-sm"><span>{item.metric.replace(/_/g, ' ')}</span><span>{item.count}{item.limit ? ` / ${item.limit}` : ''}</span></div>
              {item.limit && <div className="mt-2 h-2 rounded bg-gray-100"><div className={`h-2 rounded ${item.warning !== 'ok' ? 'bg-warning-500' : 'bg-accent-500'}`} style={{ width: `${Math.min(item.percentage || 0, 100)}%` }} /></div>}
              {item.warning !== 'ok' && <p className="text-xs text-warning-700 mt-1">{item.warning === 'limit' ? 'Allowance reached' : 'Usage has reached 80%'}</p>}
            </div>
          ))}
        </Card>
        <Card className="p-5">
          <h3 className="font-semibold mb-4">Available plans</h3>
          {(plans.data?.items || []).map((plan) => (
            <div key={plan.code} className="flex justify-between items-center border-b border-gray-100 py-3 last:border-0">
              <div><p className="font-medium">{plan.name}</p><p className="text-xs text-gray-500">{plan.currency} {plan.price_amount} / {plan.billing_interval}</p></div>
              <Button size="sm" variant="outline" onClick={() => toast('Checkout is unavailable until a real payment provider is configured.', { icon: 'i' })}>Choose</Button>
            </div>
          ))}
        </Card>
      </div>

      <Card className="p-5">
        <h3 className="font-semibold mb-4">Invoices</h3>
        {(invoices.data?.items || []).length === 0 ? <p className="text-sm text-gray-500">No verified payment invoices are available.</p> : (
          <div className="space-y-2">{invoices.data?.items.map((invoice) => <div key={invoice.id} className="flex justify-between text-sm"><span>{invoice.invoice_number}</span><span>{invoice.currency} {invoice.amount} • {invoice.status}</span></div>)}</div>
        )}
      </Card>
    </div>
  );
}
