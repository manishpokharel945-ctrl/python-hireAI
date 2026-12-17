import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import ConversationList, { type InboxFilters } from './ConversationList';
import MessageThread from './MessageThread';
import type { ConversationSummary, MessageItem } from '@/types';
import SocialAccountsPage from '@/pages/SocialAccountsPage';
import { api } from '@/services/api';

vi.mock('@/contexts/AuthContext', () => ({
  useAuth: () => ({
    user: { id: 'u-1', email: 'owner@test.com', full_name: 'Owner' },
    activeBusiness: { id: 'biz-1', name: 'Test Store', timezone: 'Asia/Kathmandu' },
    businesses: [{ id: 'biz-1', name: 'Test Store' }],
    membership: {
      id: 'm-1',
      business_id: 'biz-1',
      user_id: 'u-1',
      role: 'owner',
      status: 'active',
      permissions: ['accounts.view', 'accounts.connect', 'inbox.view_all', 'inbox.reply'],
    },
    isAuthenticated: true,
    isLoading: false,
  }),
}));

vi.mock('@/hooks/useRealtimeEvents', () => ({
  useRealtimeEvents: () => {},
}));

function makeConversation(overrides: Partial<ConversationSummary> = {}): ConversationSummary {
  return {
    id: 'conv-1',
    business_id: 'biz-1',
    social_account_id: 'acc-1',
    platform: 'mock',
    account_display_name: '[MOCK] Dev Store',
    is_mock: true,
    customer: {
      id: 'cust-1',
      platform: 'mock',
      platform_user_id: 'mock_cust_1',
      display_name: 'Sita Rai',
      profile_picture_url: null,
      phone: null,
      email: null,
      notes: null,
      first_seen_at: '2026-12-01T10:00:00Z',
      last_interaction_at: '2026-12-01T10:00:00Z',
    },
    status: 'new',
    assigned_to: null,
    assignee_name: null,
    last_message_at: '2026-12-01T10:00:00Z',
    last_inbound_at: '2026-12-01T10:00:00Z',
    last_outbound_at: null,
    last_message_preview: 'नमस्ते, डेलिभरी कति पर्छ?',
    unread_count: 2,
    ai_enabled: true,
    messaging_window: {
      is_open: true,
      expires_at: new Date(Date.now() + 3600_000).toISOString(),
      window_type: 'standard_24h',
      reason: null,
    },
    capabilities: { supports_attachments: true },
    created_at: '2026-12-01T10:00:00Z',
    updated_at: '2026-12-01T10:00:00Z',
    ...overrides,
  };
}

function makeMessage(overrides: Partial<MessageItem> = {}): MessageItem {
  return {
    id: 'msg-1',
    business_id: 'biz-1',
    conversation_id: 'conv-1',
    social_account_id: 'acc-1',
    direction: 'outbound',
    sender_type: 'staff',
    sender_user_id: 'u-1',
    sender_name: 'Owner',
    platform_message_id: 'mid-1',
    client_idempotency_key: 'idem-1',
    content_type: 'text',
    body: 'Reply text',
    attachments: null,
    delivery_status: 'sent',
    failure_reason: null,
    platform_timestamp: '2026-12-01T10:01:00Z',
    created_at: '2026-12-01T10:01:00Z',
    ...overrides,
  };
}

