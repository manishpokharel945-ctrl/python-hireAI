import { useEffect, useState } from 'react';
import { Bot, Package, UserCheck } from 'lucide-react';
import type { BusinessMember, ConversationStatus, ConversationSummary, MessageItem } from '@/types';
import Avatar from '@/components/ui/Avatar';
import Badge from '@/components/ui/Badge';
import Select from '@/components/ui/Select';
import Textarea from '@/components/ui/Textarea';
import Button from '@/components/ui/Button';
import { api } from '@/services/api';

interface ConversationSidebarProps {
  conversation: ConversationSummary;
  members: BusinessMember[];
  systemEvents: MessageItem[];
  canAssign: boolean;
  canManageStatus: boolean;
  onAssign: (assigneeId: string | null) => Promise<void>;
  onStatusChange: (status: ConversationStatus) => Promise<void>;
  onSaveNotes: (notes: string) => Promise<void>;
}

const VALID_NEXT_STATUSES: Record<ConversationStatus, ConversationStatus[]> = {
  new: ['new', 'open', 'waiting_for_staff', 'waiting_for_customer', 'resolved', 'ai_handling'],
  open: ['open', 'waiting_for_staff', 'waiting_for_customer', 'resolved', 'ai_handling'],
  waiting_for_staff: ['waiting_for_staff', 'open', 'waiting_for_customer', 'resolved', 'ai_handling'],
  waiting_for_customer: ['waiting_for_customer', 'open', 'waiting_for_staff', 'resolved', 'ai_handling'],
  ai_handling: ['ai_handling', 'open', 'waiting_for_staff', 'waiting_for_customer', 'resolved'],
  resolved: ['resolved', 'open'],
};

