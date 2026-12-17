import { useQuery } from '@tanstack/react-query';
import { useAuth } from '@/contexts/AuthContext';
import { Navigate } from 'react-router-dom';
import { api } from '@/services/api';
import Card from '@/components/ui/Card';
import PageHeader from '@/components/ui/PageHeader';

export default function AdminPage() {
  const { user } = useAuth();
  const overview = useQuery({
    queryKey: ['admin-overview'],
    queryFn: () => api.get<{ businesses: number; users: number; active_subscriptions: number; ai_runs: number }>('/admin/overview'),
  });
  const users = useQuery({
    queryKey: ['admin-users'],
    queryFn: () => api.get<{ items: Array<{ id: string; email: string; is_active: boolean; is_platform_admin: boolean }> }>('/admin/users'),
  });
  if (!user?.is_platform_admin) return <Navigate to="/dashboard" replace />;

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <PageHeader title="Platform Administration" description="Operational metadata only. Customer message content and knowledge documents are not displayed." />
      <div className="grid md:grid-cols-4 gap-3">
        {[
          ['Businesses', overview.data?.businesses],
          ['Users', overview.data?.users],
          ['Subscriptions', overview.data?.active_subscriptions],
          ['AI runs', overview.data?.ai_runs],
        ].map(([label, value]) => <Card key={String(label)} className="p-4"><p className="text-xs text-gray-500">{label}</p><p className="text-2xl font-semibold">{value ?? '—'}</p></Card>)}
      </div>
      <Card className="p-5">
        <h3 className="font-semibold mb-4">Users</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="text-left text-gray-500"><th>Email</th><th>Status</th><th>Admin</th></tr></thead>
            <tbody>{users.data?.items.map((row) => <tr key={row.id} className="border-t"><td className="py-2">{row.email}</td><td>{row.is_active ? 'Active' : 'Suspended'}</td><td>{row.is_platform_admin ? 'Yes' : 'No'}</td></tr>)}</tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
