import { useEffect, useRef } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useAuth } from '@/contexts/AuthContext';
import { api } from '@/services/api';

/**
 * Subscribe to tenant-scoped SSE events using short-lived single-use tickets.
 * Reconnects with exponential backoff and keeps TanStack Query caches fresh.
 */
export function useRealtimeEvents() {
  const { isAuthenticated, activeBusiness } = useAuth();
  const queryClient = useQueryClient();
  const retryRef = useRef(0);

  useEffect(() => {
    if (!isAuthenticated || !activeBusiness) return;

    let closed = false;
    let source: EventSource | null = null;
    let timer: ReturnType<typeof setTimeout> | null = null;

    const connect = async () => {
      if (closed) return;
      try {
        const { ticket } = await api.post<{ ticket: string; expires_in: number }>('/sse/ticket');
        if (closed) return;

        source = new EventSource(`/api/v1/sse/events?ticket=${encodeURIComponent(ticket)}`);

        source.onopen = () => {
          retryRef.current = 0;
        };

        const handleEvent = (ev: MessageEvent) => {
          try {
            const payload = JSON.parse(ev.data) as {
              type?: string;
              conversation_id?: string;
            };
            queryClient.invalidateQueries({ queryKey: ['conversations'] });
            queryClient.invalidateQueries({ queryKey: ['unread-count'] });
            if (payload.conversation_id) {
              queryClient.invalidateQueries({
                queryKey: ['conversation', payload.conversation_id],
              });
              queryClient.invalidateQueries({
                queryKey: ['messages', payload.conversation_id],
              });
            }
            if (payload.type === 'account.status_changed') {
              queryClient.invalidateQueries({ queryKey: ['social-accounts'] });
            }
            if (payload.type === 'ai.approval_pending' || payload.type === 'ai.approval_resolved') {
              queryClient.invalidateQueries({ queryKey: ['ai-approvals'] });
              queryClient.invalidateQueries({ queryKey: ['ai-approvals-count'] });
              queryClient.invalidateQueries({ queryKey: ['ai-runs'] });
            }
            if (payload.type === 'ai.paused' || payload.type === 'ai.resumed') {
              queryClient.invalidateQueries({ queryKey: ['ai-settings'] });
            }
          } catch {
            // Ignore malformed keepalives
          }
        };

        source.addEventListener('message.created', handleEvent);
        source.addEventListener('message.status_updated', handleEvent);
        source.addEventListener('conversation.updated', handleEvent);
        source.addEventListener('conversation.assigned', handleEvent);
        source.addEventListener('account.status_changed', handleEvent);
        source.addEventListener('ai.approval_pending', handleEvent);
        source.addEventListener('ai.approval_resolved', handleEvent);
        source.addEventListener('ai.paused', handleEvent);
        source.addEventListener('ai.resumed', handleEvent);

        source.onerror = () => {
          source?.close();
          source = null;
          if (!closed) {
            const delay = Math.min(30000, 1000 * Math.pow(2, retryRef.current));
            retryRef.current += 1;
            timer = setTimeout(connect, delay);
          }
        };
      } catch {
        if (!closed) {
          const delay = Math.min(30000, 2000 * Math.pow(2, retryRef.current));
          retryRef.current += 1;
          timer = setTimeout(connect, delay);
        }
      }
    };

    connect();

    return () => {
      closed = true;
      if (timer) clearTimeout(timer);
      source?.close();
    };
  }, [isAuthenticated, activeBusiness, queryClient]);
}
