import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useInfiniteQuery, useQuery, useQueryClient } from '@tanstack/react-query';
import toast from 'react-hot-toast';
import { useAuth } from '@/contexts/AuthContext';
import { usePermission } from '@/hooks/usePermission';
import { useRealtimeEvents } from '@/hooks/useRealtimeEvents';
import { api } from '@/services/api';
import type {
  AISettingItem,
  AISuggestResponse,
  ApiError,
  BusinessMember,
  ConversationStatus,
  ConversationSummary,
  CursorResponse,
  MessageItem,
  SocialAccount,
} from '@/types';
import { cn } from '@/utils/cn';
import Drawer from '@/components/ui/Drawer';
import ErrorState from '@/components/ui/ErrorState';
import ConversationList, { type InboxFilters } from '@/features/inbox/ConversationList';
import MessageThread from '@/features/inbox/MessageThread';
import ConversationSidebar from '@/features/inbox/ConversationSidebar';

export default function InboxPage() {
  useRealtimeEvents();

  const { activeBusiness } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const canReply = usePermission('inbox.reply');
  const canAssign = usePermission('inbox.assign');
  const canManage = usePermission('inbox.manage');
  const canViewAI = usePermission('ai.view');
  const canPauseAI = usePermission('ai.pause');

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [aiSuggestion, setAiSuggestion] = useState<AISuggestResponse | null>(null);
  const [isSuggesting, setIsSuggesting] = useState(false);
  const [mobileShowThread, setMobileShowThread] = useState(false);
  const [tabletDrawerOpen, setTabletDrawerOpen] = useState(false);
  const [search, setSearch] = useState('');
  const [filters, setFilters] = useState<InboxFilters>({
    status: '',
    platform: '',
    assigned: '',
    unreadOnly: false,
  });

  const { data: accountsData } = useQuery({
    queryKey: ['social-accounts', activeBusiness?.id],
    queryFn: () => api.get<{ items: SocialAccount[]; total: number }>('/social-accounts'),
    enabled: !!activeBusiness,
  });

  const { data: teamData } = useQuery({
    queryKey: ['team-members', activeBusiness?.id],
    queryFn: () => api.get<{ items: BusinessMember[]; total: number }>('/team/members'),
    enabled: !!activeBusiness,
  });

  const { data: aiSettingsData } = useQuery({
    queryKey: ['ai-settings', activeBusiness?.id],
    queryFn: () => api.get<AISettingItem>('/ai/settings'),
    enabled: !!activeBusiness && canViewAI,
  });

  const convQuery = useInfiniteQuery({
    queryKey: ['conversations', activeBusiness?.id, search, filters],
    queryFn: ({ pageParam }) => {
      const params = new URLSearchParams();
      params.set('limit', '20');
      if (pageParam) params.set('cursor', pageParam);
      if (filters.status) params.set('status', filters.status);
      if (filters.platform) params.set('platform', filters.platform);
      if (filters.assigned) params.set('assigned_to', filters.assigned);
      if (filters.unreadOnly) params.set('unread_only', 'true');
      if (search.trim()) params.set('q', search.trim());
      return api.get<CursorResponse<ConversationSummary>>(`/conversations?${params.toString()}`);
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => (last.has_more && last.next_cursor ? last.next_cursor : undefined),
    enabled: !!activeBusiness,
  });

  const conversations = useMemo(
    () => convQuery.data?.pages.flatMap((p) => p.items) || [],
    [convQuery.data]
  );

  const selectedConvQuery = useQuery({
    queryKey: ['conversation', selectedId],
    queryFn: () => api.get<ConversationSummary>(`/conversations/${selectedId}`),
    enabled: !!selectedId,
  });

  const selectedConversation =
    selectedConvQuery.data || conversations.find((c) => c.id === selectedId) || null;

  const messagesQuery = useInfiniteQuery({
    queryKey: ['messages', selectedId],
    queryFn: ({ pageParam }) => {
      const params = new URLSearchParams({ limit: '30' });
      if (pageParam) params.set('cursor', pageParam);
      return api.get<CursorResponse<MessageItem>>(
        `/conversations/${selectedId}/messages?${params.toString()}`
      );
    },
    initialPageParam: undefined as string | undefined,
    getNextPageParam: (last) => (last.has_more && last.next_cursor ? last.next_cursor : undefined),
    enabled: !!selectedId,
  });

  const messages = useMemo(
    () => messagesQuery.data?.pages.flatMap((p) => p.items) || [],
    [messagesQuery.data]
  );

  const systemEvents = useMemo(
    () => messages.filter((m) => m.sender_type === 'system'),
    [messages]
  );

  const handleSelectConversation = async (id: string) => {
    setSelectedId(id);
    setAiSuggestion(null);
    setMobileShowThread(true);
    const conv = conversations.find((c) => c.id === id);
    if (conv && conv.unread_count > 0) {
      try {
        await api.post(`/conversations/${id}/read`);
        queryClient.invalidateQueries({ queryKey: ['conversations'] });
        queryClient.invalidateQueries({ queryKey: ['unread-count'] });
      } catch {
        // Ignore read-mark errors silently
      }
    }
  };

  useEffect(() => {
    setSelectedId(null);
    setMobileShowThread(false);
  }, [activeBusiness?.id]);

  const handleSend = async (body: string) => {
    if (!selectedId) return;
    const key =
      typeof crypto !== 'undefined' && crypto.randomUUID
        ? crypto.randomUUID()
        : `${Date.now()}-${Math.random()}`;
    try {
      await api.post(`/conversations/${selectedId}/messages`, {
        body,
        attachments: [],
        client_idempotency_key: key,
      });
      await queryClient.invalidateQueries({ queryKey: ['messages', selectedId] });
      await queryClient.invalidateQueries({ queryKey: ['conversations'] });
    } catch (err) {
      toast.error((err as ApiError).message || 'Failed to send reply');
      throw err;
    }
  };

  const handleRetry = async (msg: MessageItem) => {
    if (!selectedId || !msg.body) return;
    const key =
      typeof crypto !== 'undefined' && crypto.randomUUID
        ? crypto.randomUUID()
        : `${Date.now()}-retry-${Math.random()}`;
    try {
      await api.post(`/conversations/${selectedId}/messages`, {
        body: msg.body,
        attachments: msg.attachments || [],
        client_idempotency_key: key,
      });
      await queryClient.invalidateQueries({ queryKey: ['messages', selectedId] });
    } catch (err) {
      toast.error((err as ApiError).message || 'Retry failed');
    }
  };

  const handleAssign = async (assigneeId: string | null) => {
    if (!selectedId) return;
    try {
      await api.post(`/conversations/${selectedId}/assign`, { assignee_id: assigneeId });
      await queryClient.invalidateQueries({ queryKey: ['conversation', selectedId] });
      await queryClient.invalidateQueries({ queryKey: ['messages', selectedId] });
      await queryClient.invalidateQueries({ queryKey: ['conversations'] });
      toast.success('Assignment updated');
    } catch (err) {
      toast.error((err as ApiError).message || 'Failed to update assignment');
    }
  };

  const handleStatusChange = async (status: ConversationStatus) => {
    if (!selectedId) return;
    try {
      await api.patch(`/conversations/${selectedId}/status`, { status });
      await queryClient.invalidateQueries({ queryKey: ['conversation', selectedId] });
      await queryClient.invalidateQueries({ queryKey: ['messages', selectedId] });
      await queryClient.invalidateQueries({ queryKey: ['conversations'] });
      toast.success('Status updated');
    } catch (err) {
      toast.error((err as ApiError).message || 'Failed to update status');
    }
  };

  const handleSaveNotes = async (notes: string) => {
    if (!selectedId) return;
    try {
      await api.post(`/conversations/${selectedId}/notes`, { notes });
      await queryClient.invalidateQueries({ queryKey: ['conversation', selectedId] });
    } catch (err) {
      toast.error((err as ApiError).message || 'Failed to save notes');
    }
  };

  const handleSuggestAI = async (regenerate = false) => {
    if (!selectedId) return;
    setIsSuggesting(true);
    try {
      const suggestion = await api.post<AISuggestResponse>(
        `/ai/conversations/${selectedId}/suggest`,
        { regenerate }
      );
      setAiSuggestion(suggestion);
    } catch (err) {
      toast.error((err as ApiError).message || 'Could not generate AI suggestion');
    } finally {
      setIsSuggesting(false);
    }
  };

  const handleTogglePauseAI = async () => {
    try {
      if (aiSettingsData?.paused_at) {
        await api.post('/ai/resume');
        toast.success('AI auto-replies resumed.');
      } else {
        await api.post('/ai/pause', { reason: 'Paused from Unified Inbox' });
        toast.success('AI auto-replies paused.');
      }
      await queryClient.invalidateQueries({ queryKey: ['ai-settings'] });
    } catch (err) {
      toast.error((err as ApiError).message || 'Failed to update AI pause state');
    }
  };

  const handleToggleConversationAI = async (enabled: boolean) => {
    if (!selectedId) return;
    try {
      await api.post(`/conversations/${selectedId}/ai-toggle`, { ai_enabled: enabled });
      toast.success(enabled ? 'AI enabled for this thread.' : 'AI disabled for this thread.');
      await queryClient.invalidateQueries({ queryKey: ['conversation', selectedId] });
      await queryClient.invalidateQueries({ queryKey: ['conversations'] });
    } catch (err) {
      toast.error((err as ApiError).message || 'Failed to toggle AI');
    }
  };

  const handleTakeover = async () => {
    if (!selectedId) return;
    try {
      await api.post(`/conversations/${selectedId}/takeover`);
      toast.success('Conversation handed over to staff.');
      setAiSuggestion(null);
      await queryClient.invalidateQueries({ queryKey: ['conversation', selectedId] });
      await queryClient.invalidateQueries({ queryKey: ['conversations'] });
      await queryClient.invalidateQueries({ queryKey: ['messages', selectedId] });
    } catch (err) {
      toast.error((err as ApiError).message || 'Takeover failed');
    }
  };

  if (convQuery.isError) {
    return (
      <div className="p-6 max-w-4xl mx-auto">
        <ErrorState
          message={(convQuery.error as unknown as ApiError)?.message || 'Failed to load inbox.'}
          onRetry={() => convQuery.refetch()}
        />
      </div>
    );
  }

  const hasConnectedAccounts = (accountsData?.items || []).some(
    (a) => a.status !== 'disconnected'
  );

  return (
    <div className="h-[calc(100vh-4rem)] flex overflow-hidden">
      {/* Left Panel: Conversation List */}
      <div
        className={cn(
          'w-full md:w-80 lg:w-96 shrink-0 h-full',
          mobileShowThread ? 'hidden md:block' : 'block'
        )}
      >
        <ConversationList
          conversations={conversations}
          selectedId={selectedId}
          onSelect={(id) => void handleSelectConversation(id)}
          search={search}
          onSearchChange={setSearch}
          filters={filters}
          onFiltersChange={setFilters}
          isLoading={convQuery.isLoading}
          hasMore={Boolean(convQuery.hasNextPage)}
          onLoadMore={() => void convQuery.fetchNextPage()}
          hasConnectedAccounts={hasConnectedAccounts}
          onGoToAccounts={() => navigate('/social-accounts')}
        />
      </div>

      {/* Middle Panel: Message Thread */}
      <div
        className={cn(
          'flex-1 min-w-0 h-full',
          mobileShowThread ? 'block' : 'hidden md:block'
        )}
      >
        <MessageThread
          conversation={selectedConversation}
          messages={messages}
          isLoading={messagesQuery.isLoading}
          hasMore={Boolean(messagesQuery.hasNextPage)}
          onLoadOlder={() => void messagesQuery.fetchNextPage()}
          canReply={canReply}
          onSend={handleSend}
          onRetry={handleRetry}
          onBackMobile={() => setMobileShowThread(false)}
          onOpenDetailsTablet={() => setTabletDrawerOpen(true)}
          aiSuggestion={aiSuggestion}
          isSuggesting={isSuggesting}
          onSuggestAI={(regen) => void handleSuggestAI(regen)}
          onDismissSuggestion={() => setAiSuggestion(null)}
          aiPaused={Boolean(aiSettingsData?.paused_at)}
          canPauseAI={canPauseAI}
          onTogglePauseAI={() => void handleTogglePauseAI()}
          onToggleConversationAI={(en) => void handleToggleConversationAI(en)}
          onTakeover={() => void handleTakeover()}
        />
      </div>

      {/* Right Panel (Desktop >= xl) */}
      {selectedConversation && (
        <div className="hidden xl:block w-80 shrink-0 h-full">
          <ConversationSidebar
            conversation={selectedConversation}
            members={teamData?.items || []}
            systemEvents={systemEvents}
            canAssign={canAssign}
            canManageStatus={canManage}
            onAssign={handleAssign}
            onStatusChange={handleStatusChange}
            onSaveNotes={handleSaveNotes}
          />
        </div>
      )}

      {/* Tablet Details Drawer */}
      {selectedConversation && (
        <Drawer
          open={tabletDrawerOpen}
          onClose={() => setTabletDrawerOpen(false)}
          title="Customer & Conversation Details"
        >
          <ConversationSidebar
            conversation={selectedConversation}
            members={teamData?.items || []}
            systemEvents={systemEvents}
            canAssign={canAssign}
            canManageStatus={canManage}
            onAssign={handleAssign}
            onStatusChange={handleStatusChange}
            onSaveNotes={handleSaveNotes}
          />
        </Drawer>
      )}
    </div>
  );
}
