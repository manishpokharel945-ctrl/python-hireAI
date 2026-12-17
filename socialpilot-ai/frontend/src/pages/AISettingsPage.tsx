import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  Bot,
  Check,
  CheckCheck,
  FlaskConical,
  PauseCircle,
  PlayCircle,
  Plus,
  Settings2,
  ShieldAlert,
  Sliders,
  Trash2,
  X,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { useAuth } from '@/contexts/AuthContext';
import { usePermission } from '@/hooks/usePermission';
import { api } from '@/services/api';
import type {
  AIRunItem,
  AISettingItem,
  AITestPlaygroundResponse,
  ApiError,
  AutomationRuleItem,
  PendingApprovalItem,
} from '@/types';
import Badge from '@/components/ui/Badge';
import Button from '@/components/ui/Button';
import Card from '@/components/ui/Card';
import EmptyState from '@/components/ui/EmptyState';
import Input from '@/components/ui/Input';
import Modal from '@/components/ui/Modal';
import PageHeader from '@/components/ui/PageHeader';
import Select from '@/components/ui/Select';
import Spinner from '@/components/ui/Spinner';
import Tabs from '@/components/ui/Tabs';
import Textarea from '@/components/ui/Textarea';

const INTENT_OPTIONS = [
  'greeting',
  'product_inquiry',
  'price_inquiry',
  'availability_inquiry',
  'delivery_inquiry',
  'business_hours',
  'location',
  'payment',
  'order_intent',
  'order_status',
  'discount_request',
  'complaint',
  'refund_request',
  'legal',
  'human_request',
  'personal_data_request',
];

