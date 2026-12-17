export interface User {
  id: string;
  email: string;
  full_name: string;
  is_platform_admin: boolean;
  is_active: boolean;
  email_verified_at: string | null;
  last_login_at: string | null;
  preferred_language: string;
  avatar_url: string | null;
  created_at: string;
}

export interface Business {
  id: string;
  name: string;
  slug: string;
  category: string | null;
  description: string | null;
  country: string;
  timezone: string;
  currency: string;
  phone: string | null;
  email: string | null;
  address: string | null;
  website: string | null;
  logo_url: string | null;
  business_hours: Record<string, { open: string; close: string; closed?: boolean }> | null;
  status: string;
  onboarding_completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface MembershipSummary {
  id: string;
  business_id: string;
  user_id: string;
  role: 'owner' | 'staff';
  status: string;
  permissions: string[];
  custom_permissions: { granted?: string[]; revoked?: string[] } | null;
}

export interface BusinessSwitchResponse {
  business: Business;
  membership: MembershipSummary;
}

export interface BusinessMember {
  id: string;
  business_id: string;
  user_id: string | null;
  role: 'owner' | 'staff';
  permissions: { granted?: string[]; revoked?: string[] } | null;
  status: 'invited' | 'active' | 'suspended';
  invited_at: string | null;
  joined_at: string | null;
  created_at: string;
  user_email: string | null;
  user_full_name: string | null;
  user_avatar_url: string | null;
  invitation_email: string | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
}

export interface ApiError {
  code: string;
  message: string;
  details?: Record<string, unknown>;
  request_id?: string;
}

export interface PlatformCapabilities {
  can_receive_messages: boolean;
  can_send_messages: boolean;
  supports_attachments: boolean;
  supported_attachment_types: string[];
  max_attachment_size_mb: number;
  can_publish_image: boolean;
  can_publish_video: boolean;
  can_publish_carousel: boolean;
  supports_scheduling_natively: boolean;
  provides_insights: boolean;
  messaging_window_hours: number | null;
  coming_soon: boolean;
}

export interface SocialAccount {
  id: string;
  business_id: string;
  platform: string;
  platform_account_id: string;
  display_name: string | null;
  username: string | null;
  profile_picture_url: string | null;
  token_expires_at: string | null;
  scopes_granted: string[];
  missing_scopes: string[];
  status: 'connected' | 'expired' | 'revoked' | 'error' | 'disconnected';
  last_error: string | null;
  last_synced_at: string | null;
  capabilities: PlatformCapabilities;
  is_mock: boolean;
  created_at: string;
  updated_at: string;
}

export interface PlatformCatalogItem {
  platform: string;
  capabilities: PlatformCapabilities;
  coming_soon: boolean;
  is_mock: boolean;
}

export interface CustomerSummary {
  id: string;
  platform: string | null;
  platform_user_id: string | null;
  display_name: string | null;
  profile_picture_url: string | null;
  phone: string | null;
  email: string | null;
  notes: string | null;
  first_seen_at: string | null;
  last_interaction_at: string | null;
}

export interface MessagingWindow {
  is_open: boolean;
  expires_at: string | null;
  window_type: string;
  reason: string | null;
}

export type ConversationStatus =
  | 'new'
  | 'open'
  | 'ai_handling'
  | 'waiting_for_customer'
  | 'waiting_for_staff'
  | 'resolved';

export interface ConversationSummary {
  id: string;
  business_id: string;
  social_account_id: string | null;
  platform: string | null;
  account_display_name: string | null;
  is_mock: boolean;
  customer: CustomerSummary | null;
  status: ConversationStatus;
  assigned_to: string | null;
  assignee_name: string | null;
  last_message_at: string | null;
  last_inbound_at: string | null;
  last_outbound_at: string | null;
  last_message_preview: string | null;
  unread_count: number;
  ai_enabled: boolean;
  ai_unavailable_flag?: boolean;
  ai_status_note?: string | null;
  consecutive_ai_replies?: number;
  summary?: string | null;
  messaging_window: MessagingWindow;
  capabilities: Partial<PlatformCapabilities>;
  created_at: string;
  updated_at: string;
}

export interface MessageItem {
  id: string;
  business_id: string;
  conversation_id: string;
  social_account_id: string | null;
  direction: 'inbound' | 'outbound';
  sender_type: 'customer' | 'staff' | 'ai' | 'system';
  sender_user_id: string | null;
  sender_name: string | null;
  platform_message_id: string | null;
  client_idempotency_key: string | null;
  content_type: string;
  body: string | null;
  attachments: Array<{ type: string; url?: string; filename?: string }> | null;
  delivery_status: 'queued' | 'sent' | 'delivered' | 'read' | 'failed';
  failure_reason: string | null;
  detected_language?: string | null;
  metadata?: {
    ai_run_id?: string;
    ai_mode?: string;
    human_approved?: boolean;
    used_sources?: Array<{ document_title?: string; page?: number | null }>;
    confidence?: number | null;
  } | null;
  platform_timestamp: string | null;
  created_at: string;
}

export interface CursorResponse<T> {
  items: T[];
  next_cursor: string | null;
  has_more: boolean;
}

// --- Milestone 4: Knowledge Base, Products, Policies & AI Assistant ---

export interface KnowledgeChunkItem {
  id: string;
  document_id: string;
  chunk_index: number;
  content: string;
  token_count: number | null;
  metadata: Record<string, unknown> | null;
  created_at: string;
}

export interface KnowledgeDocumentItem {
  id: string;
  business_id: string;
  title: string;
  source_type: string;
  mime_type: string | null;
  status: 'pending' | 'processing' | 'ready' | 'failed' | string;
  error: string | null;
  version: number;
  embedding_model: string | null;
  embedding_dimension: number | null;
  chunk_count: number;
  created_at: string;
  updated_at: string;
  chunks?: KnowledgeChunkItem[] | null;
}

export interface RetrievedSourceItem {
  chunk_id: string | null;
  document_id: string | null;
  document_title: string | null;
  page?: number | null;
  heading?: string | null;
  content?: string;
  score?: number;
}

export interface KnowledgeTestResponse {
  has_relevant_knowledge: boolean;
  message: string | null;
  sources: RetrievedSourceItem[];
  matched_products: Array<Record<string, unknown>>;
}

export interface ProductItem {
  id: string;
  business_id: string;
  name: string;
  description: string | null;
  category: string | null;
  sku: string | null;
  price: number | null;
  currency: string;
  availability_status: 'in_stock' | 'out_of_stock' | 'preorder' | 'discontinued';
  stock_quantity: number | null;
  attributes: Record<string, unknown> | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface ProductCSVPreviewResponse {
  headers: string[];
  sample_rows: Array<Record<string, string>>;
  total_rows: number;
  suggested_mapping: Record<string, string | null>;
}

export interface BusinessPolicyItem {
  id: string;
  business_id: string;
  delivery_policy: string | null;
  delivery_charges: Record<string, unknown> | null;
  return_policy: string | null;
  payment_methods: string[] | Record<string, unknown> | null;
  contact_info: Record<string, unknown> | null;
  hours_exceptions: Array<Record<string, unknown>> | Record<string, unknown> | null;
  discount_rules: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
}

export interface AIUsageSummary {
  metric: string;
  used: number;
  limit: number;
  remaining: number;
  period_start: string;
  period_end: string;
}

export interface AISettingItem {
  id: string;
  business_id: string;
  automation_mode: 'manual' | 'assisted' | 'automatic';
  brand_voice: string | null;
  brand_voice_examples: Array<{ question: string; answer: string }> | null;
  language_preferences: { reply_mode?: string; primary?: string } | null;
  confidence_threshold: number;
  max_auto_messages_per_conversation: number;
  max_consecutive_auto_replies: number;
  auto_reply_enabled: boolean;
  paused_at: string | null;
  paused_by: string | null;
  business_hours_only: boolean;
  out_of_hours_template: string | null;
  handoff_message_template: string | null;
  permitted_intents: string[] | null;
  restricted_intents: string[] | null;
  escalation_rules: { keywords?: string[] } | null;
  custom_instructions: string | null;
  ai_usage?: AIUsageSummary | null;
  updated_at: string;
}

export interface PendingApprovalItem {
  ai_run_id: string;
  conversation_id: string | null;
  message_id: string | null;
  customer_name: string | null;
  platform: string | null;
  customer_message: string | null;
  detected_intent: string | null;
  detected_language: string | null;
  confidence: number | null;
  draft_reply: string | null;
  grounding_passed: boolean | null;
  grounding_errors: string[];
  retrieved_sources: RetrievedSourceItem[];
  policy_reasons: string[];
  approval_status: string;
  created_at: string;
}

export interface AIRunItem {
  id: string;
  business_id: string;
  conversation_id: string | null;
  message_id: string | null;
  detected_language: string | null;
  detected_intent: string | null;
  detected_urgency: string | null;
  purchase_intent_score: number | null;
  confidence: number | null;
  retrieved_sources: RetrievedSourceItem[] | null;
  model: string | null;
  prompt_version: string | null;
  prompt_tokens: number | null;
  completion_tokens: number | null;
  cost_estimate: number | null;
  cost_is_estimate: boolean;
  draft_reply: string | null;
  grounding_passed: boolean | null;
  grounding_errors: string[] | null;
  prompt_injection_detected: boolean;
  policy_decision: { action?: string; reasons?: string[]; requires_human?: boolean } | null;
  final_action: string | null;
  approval_status: string;
  rejection_reason: string | null;
  latency_ms: number | null;
  error: string | null;
  created_at: string;
}

export interface AutomationRuleItem {
  id: string;
  business_id: string;
  name: string;
  rule_type: string | null;
  intent: string | null;
  action: 'auto_reply' | 'require_approval' | 'escalate' | 'tag';
  conditions: Record<string, unknown> | null;
  priority: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface AISuggestResponse {
  ai_run_id: string;
  draft_reply: string;
  detected_intent: string;
  detected_language: string;
  confidence: number;
  grounding_passed: boolean;
  grounding_errors: string[];
  needs_human: boolean;
  retrieved_sources: RetrievedSourceItem[];
  policy_action: string;
  policy_reasons: string[];
  has_relevant_knowledge: boolean;
}

export interface AITestPlaygroundResponse {
  ai_run_id: string;
  draft_reply: string;
  detected_language: string;
  detected_intent: string;
  detected_urgency: string;
  confidence: number;
  grounding_passed: boolean;
  grounding_errors: string[];
  prompt_injection_detected: boolean;
  has_relevant_knowledge: boolean;
  retrieved_sources: RetrievedSourceItem[];
  matched_products: Array<Record<string, unknown>>;
  policy_decision: { action?: string; reasons?: string[]; requires_human?: boolean };
  latency_ms: number;
  cost_estimate: number;
  cost_is_estimate: boolean;
}

export interface ScheduledPostItem {
  id: string;
  content_post_id: string;
  social_account_id: string;
  scheduled_for: string;
  status: string;
  attempts: number;
  next_retry_at: string | null;
  platform_post_id: string | null;
  published_at: string | null;
  last_error: string | null;
  created_at: string;
}

export interface ContentPostItem {
  id: string;
  business_id: string;
  created_by: string | null;
  title: string | null;
  caption: string | null;
  hashtags: string[] | null;
  media: Array<Record<string, unknown>> | null;
  target_platforms: string[] | null;
  content_type: string | null;
  language: string | null;
  tone: string | null;
  objective: string | null;
  status: 'draft' | 'pending_approval' | 'approved' | 'rejected' | 'scheduled' | 'published' | 'failed' | string;
  approved_by: string | null;
  approved_at: string | null;
  ai_generated: boolean;
  generation_metadata: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
  schedules: ScheduledPostItem[];
}

export interface CustomerItem {
  id: string;
  business_id: string;
  platform: string | null;
  platform_user_id: string | null;
  display_name: string | null;
  profile_picture_url: string | null;
  phone: string | null;
  email: string | null;
  communication_preferences: Record<string, unknown> | null;
  first_seen_at: string | null;
  last_interaction_at: string | null;
  created_at: string;
  updated_at: string;
  notes_history: Array<{ id: string; author_id: string | null; note: string; created_at: string }>;
  conversation_count: number;
  message_count: number;
}

export interface LeadItem {
  id: string;
  business_id: string;
  customer_id: string | null;
  conversation_id: string | null;
  source: string | null;
  interested_product_id: string | null;
  interest_text: string | null;
  purchase_intent_score: number | null;
  status: string;
  assigned_to: string | null;
  follow_up_at: string | null;
  notes: string | null;
  lost_reason: string | null;
  converted_value: number | null;
  created_by_type: string;
  ai_confidence: number | null;
  trigger_message_id: string | null;
  dismissed_at: string | null;
  created_at: string;
  updated_at: string;
}