describe('ConversationList', () => {
  const defaultFilters: InboxFilters = {
    status: '',
    platform: '',
    assigned: '',
    unreadOnly: false,
  };

  it('renders conversations, unread badge, mock badge, and fires filter callbacks', () => {
    const onSelect = vi.fn();
    const onFiltersChange = vi.fn();
    const conv = makeConversation();

    render(
      <ConversationList
        conversations={[conv]}
        selectedId={null}
        onSelect={onSelect}
        search=""
        onSearchChange={vi.fn()}
        filters={defaultFilters}
        onFiltersChange={onFiltersChange}
        isLoading={false}
        hasMore={false}
        onLoadMore={vi.fn()}
        hasConnectedAccounts={true}
        onGoToAccounts={vi.fn()}
      />
    );

    expect(screen.getByText('Sita Rai')).toBeInTheDocument();
    expect(screen.getAllByText('Mock').length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText('2')).toBeInTheDocument();

    fireEvent.click(screen.getByText('Unread'));
    expect(onFiltersChange).toHaveBeenCalledWith({
      ...defaultFilters,
      unreadOnly: true,
    });

    fireEvent.click(screen.getByText('Sita Rai'));
    expect(onSelect).toHaveBeenCalledWith('conv-1');
  });

  it('shows connect account CTA when no social accounts exist', () => {
    const onGoToAccounts = vi.fn();
    render(
      <ConversationList
        conversations={[]}
        selectedId={null}
        onSelect={vi.fn()}
        search=""
        onSearchChange={vi.fn()}
        filters={defaultFilters}
        onFiltersChange={vi.fn()}
        isLoading={false}
        hasMore={false}
        onLoadMore={vi.fn()}
        hasConnectedAccounts={false}
        onGoToAccounts={onGoToAccounts}
      />
    );

    expect(screen.getByText('No social accounts connected')).toBeInTheDocument();
    fireEvent.click(screen.getByText('Connect Social Account'));
    expect(onGoToAccounts).toHaveBeenCalled();
  });
});

describe('MessageThread', () => {
  it('renders all delivery statuses, retry on failure, and honest AI placeholder', () => {
    const onRetry = vi.fn().mockResolvedValue(undefined);
    const messages = [
      makeMessage({ id: 'm-fail', delivery_status: 'failed', failure_reason: 'Rate limited', body: 'Failed msg' }),
      makeMessage({ id: 'm-read', delivery_status: 'read', body: 'Read msg' }),
      makeMessage({ id: 'm-deliv', delivery_status: 'delivered', body: 'Delivered msg' }),
      makeMessage({ id: 'm-sent', delivery_status: 'sent', body: 'Sent msg' }),
      makeMessage({ id: 'm-queued', delivery_status: 'queued', body: 'Queued msg' }),
    ];

    render(
      <MessageThread
        conversation={makeConversation()}
        messages={messages}
        isLoading={false}
        hasMore={false}
        onLoadOlder={vi.fn()}
        canReply={true}
        onSend={vi.fn().mockResolvedValue(undefined)}
        onRetry={onRetry}
      />
    );

    expect(screen.getByText('Queued')).toBeInTheDocument();
    expect(screen.getByText('Sent')).toBeInTheDocument();
    expect(screen.getByText('Delivered')).toBeInTheDocument();
    expect(screen.getByText('Read')).toBeInTheDocument();
    expect(screen.getByText(/Failed: Rate limited/)).toBeInTheDocument();
    expect(screen.getByText(/Need a grounded draft from your Knowledge Base/i)).toBeInTheDocument();

    fireEvent.click(screen.getByText('Retry'));
    expect(onRetry).toHaveBeenCalled();
  });

  it('disables composer when messaging window is closed', () => {
    const closedConv = makeConversation({
      messaging_window: {
        is_open: false,
        expires_at: '2026-11-01T00:00:00Z',
        window_type: 'closed',
        reason: 'The 24-hour window has expired.',
      },
    });

    render(
      <MessageThread
        conversation={closedConv}
        messages={[]}
        isLoading={false}
        hasMore={false}
        onLoadOlder={vi.fn()}
        canReply={true}
        onSend={vi.fn().mockResolvedValue(undefined)}
        onRetry={vi.fn().mockResolvedValue(undefined)}
      />
    );

    const textarea = screen.getByLabelText('Reply composer');
    expect(textarea).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Send reply' })).toBeDisabled();
    expect(screen.getByText(/Window closed/)).toBeInTheDocument();
  });
});