export default function AISettingsPage() {
  const { activeBusiness } = useAuth();
  const queryClient = useQueryClient();
  const canConfigure = usePermission('ai.configure');
  const canPause = usePermission('ai.pause');
  const canManageRules = usePermission('ai.manage_rules');
  const canApprove = usePermission('inbox.reply');

  const [tab, setTab] = useState('approvals');
  const [selectedApprovals, setSelectedApprovals] = useState<Record<string, boolean>>({});
  const [editingRunId, setEditingRunId] = useState<string | null>(null);
  const [editedText, setEditedText] = useState('');
  const [confirmAutoOpen, setConfirmAutoOpen] = useState(false);

  // Settings form state
  const [form, setForm] = useState({
    automation_mode: 'assisted' as AISettingItem['automation_mode'],
    auto_reply_enabled: false,
    brand_voice: 'Warm, polite, concise, honest',
    language_mode: 'match_customer',
    confidence_threshold: 0.75,
    max_consecutive_auto_replies: 3,
    max_auto_messages_per_conversation: 5,
    business_hours_only: true,
    out_of_hours_template: '',
    handoff_message_template: '',
    permitted_intents: ['greeting', 'price_inquiry', 'delivery_inquiry', 'business_hours', 'location'],
    restricted_intents: ['refund_request', 'complaint', 'legal', 'personal_data_request', 'discount_request'],
    escalation_keywords: 'lawyer, refund, scam, complaint',
    custom_instructions: '',
  });

  // Rule modal
  const [ruleModalOpen, setRuleModalOpen] = useState(false);
  const [ruleForm, setRuleForm] = useState({
    name: '',
    intent: '',
    action: 'escalate' as AutomationRuleItem['action'],
    keywords: '',
    priority: 100,
  });

  // Playground
  const [playMessage, setPlayMessage] = useState('');
  const [playResult, setPlayResult] = useState<AITestPlaygroundResponse | null>(null);

  // Queries
  const settingsQuery = useQuery({
    queryKey: ['ai-settings', activeBusiness?.id],
    queryFn: () => api.get<AISettingItem>('/ai/settings'),
    enabled: !!activeBusiness,
  });

  useEffect(() => {
    const s = settingsQuery.data;
    if (!s) return;
    setForm({
      automation_mode: s.automation_mode,
      auto_reply_enabled: s.auto_reply_enabled,
      brand_voice: s.brand_voice || '',
      language_mode: s.language_preferences?.reply_mode || 'match_customer',
      confidence_threshold: s.confidence_threshold,
      max_consecutive_auto_replies: s.max_consecutive_auto_replies,
      max_auto_messages_per_conversation: s.max_auto_messages_per_conversation,
      business_hours_only: s.business_hours_only,
      out_of_hours_template: s.out_of_hours_template || '',
      handoff_message_template: s.handoff_message_template || '',
      permitted_intents: s.permitted_intents || [],
      restricted_intents: s.restricted_intents || [],
      escalation_keywords: (s.escalation_rules?.keywords || []).join(', '),
      custom_instructions: s.custom_instructions || '',
    });
  }, [settingsQuery.data]);

  const approvalsQuery = useQuery({
    queryKey: ['ai-approvals', activeBusiness?.id],
    queryFn: () => api.get<PendingApprovalItem[]>('/ai/approvals'),
    enabled: !!activeBusiness,
  });

  const rulesQuery = useQuery({
    queryKey: ['ai-rules', activeBusiness?.id],
    queryFn: () => api.get<AutomationRuleItem[]>('/ai/rules'),
    enabled: !!activeBusiness,
  });

  const runsQuery = useQuery({
    queryKey: ['ai-runs', activeBusiness?.id],
    queryFn: () => api.get<AIRunItem[]>('/ai/runs'),
    enabled: !!activeBusiness && tab === 'runs',
  });

  // Mutations
  const saveSettingsMutation = useMutation({
    mutationFn: (confirmAutomatic: boolean) =>
      api.put<AISettingItem>('/ai/settings', {
        automation_mode: form.automation_mode,
        auto_reply_enabled: form.auto_reply_enabled,
        confirm_automatic: confirmAutomatic,
        brand_voice: form.brand_voice,
        language_preferences: { reply_mode: form.language_mode },
        confidence_threshold: form.confidence_threshold,
        max_consecutive_auto_replies: form.max_consecutive_auto_replies,
        max_auto_messages_per_conversation: form.max_auto_messages_per_conversation,
        business_hours_only: form.business_hours_only,
        out_of_hours_template: form.out_of_hours_template || null,
        handoff_message_template: form.handoff_message_template || null,
        permitted_intents: form.permitted_intents,
        restricted_intents: form.restricted_intents,
        escalation_rules: {
          keywords: form.escalation_keywords
            .split(',')
            .map((k) => k.trim())
            .filter(Boolean),
        },
        custom_instructions: form.custom_instructions || null,
      }),
    onSuccess: () => {
      toast.success('AI settings saved.');
      setConfirmAutoOpen(false);
      void queryClient.invalidateQueries({ queryKey: ['ai-settings'] });
    },
    onError: (err: ApiError) => toast.error(err.message || 'Could not update AI settings'),
  });

  const pauseMutation = useMutation({
    mutationFn: () => api.post<AISettingItem>('/ai/pause', { reason: 'Emergency pause from AI Console' }),
    onSuccess: () => {
      toast.success('AI auto-replies paused immediately.');
      void queryClient.invalidateQueries({ queryKey: ['ai-settings'] });
    },
    onError: (err: ApiError) => toast.error(err.message || 'Could not pause AI'),
  });

  const resumeMutation = useMutation({
    mutationFn: () => api.post<AISettingItem>('/ai/resume'),
    onSuccess: () => {
      toast.success('AI replies resumed.');
      void queryClient.invalidateQueries({ queryKey: ['ai-settings'] });
    },
    onError: (err: ApiError) => toast.error(err.message || 'Could not resume AI'),
  });

  const approveMutation = useMutation({
    mutationFn: ({ id, edited_reply }: { id: string; edited_reply?: string }) =>
      api.post(`/ai/approvals/${id}/approve`, edited_reply ? { edited_reply } : undefined),
    onSuccess: () => {
      toast.success('Draft approved and queued for sending.');
      setEditingRunId(null);
      void queryClient.invalidateQueries({ queryKey: ['ai-approvals'] });
      void queryClient.invalidateQueries({ queryKey: ['ai-approvals-count'] });
    },
    onError: (err: ApiError) => toast.error(err.message || 'Approval failed'),
  });

  const rejectMutation = useMutation({
    mutationFn: (id: string) => api.post(`/ai/approvals/${id}/reject`, { reason: 'Rejected by staff' }),
    onSuccess: () => {
      toast.success('Draft rejected; conversation marked for staff follow-up.');
      void queryClient.invalidateQueries({ queryKey: ['ai-approvals'] });
      void queryClient.invalidateQueries({ queryKey: ['ai-approvals-count'] });
    },
    onError: (err: ApiError) => toast.error(err.message || 'Reject failed'),
  });

  const bulkApproveMutation = useMutation({
    mutationFn: (ai_run_ids: string[]) => api.post('/ai/approvals/bulk-approve', { ai_run_ids }),
    onSuccess: () => {
      toast.success('Selected drafts approved and queued.');
      setSelectedApprovals({});
      void queryClient.invalidateQueries({ queryKey: ['ai-approvals'] });
      void queryClient.invalidateQueries({ queryKey: ['ai-approvals-count'] });
    },
    onError: (err: ApiError) => toast.error(err.message || 'Bulk approve failed'),
  });

  const createRuleMutation = useMutation({
    mutationFn: () =>
      api.post<AutomationRuleItem>('/ai/rules', {
        name: ruleForm.name.trim(),
        intent: ruleForm.intent || null,
        action: ruleForm.action,
        conditions: {
          keywords: ruleForm.keywords
            .split(',')
            .map((k) => k.trim())
            .filter(Boolean),
        },
        priority: ruleForm.priority,
      }),
    onSuccess: () => {
      toast.success('Automation rule added.');
      setRuleModalOpen(false);
      setRuleForm({ name: '', intent: '', action: 'escalate', keywords: '', priority: 100 });
      void queryClient.invalidateQueries({ queryKey: ['ai-rules'] });
    },
    onError: (err: ApiError) => toast.error(err.message || 'Could not create rule'),
  });

  const deleteRuleMutation = useMutation({
    mutationFn: (id: string) => api.delete(`/ai/rules/${id}`),
    onSuccess: () => {
      toast.success('Rule deleted.');
      void queryClient.invalidateQueries({ queryKey: ['ai-rules'] });
    },
  });

  const playgroundMutation = useMutation({
    mutationFn: () => api.post<AITestPlaygroundResponse>('/ai/test-playground', { message: playMessage }),
    onSuccess: (res) => setPlayResult(res),
    onError: (err: ApiError) => toast.error(err.message || 'Playground run failed'),
  });

  const handleSaveSettingsClick = () => {
    const transitioningToAuto =
      (form.automation_mode === 'automatic' && settingsQuery.data?.automation_mode !== 'automatic') ||
      (form.auto_reply_enabled && !settingsQuery.data?.auto_reply_enabled);
    if (transitioningToAuto) {
      setConfirmAutoOpen(true);
    } else {
      saveSettingsMutation.mutate(false);
    }
  };

  const togglePermitted = (intent: string) => {
    setForm((prev) => ({
      ...prev,
      permitted_intents: prev.permitted_intents.includes(intent)
        ? prev.permitted_intents.filter((i) => i !== intent)
        : [...prev.permitted_intents, intent],
    }));
  };

  const isPaused = Boolean(settingsQuery.data?.paused_at);
  const usage = settingsQuery.data?.ai_usage;
  const approvals = approvalsQuery.data || [];
  const selectedIds = Object.entries(selectedApprovals)
    .filter(([, v]) => v)
    .map(([k]) => k);

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <PageHeader
        title="AI Assistant & Guardrails"
        description="Configure response automation, safety thresholds, approval queue, and test replies safely."
        actions={
          canPause ? (
            isPaused ? (
              <Button
                variant="primary"
                size="sm"
                onClick={() => resumeMutation.mutate()}
                loading={resumeMutation.isPending}
                icon={<PlayCircle className="w-4 h-4" />}
              >
                Resume AI
              </Button>
            ) : (
              <Button
                variant="danger"
                size="sm"
                onClick={() => pauseMutation.mutate()}
                loading={pauseMutation.isPending}
                icon={<PauseCircle className="w-4 h-4" />}
              >
                Pause AI Auto-Replies
              </Button>
            )
          ) : undefined
        }
      />

      {/* Global Pause / Quota Banner */}
      {isPaused && (
        <div
          role="alert"
          className="rounded-xl border border-error-500/30 bg-error-50 px-4 py-3 flex items-center justify-between gap-3"
        >
          <div className="flex items-center gap-2.5 text-sm text-error-800">
            <ShieldAlert className="w-5 h-5 shrink-0" />
            <span>
              <strong>Emergency Pause Active:</strong> Automatic AI replies are halted. Queued unapproved AI sends are cancelled.
            </span>
          </div>
          {canPause && (
            <Button size="sm" variant="outline" onClick={() => resumeMutation.mutate()}>
              Resume
            </Button>
          )}
        </div>
      )}

      {usage && (
        <Card>
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <p className="text-xs font-medium text-gray-500 uppercase">Monthly AI Reply Allowance</p>
              <p className="text-lg font-semibold text-gray-900 mt-0.5">
                {usage.used} / {usage.limit} replies used
              </p>
            </div>
            <div className="w-full sm:w-64 h-2.5 bg-gray-100 rounded-full overflow-hidden">
              <div
                className="h-full bg-accent-600 rounded-full transition-all"
                style={{ width: `${Math.min(100, usage.limit ? (usage.used / usage.limit) * 100 : 0)}%` }}
              />
            </div>
          </div>
        </Card>
      )}

      <Tabs
        activeTab={tab}
        onChange={setTab}
        tabs={[
          { id: 'approvals', label: `Approval Queue (${approvals.length})`, icon: <CheckCheck className="w-4 h-4" /> },
          { id: 'config', label: 'AI Configuration', icon: <Settings2 className="w-4 h-4" /> },
          { id: 'rules', label: 'Automation Rules', icon: <Sliders className="w-4 h-4" /> },
          { id: 'runs', label: 'Test Playground & Logs', icon: <FlaskConical className="w-4 h-4" /> },
        ]}
      />

      {/* APPROVAL QUEUE TAB */}
      {tab === 'approvals' && (
        <div className="space-y-4">
          {selectedIds.length > 0 && canApprove && (
            <div className="flex items-center justify-between bg-accent-50 border border-accent-200 rounded-lg px-4 py-2">
              <span className="text-sm font-medium text-accent-900">
                {selectedIds.length} draft(s) selected
              </span>
              <Button
                size="sm"
                loading={bulkApproveMutation.isPending}
                onClick={() => bulkApproveMutation.mutate(selectedIds)}
              >
                Bulk Approve & Send
              </Button>
            </div>
          )}

          {approvalsQuery.isLoading ? (
            <div className="flex justify-center py-10">
              <Spinner />
            </div>
          ) : approvals.length === 0 ? (
            <EmptyState
              icon={<Bot className="w-10 h-10" />}
              title="No drafts awaiting approval"
              description="In Assisted mode or when safety rules flag a reply, drafts appear here for human sign-off."
            />
          ) : (
            <div className="space-y-3">
              {approvals.map((item) => (
                <Card key={item.ai_run_id}>
                  <div className="space-y-3">
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-center gap-2.5">
                        <input
                          type="checkbox"
                          checked={Boolean(selectedApprovals[item.ai_run_id])}
                          onChange={(e) =>
                            setSelectedApprovals({
                              ...selectedApprovals,
                              [item.ai_run_id]: e.target.checked,
                            })
                          }
                          aria-label={`Select draft for ${item.customer_name || 'customer'}`}
                        />
                        <div>
                          <div className="flex items-center gap-2 flex-wrap">
                            <span className="font-semibold text-sm text-gray-900">
                              {item.customer_name || 'Customer'}
                            </span>
                            {item.platform && <Badge>{item.platform}</Badge>}
                            {item.detected_intent && <Badge variant="info">{item.detected_intent}</Badge>}
                            <Badge variant={item.grounding_passed ? 'success' : 'error'}>
                              {item.grounding_passed ? 'Grounded' : 'Grounding Warning'}
                            </Badge>
                            {item.confidence !== null && (
                              <span className="text-xs text-gray-500">
                                Confidence: {Math.round(item.confidence * 100)}%
                              </span>
                            )}
                          </div>
                          {item.customer_message && (
                            <p className="text-xs text-gray-600 mt-1">
                              Customer asked: &ldquo;{item.customer_message}&rdquo;
                            </p>
                          )}
                        </div>
                      </div>
                    </div>

                    {editingRunId === item.ai_run_id ? (
                      <Textarea
                        value={editedText}
                        onChange={(e) => setEditedText(e.target.value)}
                        rows={3}
                      />
                    ) : (
                      <div className="rounded-lg bg-gray-50 border border-gray-200 p-3 text-sm text-gray-900 whitespace-pre-wrap">
                        {item.draft_reply}
                      </div>
                    )}

                    {item.grounding_errors.length > 0 && (
                      <p className="text-xs text-error-600">
                        Warnings: {item.grounding_errors.join('; ')}
                      </p>
                    )}

                    <div className="flex items-center justify-between flex-wrap gap-2 text-xs text-gray-500">
                      <span>
                        Reasons: {item.policy_reasons.join(', ') || 'Assisted mode'}
                        {item.retrieved_sources.length > 0 &&
                          ` • Sources: ${item.retrieved_sources.map((s) => s.document_title).join(', ')}`}
                      </span>
                      {canApprove && (
                        <div className="flex items-center gap-2">
                          {editingRunId === item.ai_run_id ? (
                            <>
                              <Button
                                size="sm"
                                variant="outline"
                                onClick={() => setEditingRunId(null)}
                              >
                                Cancel
                              </Button>
                              <Button
                                size="sm"
                                onClick={() =>
                                  approveMutation.mutate({
                                    id: item.ai_run_id,
                                    edited_reply: editedText,
                                  })
                                }
                              >
                                Save & Send
                              </Button>
                            </>
                          ) : (
                            <>
                              <Button
                                size="sm"
                                variant="outline"
                                onClick={() => {
                                  setEditingRunId(item.ai_run_id);
                                  setEditedText(item.draft_reply || '');
                                }}
                              >
                                Edit
                              </Button>
                              <Button
                                size="sm"
                                variant="ghost"
                                onClick={() => rejectMutation.mutate(item.ai_run_id)}
                                icon={<X className="w-4 h-4 text-error-600" />}
                              >
                                Reject
                              </Button>
                              <Button
                                size="sm"
                                onClick={() => approveMutation.mutate({ id: item.ai_run_id })}
                                icon={<Check className="w-4 h-4" />}
                              >
                                Approve & Send
                              </Button>
                            </>
                          )}
                        </div>
                      )}
                    </div>
                  </div>
                </Card>
              ))}
            </div>
          )}
        </div>
      )}

      {/* CONFIGURATION TAB */}
      {tab === 'config' && (
        <Card>
          <div className="space-y-5 max-w-3xl">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <Select
                label="Automation Mode"
                value={form.automation_mode}
                disabled={!canConfigure}
                onChange={(e) =>
                  setForm({
                    ...form,
                    automation_mode: e.target.value as AISettingItem['automation_mode'],
                  })
                }
                options={[
                  { value: 'manual', label: 'Manual (AI suggests on click only)' },
                  { value: 'assisted', label: 'Assisted (AI drafts to Approval Queue)' },
                  { value: 'automatic', label: 'Automatic (Safe bounded auto-replies)' },
                ]}
              />
              <Select
                label="Reply Language Policy"
                value={form.language_mode}
                disabled={!canConfigure}
                onChange={(e) => setForm({ ...form, language_mode: e.target.value })}
                options={[
                  { value: 'match_customer', label: 'Match customer (English / नेपाली / Romanized)' },
                  { value: 'en', label: 'Prefer English' },
                  { value: 'ne', label: 'Prefer Nepali (Devanagari)' },
                ]}
              />
            </div>

            <div className="flex flex-wrap gap-6">
              <label className="flex items-center gap-2 text-sm text-gray-800">
                <input
                  type="checkbox"
                  checked={form.auto_reply_enabled}
                  disabled={!canConfigure}
                  onChange={(e) => setForm({ ...form, auto_reply_enabled: e.target.checked })}
                />
                Enable Auto-Reply Dispatch (when in Automatic mode)
              </label>
              <label className="flex items-center gap-2 text-sm text-gray-800">
                <input
                  type="checkbox"
                  checked={form.business_hours_only}
                  disabled={!canConfigure}
                  onChange={(e) => setForm({ ...form, business_hours_only: e.target.checked })}
                />
                Acknowledge Out-of-Hours Context
              </label>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Confidence Threshold ({Math.round(form.confidence_threshold * 100)}%)
                </label>
                <input
                  type="range"
                  min={0.3}
                  max={0.98}
                  step={0.05}
                  disabled={!canConfigure}
                  value={form.confidence_threshold}
                  onChange={(e) =>
                    setForm({ ...form, confidence_threshold: Number(e.target.value) })
                  }
                  className="w-full"
                />
              </div>
              <Input
                label="Max Consecutive Auto Replies"
                type="number"
                min={1}
                max={10}
                disabled={!canConfigure}
                value={form.max_consecutive_auto_replies}
                onChange={(e) =>
                  setForm({ ...form, max_consecutive_auto_replies: Number(e.target.value) })
                }
              />
              <Input
                label="Max Auto Replies / Conversation"
                type="number"
                min={1}
                max={25}
                disabled={!canConfigure}
                value={form.max_auto_messages_per_conversation}
                onChange={(e) =>
                  setForm({ ...form, max_auto_messages_per_conversation: Number(e.target.value) })
                }
              />
            </div>

            <div>
              <p className="text-sm font-medium text-gray-700 mb-2">
                Permitted Intents for Automatic Mode
              </p>
              <div className="flex flex-wrap gap-2">
                {INTENT_OPTIONS.map((intent) => {
                  const active = form.permitted_intents.includes(intent);
                  return (
                    <button
                      key={intent}
                      type="button"
                      disabled={!canConfigure}
                      onClick={() => togglePermitted(intent)}
                      className={`px-2.5 py-1 rounded-full text-xs font-medium border ${
                        active
                          ? 'bg-primary-900 text-white border-primary-900'
                          : 'bg-white text-gray-600 border-gray-300'
                      }`}
                    >
                      {intent.replace(/_/g, ' ')}
                    </button>
                  );
                })}
              </div>
            </div>

            <Input
              label="Brand Voice"
              disabled={!canConfigure}
              value={form.brand_voice}
              onChange={(e) => setForm({ ...form, brand_voice: e.target.value })}
            />
            <Input
              label="Escalation Trigger Keywords (comma-separated)"
              disabled={!canConfigure}
              value={form.escalation_keywords}
              onChange={(e) => setForm({ ...form, escalation_keywords: e.target.value })}
            />
            <Textarea
              label="Out-of-Hours Note Template"
              rows={2}
              disabled={!canConfigure}
              value={form.out_of_hours_template}
              onChange={(e) => setForm({ ...form, out_of_hours_template: e.target.value })}
            />
            <Textarea
              label="Handoff Message Template"
              rows={2}
              disabled={!canConfigure}
              value={form.handoff_message_template}
              onChange={(e) => setForm({ ...form, handoff_message_template: e.target.value })}
            />
            <Textarea
              label={`Bounded Custom Instructions (${form.custom_instructions.length}/1000)`}
              rows={3}
              maxLength={1000}
              disabled={!canConfigure}
              value={form.custom_instructions}
              onChange={(e) => setForm({ ...form, custom_instructions: e.target.value })}
            />

            {canConfigure && (
              <Button
                onClick={handleSaveSettingsClick}
                loading={saveSettingsMutation.isPending}
              >
                Save AI Configuration
              </Button>
            )}
          </div>
        </Card>
      )}

      {/* AUTOMATION RULES TAB */}
      {tab === 'rules' && (
        <div className="space-y-4">
          {canManageRules && (
            <div className="flex justify-end">
              <Button size="sm" onClick={() => setRuleModalOpen(true)} icon={<Plus className="w-4 h-4" />}>
                Add Rule
              </Button>
            </div>
          )}

          {(rulesQuery.data || []).length === 0 ? (
            <EmptyState
              icon={<Sliders className="w-10 h-10" />}
              title="No custom automation rules"
              description="Create deterministic keyword or intent rules (e.g., always escalate wholesale inquiries)."
            />
          ) : (
            <div className="space-y-2.5">
              {(rulesQuery.data || []).map((rule) => (
                <Card key={rule.id}>
                  <div className="flex items-center justify-between gap-3">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-sm text-gray-900">{rule.name}</span>
                        <Badge variant="info">{rule.action.replace(/_/g, ' ')}</Badge>
                        {rule.intent && <Badge>{rule.intent}</Badge>}
                      </div>
                      <p className="text-xs text-gray-500 mt-1">
                        Priority: {rule.priority} • Keywords:{' '}
                        {((rule.conditions?.keywords as string[]) || []).join(', ') || 'any'}
                      </p>
                    </div>
                    {canManageRules && (
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => deleteRuleMutation.mutate(rule.id)}
                        icon={<Trash2 className="w-4 h-4 text-error-600" />}
                      />
                    )}
                  </div>
                </Card>
              ))}
            </div>
          )}
        </div>
      )}

      {/* TEST PLAYGROUND & AUDIT LOG TAB */}
      {tab === 'runs' && (
        <div className="space-y-6">
          <Card>
            <h3 className="text-sm font-semibold text-gray-900 mb-2">
              Test AI Playground (Dry Run — Does Not Send to Customers)
            </h3>
            <div className="flex gap-2">
              <div className="flex-1">
                <Input
                  value={playMessage}
                  onChange={(e) => setPlayMessage(e.target.value)}
                  placeholder="Try a customer message in English, नेपाली, or romanized Nepali..."
                />
              </div>
              <Button
                onClick={() => playgroundMutation.mutate()}
                disabled={!playMessage.trim()}
                loading={playgroundMutation.isPending}
              >
                Run Test
              </Button>
            </div>

            {playResult && (
              <div className="mt-4 rounded-xl border border-gray-200 bg-gray-50 p-4 space-y-2.5">
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <Badge variant="info">Intent: {playResult.detected_intent}</Badge>
                  <Badge>Lang: {playResult.detected_language}</Badge>
                  <Badge variant={playResult.grounding_passed ? 'success' : 'error'}>
                    {playResult.grounding_passed ? 'Grounded' : 'Ungrounded'}
                  </Badge>
                  {playResult.prompt_injection_detected && (
                    <Badge variant="error">Prompt Injection Blocked</Badge>
                  )}
                  <Badge variant="warning">
                    Decision: {String(playResult.policy_decision.action)}
                  </Badge>
                  <span className="text-gray-500">
                    Conf: {Math.round(playResult.confidence * 100)}% • {playResult.latency_ms}ms • Estimated cost: $
                    {playResult.cost_estimate.toFixed(6)}
                  </span>
                </div>
                <p className="text-sm text-gray-900 bg-white rounded-lg p-3 border border-gray-200 whitespace-pre-wrap">
                  {playResult.draft_reply}
                </p>
                <p className="text-xs text-gray-500">
                  Policy Reasons: {(playResult.policy_decision.reasons || []).join(', ')}
                </p>
              </div>
            )}
          </Card>

          <Card>
            <h3 className="text-sm font-semibold text-gray-900 mb-3">Recent AI Runs Audit Log</h3>
            {runsQuery.isLoading ? (
              <div className="flex justify-center py-6">
                <Spinner />
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-xs text-left">
                  <thead className="text-gray-500 uppercase border-b border-gray-200">
                    <tr>
                      <th className="py-2 pr-3">Time</th>
                      <th className="py-2 pr-3">Intent / Lang</th>
                      <th className="py-2 pr-3">Decision</th>
                      <th className="py-2 pr-3">Grounding</th>
                      <th className="py-2 pr-3">Latency</th>
                      <th className="py-2">Est. Cost</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100">
                    {(runsQuery.data || []).map((r) => (
                      <tr key={r.id}>
                        <td className="py-2 pr-3 text-gray-600">
                          {new Date(r.created_at).toLocaleString()}
                        </td>
                        <td className="py-2 pr-3 font-medium">
                          {r.detected_intent || '—'} ({r.detected_language || 'en'})
                        </td>
                        <td className="py-2 pr-3">
                          <Badge>{r.final_action || '—'}</Badge>
                        </td>
                        <td className="py-2 pr-3">
                          {r.grounding_passed ? 'Passed' : r.error ? 'Provider Error' : 'Failed'}
                        </td>
                        <td className="py-2 pr-3">{r.latency_ms ?? 0}ms</td>
                        <td className="py-2" title="Estimated token cost based on configured pricing">
                          Est. ${Number(r.cost_estimate || 0).toFixed(5)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </div>
      )}

      {/* Automatic Mode Explicit Confirmation Dialog */}
      <Modal
        open={confirmAutoOpen}
        onClose={() => setConfirmAutoOpen(false)}
        title="Confirm Automatic Replies"
      >
        <div className="space-y-4">
          <div className="flex items-start gap-3 text-sm text-gray-700 bg-warning-50 p-3 rounded-lg border border-warning-200">
            <AlertTriangle className="w-5 h-5 text-warning-600 shrink-0 mt-0.5" />
            <p>
              In <strong>Automatic</strong> mode, AI will send replies directly without waiting for human approval when all safety, confidence, grounding, and intent guardrails pass. Sensitive topics (refunds, complaints, legal, discounts, missing KB) still escalate to staff.
            </p>
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="outline" onClick={() => setConfirmAutoOpen(false)}>
              Cancel
            </Button>
            <Button
              onClick={() => saveSettingsMutation.mutate(true)}
              loading={saveSettingsMutation.isPending}
            >
              Confirm & Enable Automatic
            </Button>
          </div>
        </div>
      </Modal>

      {/* Add Automation Rule Modal */}
      <Modal
        open={ruleModalOpen}
        onClose={() => setRuleModalOpen(false)}
        title="New Automation Rule"
      >
        <div className="space-y-3">
          <Input
            label="Rule Name"
            value={ruleForm.name}
            onChange={(e) => setRuleForm({ ...ruleForm, name: e.target.value })}
            placeholder="e.g. Escalate Wholesale Inquiries"
          />
          <Select
            label="Action"
            value={ruleForm.action}
            onChange={(e) =>
              setRuleForm({ ...ruleForm, action: e.target.value as AutomationRuleItem['action'] })
            }
            options={[
              { value: 'escalate', label: 'Escalate to Staff' },
              { value: 'require_approval', label: 'Require Approval' },
              { value: 'auto_reply', label: 'Allow Auto-Reply' },
            ]}
          />
          <Input
            label="Trigger Intent (optional)"
            value={ruleForm.intent}
            onChange={(e) => setRuleForm({ ...ruleForm, intent: e.target.value })}
            placeholder="e.g. order_intent"
          />
          <Input
            label="Keywords (comma-separated)"
            value={ruleForm.keywords}
            onChange={(e) => setRuleForm({ ...ruleForm, keywords: e.target.value })}
            placeholder="wholesale, bulk, urgent"
          />
          <Input
            label="Priority (lower runs first)"
            type="number"
            value={ruleForm.priority}
            onChange={(e) => setRuleForm({ ...ruleForm, priority: Number(e.target.value) })}
          />
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setRuleModalOpen(false)}>
              Cancel
            </Button>
            <Button
              onClick={() => createRuleMutation.mutate()}
              disabled={!ruleForm.name.trim()}
              loading={createRuleMutation.isPending}
            >
              Create Rule
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
