import { Clock } from 'lucide-react';
import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import PageHeader from '@/components/ui/PageHeader';

export default function ComingSoonPage({ title }: { title: string }) {
  return (
    <div className="p-6 max-w-4xl mx-auto">
      <PageHeader
        title={title}
        breadcrumbs={[{ label: 'Overview', to: '/dashboard' }, { label: title }]}
      />
      <Card>
        <EmptyState
          icon={<Clock className="w-12 h-12" />}
          title="Coming in a later milestone"
          description="This module will be implemented in an upcoming part of the build. No fake data or placeholder metrics are shown."
        />
      </Card>
    </div>
  );
}
