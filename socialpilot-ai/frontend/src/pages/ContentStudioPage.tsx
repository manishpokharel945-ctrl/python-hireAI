import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Plus, Sparkles, CalendarClock, CheckCircle2 } from 'lucide-react';
import toast from 'react-hot-toast';
import { useAuth } from '@/contexts/AuthContext';
import { usePermission } from '@/hooks/usePermission';
import { api } from '@/services/api';
import type { ApiError, ContentPostItem, SocialAccount } from '@/types';
import Badge from '@/components/ui/Badge';
import Button from '@/components/ui/Button';
import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import Input from '@/components/ui/Input';
import Modal from '@/components/ui/Modal';
import PageHeader from '@/components/ui/PageHeader';
import Select from '@/components/ui/Select';
import Spinner from '@/components/ui/Spinner';
import Textarea from '@/components/ui/Textarea';

export default function ContentStudioPage() {
  const { activeBusiness } = useAuth();
  const queryClient = useQueryClient();
  const canCreate = usePermission('content.create');
  const canApprove = usePermission('content.approve');
  const canPublish = usePermission('content.publish');
  const [status, setStatus] = useState('');
  const [editorOpen, setEditorOpen] = useState(false);
  const [schedulePost, setSchedulePost] = useState<ContentPostItem | null>(null);
  const [form, setForm] = useState({
    title: '',
    caption: '',
    hashtags: '',
    language: 'en',
    tone: 'friendly',
  });
  const [generateBrief, setGenerateBrief] = useState('');
  const [scheduledFor, setScheduledFor] = useState('');
  const [selectedAccountIds, setSelectedAccountIds] = useState<string[]>([]);

  const postsQuery = useQuery({
    queryKey: ['content-posts', activeBusiness?.id, status],
    queryFn: () =>
      api.get<{ items: ContentPostItem[]; total: number }>(
        `/content${status ? `?status=${encodeURIComponent(status)}` : ''}`
      ),
    enabled: !!activeBusiness,
  });

  const accountsQuery = useQuery({
    queryKey: ['social-accounts', activeBusiness?.id],
    queryFn: () => api.get<{ items: SocialAccount[]; total: number }>('/social-accounts'),
    enabled: !!activeBusiness,
  });

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ['content-posts'] });
  };

  const saveMutation = useMutation({
    mutationFn: (payload: Record<string, unknown>) => api.post<ContentPostItem>('/content', payload),
    onSuccess: () => {
      toast.success('Draft created.');
      setEditorOpen(false);
      setForm({ title: '', caption: '', hashtags: '', language: 'en', tone: 'friendly' });
      invalidate();
    },
    onError: (error: ApiError) => toast.error(error.message),
  });

  const generateMutation = useMutation({
    mutationFn: () =>
      api.post<{ title: string; caption: string; hashtags: string[] }>('/content/generate', {
        brief: generateBrief,
        language: form.language,
        tone: form.tone,
      }),
    onSuccess: (data) => {
      setForm({
        ...form,
        title: data.title,
        caption: data.caption,
        hashtags: data.hashtags.join(' '),
      });
      toast.success('AI draft generated.');
    },
    onError: (error: ApiError) => toast.error(error.message),
  });

  const actionMutation = useMutation({
    mutationFn: ({ id, action }: { id: string; action: 'submit' | 'approve' | 'reject' }) =>
      api.post<ContentPostItem>(`/content/${id}/${action}`, action === 'reject' ? { reason: 'Rejected by reviewer' } : undefined),
    onSuccess: () => {
      toast.success('Content status updated.');
      invalidate();
    },
    onError: (error: ApiError) => toast.error(error.message),
  });

  const scheduleMutation = useMutation({
    mutationFn: () =>
      api.post<ContentPostItem>(`/content/${schedulePost?.id}/schedule`, {
        social_account_ids: selectedAccountIds,
        scheduled_for: new Date(scheduledFor).toISOString(),
      }),
    onSuccess: () => {
      toast.success('Post scheduled.');
      setSchedulePost(null);
      invalidate();
    },
    onError: (error: ApiError) => toast.error(error.message),
  });

  const saveDraft = () => {
    saveMutation.mutate({
      title: form.title || null,
      caption: form.caption,
      hashtags: form.hashtags.split(/\s+/).map((tag) => tag.trim()).filter(Boolean),
      language: form.language,
      tone: form.tone,
    });
  };

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <PageHeader
        title="Content Studio"
        description="Create, generate, approve, and schedule social media posts."
        actions={
          canCreate ? (
            <Button icon={<Plus className="w-4 h-4" />} onClick={() => setEditorOpen(true)}>
              New Post
            </Button>
          ) : undefined
        }
      />

      <div className="flex flex-wrap gap-2">
        {[
          { value: '', label: 'All' },
          { value: 'draft', label: 'Draft' },
          { value: 'pending_approval', label: 'Pending approval' },
          { value: 'approved', label: 'Approved' },
          { value: 'scheduled', label: 'Scheduled' },
          { value: 'published', label: 'Published' },
        ].map(({ value, label }) => (
          <Button key={value} size="sm" variant={status === value ? 'primary' : 'outline'} onClick={() => setStatus(value)}>
            {label}
          </Button>
        ))}
      </div>

      {postsQuery.isLoading ? (
        <div className="flex justify-center py-12"><Spinner /></div>
      ) : (postsQuery.data?.items || []).length === 0 ? (
        <EmptyState icon={<Sparkles className="w-10 h-10" />} title="No content posts" description="Create your first post or generate one with AI." />
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {postsQuery.data?.items.map((post) => (
            <Card key={post.id} className="p-5 space-y-4">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h3 className="font-semibold text-gray-900">{post.title || 'Untitled post'}</h3>
                  <p className="text-xs text-gray-500 mt-1">{new Date(post.created_at).toLocaleString()}</p>
                </div>
                <Badge variant={post.status === 'published' ? 'success' : post.status === 'rejected' ? 'error' : 'default'}>
                  {post.status.replace(/_/g, ' ')}
                </Badge>
              </div>
              <p className="text-sm text-gray-700 whitespace-pre-wrap line-clamp-5">{post.caption}</p>
              {(post.hashtags || []).length > 0 && (
                <p className="text-xs text-accent-700">{post.hashtags?.join(' ')}</p>
              )}
              <div className="flex flex-wrap gap-2">
                {canCreate && post.status === 'draft' && (
                  <Button size="sm" variant="outline" onClick={() => actionMutation.mutate({ id: post.id, action: 'submit' })}>
                    Submit
                  </Button>
                )}
                {canApprove && post.status === 'pending_approval' && (
                  <>
                    <Button size="sm" onClick={() => actionMutation.mutate({ id: post.id, action: 'approve' })} icon={<CheckCircle2 className="w-4 h-4" />}>
                      Approve
                    </Button>
                    <Button size="sm" variant="outline" onClick={() => actionMutation.mutate({ id: post.id, action: 'reject' })}>
                      Reject
                    </Button>
                  </>
                )}
                {canPublish && post.status === 'approved' && (
                  <Button size="sm" variant="outline" icon={<CalendarClock className="w-4 h-4" />} onClick={() => setSchedulePost(post)}>
                    Schedule
                  </Button>
                )}
              </div>
            </Card>
          ))}
        </div>
      )}

      <Modal open={editorOpen} onClose={() => setEditorOpen(false)} title="Create Social Post" size="lg">
        <div className="space-y-4">
          <Textarea label="AI brief (optional)" value={generateBrief} onChange={(e) => setGenerateBrief(e.target.value)} placeholder="Example: Promote weekend momo offer, mention delivery in Kathmandu..." rows={3} />
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Select label="Language" value={form.language} onChange={(e) => setForm({ ...form, language: e.target.value })} options={[{ value: 'en', label: 'English' }, { value: 'ne', label: 'Nepali' }, { value: 'mixed', label: 'Mixed' }]} />
            <Select label="Tone" value={form.tone} onChange={(e) => setForm({ ...form, tone: e.target.value })} options={[{ value: 'friendly', label: 'Friendly' }, { value: 'professional', label: 'Professional' }, { value: 'playful', label: 'Playful' }]} />
          </div>
          <Button variant="outline" icon={<Sparkles className="w-4 h-4" />} loading={generateMutation.isPending} disabled={!generateBrief.trim()} onClick={() => generateMutation.mutate()}>
            Generate with AI
          </Button>
          <Input label="Title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
          <Textarea label="Caption" value={form.caption} onChange={(e) => setForm({ ...form, caption: e.target.value })} rows={7} />
          <Input label="Hashtags" value={form.hashtags} onChange={(e) => setForm({ ...form, hashtags: e.target.value })} placeholder="#SocialPilot #Nepal" />
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setEditorOpen(false)}>Cancel</Button>
            <Button loading={saveMutation.isPending} disabled={!form.caption.trim()} onClick={saveDraft}>Save Draft</Button>
          </div>
        </div>
      </Modal>

      <Modal open={!!schedulePost} onClose={() => setSchedulePost(null)} title="Schedule Post">
        <div className="space-y-4">
          <Input label="Date and time" type="datetime-local" value={scheduledFor} onChange={(e) => setScheduledFor(e.target.value)} />
          <div>
            <p className="text-sm font-medium text-gray-700 mb-2">Social accounts</p>
            <div className="space-y-2 max-h-48 overflow-y-auto">
              {(accountsQuery.data?.items || []).filter((account) => account.status === 'connected').map((account) => (
                <label key={account.id} className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={selectedAccountIds.includes(account.id)}
                    onChange={(e) => setSelectedAccountIds((ids) => e.target.checked ? [...ids, account.id] : ids.filter((id) => id !== account.id))}
                  />
                  {account.display_name || account.username || account.platform}
                  <span className="text-gray-400">({account.platform})</span>
                </label>
              ))}
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setSchedulePost(null)}>Cancel</Button>
            <Button loading={scheduleMutation.isPending} disabled={!scheduledFor || selectedAccountIds.length === 0} onClick={() => scheduleMutation.mutate()}>
              Schedule
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
