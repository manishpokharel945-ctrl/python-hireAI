import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { BarChart, Bar, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { useAuth } from '@/contexts/AuthContext';
import { api } from '@/services/api';
import Badge from '@/components/ui/Badge';
import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import PageHeader from '@/components/ui/PageHeader';
import Spinner from '@/components/ui/Spinner';

interface AnalyticsResponse {
  data: Record<string, unknown>;
  metadata: { source: string; source_label: string; freshness: string | null; definition?: string };
}

export default function AnalyticsPage() {
  const { activeBusiness } = useAuth();
  const [range, setRange] = useState('30');
  const qs = `?from=${new Date(Date.now() - Number(range) * 86400000).toISOString()}`;

  const overview = useQuery({
    queryKey: ['analytics-overview', activeBusiness?.id, range],
    queryFn: () => api.get<AnalyticsResponse>(`/analytics/overview${qs}`),
    enabled: !!activeBusiness,
  });
  const messages = useQuery({
    queryKey: ['analytics-messages', activeBusiness?.id, range],
    queryFn: () => api.get<AnalyticsResponse>(`/analytics/messages${qs}`),
    enabled: !!activeBusiness,
  });
  const leads = useQuery({
    queryKey: ['analytics-leads', activeBusiness?.id, range],
    queryFn: () => api.get<AnalyticsResponse>(`/analytics/leads${qs}`),
    enabled: !!activeBusiness,
  });

  const overviewData = (overview.data?.data || {}) as Record<string, number>;
  const series = ((messages.data?.data || {}).series || []) as Array<{ date: string; direction: string; count: number }>;
  const leadStatus = (((leads.data?.data || {}).by_status || []) as Array<{ status: string; count: number }>).map((row) => ({ name: row.status, value: row.count }));

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <PageHeader title="Analytics" description="Application-derived metrics from SocialPilot records." />
      <div className="flex gap-2">
        {[{ value: '7', label: 'Last 7 days' }, { value: '30', label: 'Last 30 days' }].map(({ value, label }) => (
          <button key={value} onClick={() => setRange(value)} className={`px-3 py-1.5 rounded-lg text-sm border ${range === value ? 'border-accent-600 bg-accent-50 text-accent-700' : 'border-gray-300'}`}>{label}</button>
        ))}
      </div>

      {overview.isLoading ? <div className="flex justify-center py-12"><Spinner /></div> : (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {[
            ['Incoming', overviewData.incoming_messages],
            ['Outgoing', overviewData.outgoing_messages],
            ['Open', overviewData.open_conversations],
            ['Leads', overviewData.lead_count],
          ].map(([label, value]) => (
            <Card key={String(label)} className="p-4">
              <p className="text-xs text-gray-500">{label}</p>
              <p className="text-2xl font-semibold text-gray-900 mt-1">{value ?? 0}</p>
              <Badge size="sm" variant="default">Application-derived</Badge>
            </Card>
          ))}
        </div>
      )}

      <div className="grid md:grid-cols-2 gap-4">
        <Card className="p-4">
          <div className="flex items-center justify-between mb-4"><h3 className="font-semibold">Message volume</h3><Badge size="sm">Application-derived</Badge></div>
          {series.length === 0 ? <EmptyState title="No message data" description="No messages were recorded in this period." /> : (
            <div role="img" aria-label="Message volume chart">
              <ResponsiveContainer width="100%" height={260}>
                <LineChart data={series}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="date" /><YAxis allowDecimals={false} /><Tooltip /><Line type="monotone" dataKey="count" stroke="#0ea5e9" /></LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
        <Card className="p-4">
          <div className="flex items-center justify-between mb-4"><h3 className="font-semibold">Lead funnel</h3><Badge size="sm">Application-derived</Badge></div>
          {leadStatus.length === 0 ? <EmptyState title="No lead data" description="No leads were recorded in this period." /> : (
            <div role="img" aria-label="Lead status chart">
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={leadStatus}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="name" /><YAxis allowDecimals={false} /><Tooltip /><Bar dataKey="value" fill="#14b8a6" /></BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
