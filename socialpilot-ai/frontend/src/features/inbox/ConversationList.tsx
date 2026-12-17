import React from 'react';
import { Facebook, Instagram, MessageSquare, Terminal } from 'lucide-react';
import type { ConversationSummary } from '@/types';
import { cn } from '@/utils/cn';
import Avatar from '@/components/ui/Avatar';
import Badge from '@/components/ui/Badge';
import Button from '@/components/ui/Button';
import EmptyState from '@/components/ui/EmptyState';
import SearchInput from '@/components/ui/SearchInput';
import Skeleton from '@/components/ui/Skeleton';

export interface InboxFilters {
  status: string;
  platform: string;
  assigned: string;
  unreadOnly: boolean;
}

interface ConversationListProps {
  conversations: ConversationSummary[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  search: string;
  onSearchChange: (v: string) => void;
  filters: InboxFilters;
  onFiltersChange: (f: InboxFilters) => void;
  isLoading: boolean;
  hasMore: boolean;
  onLoadMore: () => void;
  hasConnectedAccounts: boolean;
  onGoToAccounts: () => void;
}

export function PlatformIcon({ platform }: { platform: string | null }) {
  if (platform === 'facebook') return <Facebook className="w-3.5 h-3.5 text-blue-600" />;
  if (platform === 'instagram') return <Instagram className="w-3.5 h-3.5 text-pink-600" />;
  if (platform === 'mock') return <Terminal className="w-3.5 h-3.5 text-amber-600" />;
  return <MessageSquare className="w-3.5 h-3.5 text-gray-500" />;
}

function formatRelativeTime(iso: string | null): string {
  if (!iso) return '';
  const diffSec = Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 1000));
  if (diffSec < 60) return 'now';
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m`;
  if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h`;
  return `${Math.floor(diffSec / 86400)}d`;
}

