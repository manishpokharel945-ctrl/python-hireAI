import { useQuery } from '@tanstack/react-query';
import { CalendarDays } from 'lucide-react';
import { useAuth } from '@/contexts/AuthContext';
import { api } from '@/services/api';
import type { ContentPostItem } from '@/types';
import Badge from '@/components/ui/Badge';
import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import PageHeader from '@/components/ui/PageHeader';
import Spinner from '@/components/ui/Spinner';

export default function ContentCalendarPage() {
  const { activeBusiness } = useAuth();
  const postsQuery = useQuery({
    queryKey: ['content-calendar', activeBusiness?.id],
    queryFn: () => api.get<{ items: ContentPostItem[]; total: number }>('/content'),
    enabled: !!activeBusiness,
  });

  const scheduled = (postsQuery.data?.items || [])
    .flatMap((post) => post.schedules.map((schedule) => ({ post, schedule })))
    .filter(({ schedule }) => ['scheduled', 'retry', 'published', 'failed'].includes(schedule.status))
    .sort((a, b) => new Date(a.schedule.scheduled_for).getTime() - new Date(b.schedule.scheduled_for).getTime());

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <PageHeader title="Content Calendar" description="Review scheduled and published posts across connected accounts." />
      {postsQuery.isLoading ? (
        <div className="flex justify-center py-12"><Spinner /></div>
      ) : scheduled.length === 0 ? (
        <EmptyState icon={<CalendarDays className="w-10 h-10" />} title="No scheduled posts" description="Approve and schedule posts from Content Studio." />
      ) : (
        <div className="space-y-3">
          {scheduled.map(({ post, schedule }) => (
            <Card key={schedule.id} className="p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
              <div className="min-w-0">
                <p className="font-medium text-gray-900">{post.title || 'Untitled post'}</p>
                <p className="text-sm text-gray-500 mt-1">
                  {new Date(schedule.scheduled_for).toLocaleString()}
                </p>
                {schedule.last_error && <p className="text-xs text-error-600 mt-1">{schedule.last_error}</p>}
              </div>
              <Badge variant={schedule.status === 'published' ? 'success' : schedule.status === 'failed' ? 'error' : 'warning'}>
                {schedule.status}
              </Badge>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