export default function ConversationSidebar({
  conversation,
  members,
  systemEvents,
  canAssign,
  canManageStatus,
  onAssign,
  onStatusChange,
  onSaveNotes,
}: ConversationSidebarProps) {
  const [notes, setNotes] = useState(conversation.customer?.notes || '');
  const [saveState, setSaveState] = useState<'idle' | 'saving' | 'saved'>('idle');
  const [summary, setSummary] = useState(conversation.summary || '');
  const [summaryLoading, setSummaryLoading] = useState(false);

  useEffect(() => {
    setNotes(conversation.customer?.notes || '');
    setSummary(conversation.summary || '');
    setSaveState('idle');
  }, [conversation.id, conversation.customer?.notes, conversation.summary]);

  const handleNotesBlur = async () => {
    if (notes === (conversation.customer?.notes || '')) return;
    setSaveState('saving');
    await onSaveNotes(notes);
    setSaveState('saved');
    setTimeout(() => setSaveState('idle'), 2000);
  };

  const allowedStatuses = VALID_NEXT_STATUSES[conversation.status] || ['open', 'resolved'];

  return (
    <div className="h-full overflow-y-auto bg-white border-l border-gray-200 p-4 space-y-6">
      {/* Customer Profile */}
      <div>
        <h3 className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-3">
          Customer Profile
        </h3>
        <div className="flex items-center gap-3 mb-3">
          <Avatar
            name={conversation.customer?.display_name || 'Customer'}
            src={conversation.customer?.profile_picture_url}
            size="md"
          />
          <div className="min-w-0">
            <p className="text-sm font-semibold text-gray-900 truncate">
              {conversation.customer?.display_name || 'Unknown Customer'}
            </p>
            <p className="text-xs text-gray-500 capitalize">{conversation.platform}</p>
          </div>
        </div>
        <dl className="text-xs space-y-1.5 text-gray-600">
          <div className="flex justify-between">
            <dt className="text-gray-400">First seen</dt>
            <dd>
              {conversation.customer?.first_seen_at
                ? new Date(conversation.customer.first_seen_at).toLocaleDateString()
                : '—'}
            </dd>
          </div>
          <div className="flex justify-between">
            <dt className="text-gray-400">Last interaction</dt>
            <dd>
              {conversation.customer?.last_interaction_at
                ? new Date(conversation.customer.last_interaction_at).toLocaleString()
                : '—'}
            </dd>
          </div>
        </dl>
      </div>

      {/* Conversation Details */}
      <div className="space-y-3 pt-4 border-t border-gray-100">
        <h3 className="text-xs font-semibold text-gray-400 uppercase tracking-wider">
          Conversation Details
        </h3>
        <Select
          label="Status"
          value={conversation.status}
          disabled={!canManageStatus}
          onChange={(e) => void onStatusChange(e.target.value as ConversationStatus)}
          options={allowedStatuses.map((s) => ({
            value: s,
            label: s.replace(/_/g, ' '),
          }))}
        />
        <Select
          label="Assigned To"
          value={conversation.assigned_to || ''}
          disabled={!canAssign}
          onChange={(e) => void onAssign(e.target.value || null)}
          options={[
            { value: '', label: 'Unassigned' },
            ...members
              .filter((m) => m.status === 'active' && m.user_id)
              .map((m) => ({
                value: m.user_id as string,
                label: m.user_full_name || m.user_email || 'Staff',
              })),
          ]}
        />
      </div>

      {/* Customer Notes (autosave on blur) */}
      <div className="pt-4 border-t border-gray-100">
        <div className="flex items-center justify-between mb-1.5">
          <h3 className="text-xs font-semibold text-gray-400 uppercase tracking-wider">
            Customer Notes
          </h3>
          {saveState === 'saving' && <span className="text-[11px] text-gray-400">Saving...</span>}
          {saveState === 'saved' && <span className="text-[11px] text-success-600">Saved</span>}
        </div>
        <Textarea
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          onBlur={() => void handleNotesBlur()}
          placeholder="Add notes about this customer..."
          aria-label="Customer notes"
        />
      </div>

      {/* Reserved Future Sections (Part 3 / Part 4 honest empty states) */}
      <div className="space-y-2.5 pt-4 border-t border-gray-100">
        <h3 className="text-xs font-semibold text-gray-400 uppercase tracking-wider">
          Intelligence & CRM
        </h3>
        <div className="rounded-lg border border-dashed border-gray-200 p-3 text-xs text-gray-500 space-y-2">
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="font-medium text-gray-700">AI conversation summary</span>
              <Badge size="sm" variant="default">AI generated</Badge>
            </div>
            {summary ? (
              <p className="whitespace-pre-wrap text-gray-600">{summary}</p>
            ) : (
              <p>No summary generated yet.</p>
            )}
            <Button
              size="sm"
              variant="outline"
              loading={summaryLoading}
              onClick={async () => {
                setSummaryLoading(true);
                try {
                  const result = await api.post<{ summary: string }>(`/ai/conversations/${conversation.id}/summary`);
                  setSummary(result.summary);
                } finally {
                  setSummaryLoading(false);
                }
              }}
            >
              Generate summary
            </Button>
          </div>
          <div className="flex items-center gap-2">
            <UserCheck className="w-4 h-4 text-gray-400" />
            <span>Lead status & score: available in Part 4</span>
          </div>
          <div className="flex items-center gap-2">
            <Bot className="w-4 h-4 text-accent-600" />
            <span>
              AI status: <strong>{conversation.ai_enabled ? 'Enabled' : 'Paused for thread'}</strong>
              {conversation.ai_status_note ? ` (${conversation.ai_status_note})` : ''}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <Package className="w-4 h-4 text-gray-400" />
            <span>
              Auto-replies sent in streak: {conversation.consecutive_ai_replies ?? 0}
            </span>
          </div>
        </div>
      </div>

      {/* System Timeline */}
      <div className="pt-4 border-t border-gray-100">
        <h3 className="text-xs font-semibold text-gray-400 uppercase tracking-wider mb-2">
          Activity Timeline
        </h3>
        {systemEvents.length === 0 ? (
          <p className="text-xs text-gray-400">No activity events recorded yet.</p>
        ) : (
          <ul className="space-y-2">
            {systemEvents.map((ev) => (
              <li key={ev.id} className="text-xs text-gray-600 flex items-start gap-2">
                <Badge size="sm" variant="default">
                  Event
                </Badge>
                <div>
                  <p>{ev.body}</p>
                  <p className="text-[11px] text-gray-400">
                    {new Date(ev.created_at).toLocaleString()}
                  </p>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