export default function ConversationList({
  conversations,
  selectedId,
  onSelect,
  search,
  onSearchChange,
  filters,
  onFiltersChange,
  isLoading,
  hasMore,
  onLoadMore,
  hasConnectedAccounts,
  onGoToAccounts,
}: ConversationListProps) {
  const handleKeyDown = (e: React.KeyboardEvent, idx: number) => {
    if (e.key === 'ArrowDown' && idx < conversations.length - 1) {
      e.preventDefault();
      const next = conversations[idx + 1];
      if (next) onSelect(next.id);
    } else if (e.key === 'ArrowUp' && idx > 0) {
      e.preventDefault();
      const prev = conversations[idx - 1];
      if (prev) onSelect(prev.id);
    }
  };

  return (
    <div className="flex flex-col h-full bg-white border-r border-gray-200">
      <div className="p-3 border-b border-gray-200 space-y-2.5">
        <SearchInput
          value={search}
          onValueChange={onSearchChange}
          placeholder="Search name or message (EN / नेपाली)..."
          aria-label="Search conversations"
        />

        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Conversation filters">
          {[
            { label: 'All', active: !filters.unreadOnly && !filters.assigned && !filters.status, onClick: () => onFiltersChange({ status: '', platform: '', assigned: '', unreadOnly: false }) },
            { label: 'Unread', active: filters.unreadOnly, onClick: () => onFiltersChange({ ...filters, unreadOnly: !filters.unreadOnly }) },
            { label: 'Mine', active: filters.assigned === 'me', onClick: () => onFiltersChange({ ...filters, assigned: filters.assigned === 'me' ? '' : 'me' }) },
            { label: 'Unassigned', active: filters.assigned === 'unassigned', onClick: () => onFiltersChange({ ...filters, assigned: filters.assigned === 'unassigned' ? '' : 'unassigned' }) },
          ].map((chip) => (
            <button
              key={chip.label}
              type="button"
              onClick={chip.onClick}
              className={cn(
                'px-2.5 py-1 rounded-full text-xs font-medium transition-colors',
                chip.active
                  ? 'bg-primary-900 text-white'
                  : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
              )}
            >
              {chip.label}
            </button>
          ))}

          <select
            aria-label="Filter by status"
            value={filters.status}
            onChange={(e) => onFiltersChange({ ...filters, status: e.target.value })}
            className="rounded-full bg-gray-100 px-2.5 py-1 text-xs font-medium text-gray-700 border-0"
          >
            <option value="">Any status</option>
            <option value="new">New</option>
            <option value="open">Open</option>
            <option value="waiting_for_staff">Waiting for staff</option>
            <option value="waiting_for_customer">Waiting for customer</option>
            <option value="resolved">Resolved</option>
          </select>

          <select
            aria-label="Filter by platform"
            value={filters.platform}
            onChange={(e) => onFiltersChange({ ...filters, platform: e.target.value })}
            className="rounded-full bg-gray-100 px-2.5 py-1 text-xs font-medium text-gray-700 border-0"
          >
            <option value="">All channels</option>
            <option value="facebook">Facebook</option>
            <option value="instagram">Instagram</option>
            <option value="mock">Mock</option>
          </select>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto divide-y divide-gray-100" role="listbox" aria-label="Conversations">
        {isLoading ? (
          <div className="p-4 space-y-3">
            <Skeleton className="h-16 w-full" />
            <Skeleton className="h-16 w-full" />
            <Skeleton className="h-16 w-full" />
          </div>
        ) : conversations.length === 0 ? (
          <EmptyState
            icon={<MessageSquare className="w-10 h-10" />}
            title={hasConnectedAccounts ? 'No matching conversations' : 'No social accounts connected'}
            description={
              hasConnectedAccounts
                ? 'Customer messages will appear here as soon as someone messages your page.'
                : 'Connect a Facebook Page or Instagram Professional account to receive customer messages.'
            }
            action={
              !hasConnectedAccounts ? (
                <Button size="sm" onClick={onGoToAccounts}>
                  Connect Social Account
                </Button>
              ) : undefined
            }
          />
        ) : (
          <>
            {conversations.map((conv, idx) => {
              const selected = conv.id === selectedId;
              const name = conv.customer?.display_name || 'Unknown Customer';
              return (
                <button
                  key={conv.id}
                  type="button"
                  role="option"
                  aria-selected={selected}
                  onClick={() => onSelect(conv.id)}
                  onKeyDown={(e) => handleKeyDown(e, idx)}
                  className={cn(
                    'w-full text-left p-3.5 transition-colors flex items-start gap-3 focus:outline-none focus:bg-accent-50',
                    selected ? 'bg-accent-50/70 border-l-2 border-accent-600' : 'hover:bg-gray-50'
                  )}
                >
                  <Avatar name={name} src={conv.customer?.profile_picture_url} size="md" />
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-1.5 min-w-0">
                        <PlatformIcon platform={conv.platform} />
                        <span className="text-sm font-semibold text-gray-900 truncate">{name}</span>
                        {conv.is_mock && <Badge variant="warning">Mock</Badge>}
                      </div>
                      <span className="text-[11px] text-gray-400 shrink-0">
                        {formatRelativeTime(conv.last_message_at)}
                      </span>
                    </div>

                    <p className="text-xs text-gray-600 truncate mt-1">
                      {conv.last_message_preview || 'No messages yet'}
                    </p>

                    <div className="flex items-center justify-between gap-2 mt-2">
                      <div className="flex items-center gap-1.5">
                        <Badge
                          variant={
                            conv.status === 'resolved'
                              ? 'success'
                              : conv.status === 'waiting_for_staff' || conv.status === 'new'
                                ? 'warning'
                                : 'default'
                          }
                        >
                          {conv.status.replace(/_/g, ' ')}
                        </Badge>
                        {conv.assignee_name && (
                          <span className="text-[11px] text-gray-500 truncate max-w-[90px]">
                            → {conv.assignee_name}
                          </span>
                        )}
                      </div>
                      {conv.unread_count > 0 && (
                        <span className="inline-flex items-center justify-center min-w-[20px] h-5 px-1.5 rounded-full bg-accent-600 text-white text-[11px] font-semibold">
                          {conv.unread_count}
                        </span>
                      )}
                    </div>
                  </div>
                </button>
              );
            })}
            {hasMore && (
              <div className="p-3 text-center">
                <Button variant="outline" size="sm" onClick={onLoadMore}>
                  Load more conversations
                </Button>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