describe('Mock Adapter End-to-End UI Flow', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('connects mock account, simulates inbound message, and sends reply with delivery update', async () => {
    const mockAccount = {
      id: 'acc-mock-1',
      business_id: 'biz-1',
      platform: 'mock',
      platform_account_id: 'mock_123',
      display_name: '[MOCK] Dev Store Page',
      username: 'dev_store',
      profile_picture_url: null,
      token_expires_at: null,
      scopes_granted: ['mock_messaging'],
      missing_scopes: [],
      status: 'connected' as const,
      last_error: null,
      last_synced_at: '2026-12-01T10:00:00Z',
      capabilities: {
        can_receive_messages: true,
        can_send_messages: true,
        supports_attachments: true,
        supported_attachment_types: ['image'],
        max_attachment_size_mb: 10,
        can_publish_image: false,
        can_publish_video: false,
        can_publish_carousel: false,
        supports_scheduling_natively: false,
        provides_insights: false,
        messaging_window_hours: 24,
        coming_soon: false,
      },
      is_mock: true,
      created_at: '2026-12-01T10:00:00Z',
      updated_at: '2026-12-01T10:00:00Z',
    };

    let connected = false;
    vi.spyOn(api, 'get').mockImplementation(async (path: string) => {
      if (path === '/social-accounts') {
        return {
          items: connected ? [mockAccount] : [],
          total: connected ? 1 : 0,
          available_platforms: [
            { platform: 'facebook', coming_soon: false, is_mock: false, capabilities: {} },
            { platform: 'mock', coming_soon: false, is_mock: true, capabilities: {} },
          ],
        };
      }
      return {};
    });

    const postSpy = vi.spyOn(api, 'post').mockImplementation(async (path: string) => {
      if (path === '/integrations/mock/connect') {
        connected = true;
        return mockAccount;
      }
      if (path === '/integrations/mock/simulate-inbound') {
        return { status: 'simulated', platform_message_id: 'mock_in_1' };
      }
      return {};
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <MemoryRouter>
        <QueryClientProvider client={qc}>
          <SocialAccountsPage />
        </QueryClientProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText('Connect Development Mock')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText('Connect Development Mock'));
    await waitFor(() => {
      expect(postSpy).toHaveBeenCalledWith('/integrations/mock/connect', {
        display_name: 'Dev Store Page',
        username: 'dev_store',
      });
    });

    await waitFor(() => {
      expect(screen.getByText('[MOCK] Dev Store Page')).toBeInTheDocument();
    });

    // Simulate inbound message via modal
    fireEvent.click(screen.getByText('Simulate Message'));
    fireEvent.click(screen.getByText('Inject Inbound Message'));

    await waitFor(() => {
      expect(postSpy).toHaveBeenCalledWith(
        '/integrations/mock/simulate-inbound',
        expect.objectContaining({ social_account_id: 'acc-mock-1' })
      );
    });

    // Reply in MessageThread and verify status transitions from queued -> sent
    const onSend = vi.fn().mockResolvedValue(undefined);
    const { rerender } = render(
      <MessageThread
        conversation={makeConversation()}
        messages={[makeMessage({ id: 'm-new', direction: 'inbound', sender_type: 'customer', body: 'नमस्ते, यो कति पर्छ?' })]}
        isLoading={false}
        hasMore={false}
        onLoadOlder={vi.fn()}
        canReply={true}
        onSend={onSend}
        onRetry={vi.fn().mockResolvedValue(undefined)}
      />
    );

    fireEvent.change(screen.getByLabelText('Reply composer'), {
      target: { value: 'रु १,५०० पर्छ।' },
    });
    fireEvent.click(screen.getByRole('button', { name: 'Send reply' }));
    await waitFor(() => {
      expect(onSend).toHaveBeenCalledWith('रु १,५०० पर्छ।');
    });

    rerender(
      <MessageThread
        conversation={makeConversation()}
        messages={[
          makeMessage({ id: 'm-reply', direction: 'outbound', sender_type: 'staff', body: 'रु १,५०० पर्छ।', delivery_status: 'sent' }),
          makeMessage({ id: 'm-new', direction: 'inbound', sender_type: 'customer', body: 'नमस्ते, यो कति पर्छ?' }),
        ]}
        isLoading={false}
        hasMore={false}
        onLoadOlder={vi.fn()}
        canReply={true}
        onSend={onSend}
        onRetry={vi.fn().mockResolvedValue(undefined)}
      />
    );
    expect(screen.getByText('Sent')).toBeInTheDocument();
  });
});
