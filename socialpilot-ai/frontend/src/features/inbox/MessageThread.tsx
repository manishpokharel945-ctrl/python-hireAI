import React, { useMemo, useRef, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  Bot,
  Check,
  CheckCheck,
  Clock,
  Info,
  Paperclip,
  PauseCircle,
  PlayCircle,
  RefreshCw,
  RotateCcw,
  Send,
  Sparkles,
  UserCheck,
  X,
} from 'lucide-react';
import type { AISuggestResponse, ConversationSummary, MessageItem } from '@/types';
import { cn } from '@/utils/cn';
import Badge from '@/components/ui/Badge';
import Button from '@/components/ui/Button';
import Spinner from '@/components/ui/Spinner';

interface MessageThreadProps {
  conversation: ConversationSummary | null;
  messages: MessageItem[];
  isLoading: boolean;
  hasMore: boolean;
  onLoadOlder: () => void;
  canReply: boolean;
  onSend: (body: string) => Promise<void>;
  onRetry: (msg: MessageItem) => Promise<void>;
  onBackMobile?: () => void;
  onOpenDetailsTablet?: () => void;
  aiSuggestion?: AISuggestResponse | null;
  isSuggesting?: boolean;
  onSuggestAI?: (regenerate?: boolean) => void;
  onDismissSuggestion?: () => void;
  aiPaused?: boolean;
  canPauseAI?: boolean;
  onTogglePauseAI?: () => void;
  onToggleConversationAI?: (enabled: boolean) => void;
  onTakeover?: () => void;
}

function formatWindowRemaining(expiresAt: string | null): string {
  if (!expiresAt) return '';
  const diffMs = new Date(expiresAt).getTime() - Date.now();
  if (diffMs <= 0) return '0m';
  const totalMins = Math.floor(diffMs / 60000);
  const hours = Math.floor(totalMins / 60);
  const mins = totalMins % 60;
  return hours > 0 ? `${hours}h ${mins}m` : `${mins}m`;
}

