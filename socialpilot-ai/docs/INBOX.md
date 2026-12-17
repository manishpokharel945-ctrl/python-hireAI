# Unified Inbox Specification

The Unified Inbox consolidates inbound and outbound customer messaging across connected social channels into a real-time, permission-scoped workspace.

---

## 1. Conversation Status State Machine

Allowed statuses: `new`, `open`, `ai_handling` (reserved for Part 3), `waiting_for_customer`, `waiting_for_staff`, `resolved`.

```mermaid
stateDiagram-v2
    [*] --> new: First inbound customer message
    new --> waiting_for_customer: Staff replies
    new --> open: Staff opens / updates status
    new --> waiting_for_staff
    new --> resolved: Staff resolves

    open --> waiting_for_customer: Staff replies
    open --> waiting_for_staff: Inbound message / manual
    open --> resolved
    open --> ai_handling: Reserved (Part 3)

    waiting_for_staff --> waiting_for_customer: Staff replies
    waiting_for_staff --> open
    waiting_for_staff --> resolved

    waiting_for_customer --> waiting_for_staff: Customer replies
    waiting_for_customer --> open
    waiting_for_customer --> resolved

    resolved --> open: Customer sends new inbound message OR staff reopens
```

Invalid manual transitions (e.g., `resolved -> waiting_for_customer`) are rejected with `409 INVALID_STATE_TRANSITION`. Status changes and assignments record both an `audit_logs` entry and a `system` message in the conversation timeline.

---

## 2. Permissions & Data Scoping

Permissions follow `docs/RBAC.md` (`inbox.view_all`, `inbox.view_assigned`, `inbox.reply`, `inbox.assign`, `inbox.manage`):

- **Repository-Layer Enforcement**: `ConversationRepository.inbox_scoped_select()` checks `ctx.has_permission("inbox.view_all")`. Staff without `inbox.view_all` are strictly filtered in SQL to `WHERE assigned_to = :ctx.user_id`.
- **SSE Event Filtering**: Before forwarding `message.created`, `message.status_updated`, `conversation.updated`, or `conversation.assigned` over `/api/v1/sse/events`, the server checks `can_view_all` or `assigned_to == user_id`.

---

## 3. Realtime Transport (SSE)

Server-Sent Events (`GET /api/v1/sse/events?ticket=...`) backed by Redis Pub/Sub (`sse:business:{business_id}`):
1. Client requests a short-lived, single-use opaque ticket via `POST /api/v1/sse/ticket` (so Bearer JWTs never appear in URL query strings or proxy logs).
2. Client opens `EventSource` with the ticket; server streams events with `id:` and `event:` fields and reconnects with exponential backoff (`retry: 3000`).
3. Emitted event types:
   - `message.created`
   - `message.status_updated`
   - `conversation.updated`
   - `conversation.assigned`
   - `account.status_changed`
4. On reconnect, the frontend invalidates TanStack Query caches (`conversations`, `messages`, `unread-count`, `social-accounts`) to sync any missed updates without duplicating rows.

---

## 4. Search & Pagination

- **Cursor Pagination**: Both `GET /api/v1/conversations` and `GET /api/v1/conversations/{id}/messages` use base64 `(timestamp, id)` keyset cursors (`{ items, next_cursor, has_more }`).
- **Multilingual Search**: `q` searches across `customers.display_name` and `messages.body` using PostgreSQL `pg_trgm` GIN indexes (`ILIKE`), supporting both English and Nepali (Devanagari UTF-8) text.

---

## 5. Outbound Idempotency & Delivery States

- Clients send a unique `client_idempotency_key` on `POST /api/v1/conversations/{id}/messages`. A database partial unique index `uq_messages_conv_client_idem (conversation_id, client_idempotency_key)` prevents double-sends on retries or double-clicks.
- Messages start as `queued`, transition to `sent` only after the platform API confirms acceptance, advance to `delivered` / `read` on webhook receipts, or show `failed` with `failure_reason` and a manual Retry action.