export function DeliveryStatusIndicator({
  status,
  reason,
}: {
  status: MessageItem['delivery_status'];
  reason?: string | null;
}) {
  if (status === 'queued') {
    return (
      <span className="inline-flex items-center gap-1 text-[11px] text-gray-400" title="Queued for delivery">
        <Clock className="w-3 h-3" /> Queued
      </span>
    );
  }
  if (status === 'sent') {
    return (
      <span className="inline-flex items-center gap-1 text-[11px] text-gray-400" title="Sent">
        <Check className="w-3 h-3" /> Sent
      </span>
    );
  }
  if (status === 'delivered') {
    return (
      <span className="inline-flex items-center gap-1 text-[11px] text-gray-500" title="Delivered">
        <CheckCheck className="w-3 h-3" /> Delivered
      </span>
    );
  }
  if (status === 'read') {
    return (
      <span className="inline-flex items-center gap-1 text-[11px] text-accent-600" title="Read">
        <CheckCheck className="w-3 h-3" /> Read
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 text-[11px] text-error-600" title={reason || 'Delivery failed'}>
      <AlertCircle className="w-3 h-3" /> Failed{reason ? `: ${reason}` : ''}
    </span>
  );
}

export default function MessageThread({
  conversation,
  messages,
  isLoading,
  hasMore,
  onLoadOlder,
  canReply,
  onSend,
  onRetry,
  onBackMobile,
  onOpenDetailsTablet,
  aiSuggestion,
  isSuggesting = false,
  onSuggestAI,
  onDismissSuggestion,
  aiPaused = false,
  canPauseAI = false,
  onTogglePauseAI,
  onToggleConversationAI,
  onTakeover,
}: MessageThreadProps) {
  const [draft, setDraft] = useState('');
  const [sending, setSending] = useState(false);
  const composerRef = useRef<HTMLTextAreaElement>(null);

  // API returns newest-first; reverse for chronological display
  const ordered = useMemo(() => [...messages].reverse(), [messages]);

  if (!conversation) {
    return (
      <div className="flex-1 flex items-center justify-center bg-gray-50 p-6 text-center">
        <div>
          <p className="text-base font-medium text-gray-700">Select a conversation</p>
          <p className="text-sm text-gray-500 mt-1">
            Choose a thread from the left panel to view messages and reply.
          </p>
        </div>
      </div>
    );
  }

  const windowOpen = conversation.messaging_window.is_open;
  const composerDisabled = !canReply || !windowOpen || sending;
  const supportsAttachments = Boolean(conversation.capabilities?.supports_attachments);

  const handleSend = async () => {
    const text = draft.trim();
    if (!text || composerDisabled) return;
    setSending(true);
    try {
      await onSend(text);
      setDraft('');
      composerRef.current?.focus();
    } finally {
      setSending(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      void handleSend();
    }
  };

  let lastDate = '';

  return (
    <div className="flex flex-col h-full bg-gray-50">
      {/* Thread Header */}
      <div className="px-4 py-3 bg-white border-b border-gray-200 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2.5 min-w-0">
          {onBackMobile && (
            <button
              type="button"
              onClick={onBackMobile}
              aria-label="Back to conversations"
              className="md:hidden p-1.5 rounded-lg hover:bg-gray-100"
            >
              <ArrowLeft className="w-5 h-5" />
            </button>
          )}
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <h2 className="text-sm font-semibold text-gray-900 truncate">
                {conversation.customer?.display_name || 'Customer'}
              </h2>
              {conversation.is_mock && <Badge variant="warning">Development mock</Badge>}
              {conversation.status === 'ai_handling' && (
                <Badge variant="info">
                  <Bot className="w-3 h-3" /> AI handling
                </Badge>
              )}
              {aiPaused && <Badge variant="error">AI paused</Badge>}
            </div>
            <p className="text-xs text-gray-500 truncate">
              via {conversation.account_display_name || conversation.platform}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          {canReply && onTakeover && conversation.ai_enabled && (conversation.status === 'ai_handling' || conversation.status === 'waiting_for_staff') && (
            <Button
              variant="outline"
              size="sm"
              onClick={onTakeover}
              icon={<UserCheck className="w-3.5 h-3.5" />}
            >
              Take Over
            </Button>
          )}
          {canReply && onToggleConversationAI && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => onToggleConversationAI(!conversation.ai_enabled)}
              title={conversation.ai_enabled ? 'Disable AI for this thread' : 'Enable AI for this thread'}
            >
              {conversation.ai_enabled ? 'AI: On' : 'AI: Off'}
            </Button>
          )}
          {canPauseAI && onTogglePauseAI && (
            <Button
              variant={aiPaused ? 'primary' : 'danger'}
              size="sm"
              onClick={onTogglePauseAI}
              icon={aiPaused ? <PlayCircle className="w-3.5 h-3.5" /> : <PauseCircle className="w-3.5 h-3.5" />}
            >
              {aiPaused ? 'Resume AI' : 'Pause AI'}
            </Button>
          )}
          {onOpenDetailsTablet && (
            <Button
              variant="outline"
              size="sm"
              className="xl:hidden"
              onClick={onOpenDetailsTablet}
              icon={<Info className="w-4 h-4" />}
            >
              Details
            </Button>
          )}
        </div>
      </div>

      {/* AI Unavailable Warning Banner */}
      {conversation.ai_unavailable_flag && (
        <div
          role="alert"
          className="px-4 py-2 text-xs font-medium bg-warning-50 text-warning-800 border-b border-warning-200 flex items-center gap-2"
        >
          <AlertTriangle className="w-4 h-4 text-warning-600 shrink-0" />
          <span>{conversation.ai_status_note || 'AI unavailable, needs staff response.'}</span>
        </div>
      )}

      {/* Messaging Window Banner */}
      <div
        role="status"
        className={cn(
          'px-4 py-2 text-xs font-medium border-b flex items-center justify-between',
          windowOpen
            ? 'bg-success-50 text-success-700 border-success-500/20'
            : 'bg-warning-50 text-warning-700 border-warning-500/20'
        )}
      >
        {windowOpen ? (
          <span>
            Free-form replies allowed for {formatWindowRemaining(conversation.messaging_window.expires_at)}
          </span>
        ) : (
          <span>
            Window closed — {conversation.messaging_window.reason || "you can't reply until the customer messages again."}
          </span>
        )}
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto p-4 space-y-3">
        {hasMore && (
          <div className="text-center pb-2">
            <Button variant="outline" size="sm" onClick={onLoadOlder}>
              Load older messages
            </Button>
          </div>
        )}

        {isLoading ? (
          <div className="flex justify-center py-8">
            <Spinner />
          </div>
        ) : (
          ordered.map((msg) => {
            const day = new Date(msg.created_at).toLocaleDateString();
            const showDate = day !== lastDate;
            lastDate = day;

            if (msg.sender_type === 'system') {
              return (
                <React.Fragment key={msg.id}>
                  {showDate && (
                    <div className="text-center text-[11px] text-gray-400 my-2">{day}</div>
                  )}
                  <div className="text-center text-xs text-gray-500 py-1">{msg.body}</div>
                </React.Fragment>
              );
            }

            const isOutbound = msg.direction === 'outbound';
            return (
              <React.Fragment key={msg.id}>
                {showDate && (
                  <div className="text-center text-[11px] text-gray-400 my-2">{day}</div>
                )}
                <div className={cn('flex flex-col', isOutbound ? 'items-end' : 'items-start')}>
                  <div
                    className={cn(
                      'max-w-[80%] rounded-2xl px-4 py-2.5 text-sm shadow-sm whitespace-pre-wrap break-words',
                      isOutbound
                        ? 'bg-primary-900 text-white rounded-br-sm'
                        : 'bg-white text-gray-900 border border-gray-200 rounded-bl-sm'
                    )}
                  >
                    {msg.body}
                    {msg.attachments && Array.isArray(msg.attachments) && msg.attachments.length > 0 && (
                      <div className="mt-2 space-y-1">
                        {msg.attachments.map((att, i) => (
                          <div key={i} className="text-xs underline opacity-90">
                            [{att.type}] {att.filename || att.url}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                  <div className="flex items-center gap-2 mt-1 px-1">
                    {msg.sender_type === 'ai' && (
                      <Badge variant="info" size="sm">
                        <Bot className="w-3 h-3" /> AI
                      </Badge>
                    )}
                    <span className="text-[11px] text-gray-400">
                      {msg.sender_name || msg.sender_type} •{' '}
                      {new Date(msg.created_at).toLocaleTimeString([], {
                        hour: '2-digit',
                        minute: '2-digit',
                      })}
                    </span>
                    {isOutbound && (
                      <>
                        <DeliveryStatusIndicator
                          status={msg.delivery_status}
                          reason={msg.failure_reason}
                        />
                        {msg.delivery_status === 'failed' && (
                          <button
                            type="button"
                            onClick={() => void onRetry(msg)}
                            className="inline-flex items-center gap-1 text-[11px] font-medium text-accent-600 hover:text-accent-700"
                          >
                            <RotateCcw className="w-3 h-3" /> Retry
                          </button>
                        )}
                      </>
                    )}
                  </div>
                </div>
              </React.Fragment>
            );
          })
        )}
      </div>

      {/* AI Suggestion Card */}
      {aiSuggestion ? (
        <div className="px-4 py-3 bg-accent-50/70 border-t border-accent-200 space-y-2">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <div className="flex items-center gap-2 text-xs">
              <Sparkles className="w-4 h-4 text-accent-600 shrink-0" />
              <span className="font-semibold text-gray-900">AI Suggested Reply</span>
              <Badge variant="info">{aiSuggestion.detected_intent.replace(/_/g, ' ')}</Badge>
              <Badge variant={aiSuggestion.grounding_passed ? 'success' : 'error'}>
                {aiSuggestion.grounding_passed ? 'Grounded' : 'Check Facts'}
              </Badge>
              <span className="text-gray-500">
                {Math.round(aiSuggestion.confidence * 100)}% conf
              </span>
            </div>
            <div className="flex items-center gap-1.5">
              <Button
                size="sm"
                onClick={() => {
                  setDraft(aiSuggestion.draft_reply);
                  composerRef.current?.focus();
                  onDismissSuggestion?.();
                }}
              >
                Use Draft
              </Button>
              {onSuggestAI && (
                <Button
                  size="sm"
                  variant="outline"
                  loading={isSuggesting}
                  onClick={() => onSuggestAI(true)}
                  icon={<RefreshCw className="w-3.5 h-3.5" />}
                >
                  Regenerate
                </Button>
              )}
              {onDismissSuggestion && (
                <Button
                  size="sm"
                  variant="ghost"
                  aria-label="Dismiss AI suggestion"
                  onClick={onDismissSuggestion}
                  icon={<X className="w-3.5 h-3.5" />}
                />
              )}
            </div>
          </div>
          <p className="text-xs text-gray-800 bg-white rounded-lg border border-gray-200 p-2.5 whitespace-pre-wrap">
            {aiSuggestion.draft_reply}
          </p>
          {(aiSuggestion.grounding_errors.length > 0 || aiSuggestion.retrieved_sources.length > 0) && (
            <div className="text-[11px] text-gray-600 flex flex-wrap gap-3">
              {aiSuggestion.retrieved_sources.length > 0 && (
                <span>
                  Sources:{' '}
                  {aiSuggestion.retrieved_sources
                    .map((s) => `${s.document_title || 'KB'}${s.page ? ` p.${s.page}` : ''}`)
                    .join(', ')}
                </span>
              )}
              {aiSuggestion.grounding_errors.length > 0 && (
                <span className="text-error-600">
                  Warning: {aiSuggestion.grounding_errors.join('; ')}
                </span>
              )}
            </div>
          )}
        </div>
      ) : (
        <div className="px-4 py-2 bg-gray-100 border-t border-gray-200 flex items-center justify-between gap-2 text-xs text-gray-600">
          <div className="flex items-center gap-2">
            <Bot className="w-4 h-4 text-gray-400 shrink-0" />
            <span>
              {conversation.ai_enabled
                ? 'Need a grounded draft from your Knowledge Base?'
                : 'AI is paused for this conversation.'}
            </span>
          </div>
          {canReply && onSuggestAI && (
            <Button
              size="sm"
              variant="outline"
              loading={isSuggesting}
              onClick={() => onSuggestAI(false)}
              icon={<Sparkles className="w-3.5 h-3.5" />}
            >
              Ask AI to Draft
            </Button>
          )}
        </div>
      )}

      {/* Composer */}
      <div className="p-3 bg-white border-t border-gray-200">
        <div className="flex items-end gap-2">
          {supportsAttachments && (
            <Button
              variant="ghost"
              size="sm"
              disabled={composerDisabled}
              aria-label="Attachments supported"
              title="Attachments supported by platform"
              icon={<Paperclip className="w-4 h-4" />}
            />
          )}
          <textarea
            ref={composerRef}
            rows={2}
            value={draft}
            disabled={composerDisabled}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={
              !canReply
                ? 'You do not have reply permission'
                : !windowOpen
                  ? 'Messaging window closed — replies disabled'
                  : 'Type a reply in English or नेपाली (Enter to send, Shift+Enter for newline)...'
            }
            aria-label="Reply composer"
            className="flex-1 rounded-lg border border-gray-300 px-3 py-2 text-sm resize-none focus:outline-none focus:border-accent-500 focus:ring-2 focus:ring-accent-500/20 disabled:bg-gray-100 disabled:text-gray-500"
          />
          <Button
            onClick={() => void handleSend()}
            disabled={composerDisabled || !draft.trim()}
            loading={sending}
            icon={<Send className="w-4 h-4" />}
            aria-label="Send reply"
          >
            Send
          </Button>
        </div>
      </div>
    </div>
  );
}
