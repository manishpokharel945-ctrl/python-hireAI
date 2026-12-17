# Webhook Architecture & Processing Pipeline

SocialPilot AI processes incoming Meta (Facebook Messenger & Instagram) webhooks asynchronously, idempotently, and inside tenant-isolated database transactions.

---

## 1. Event Flow Diagram

```mermaid
sequenceDiagram
    autonumber
    participant Meta as Meta Platform
    participant API as FastAPI (/api/v1/webhooks/meta)
    participant DB as PostgreSQL (RLS)
    participant Worker as Celery Worker
    participant Bus as Domain Event Bus / Redis PubSub
    participant UI as Inbox SSE Client

    Meta->>API: POST raw JSON + X-Hub-Signature-256
    API->>API: Constant-time HMAC-SHA256 verification
    alt Invalid Signature
        API->>DB: Log audit attempt (no untrusted payload stored)
        API-->>Meta: 401 Unauthorized
    else Valid Signature
        API->>DB: INSERT webhook_events (UNIQUE provider, event_id)
        alt Duplicate event_id
            API-->>Meta: 200 OK (no-op)
        else New event
            API->>Worker: Enqueue process_webhook_event(event_id)
            API-->>Meta: 200 OK (<50ms)
        end
    end

    Worker->>DB: Resolve social_account -> bind SET LOCAL app.current_business_id
    Worker->>DB: Upsert customer & conversation, insert message (UNIQUE account + mid)
    Worker->>DB: Update unread_count, messaging_window, mark event processed
    Worker->>Bus: Emit inbound_message_stored + publish SSE event
    Bus-->>UI: SSE message.created / conversation.updated
```

---

## 2. Idempotency & Deduplication (Two Layers)

1. **Webhook Event Layer (`webhook_events`)**:
   - Unique constraint `uq_webhook_event (provider, event_id)`.
   - `event_id` is computed deterministically via SHA-256 over the canonicalized single-entry payload so repeated webhook deliveries from Meta collide at the PostgreSQL constraint and are ignored safely.
2. **Message Layer (`messages`)**:
   - Partial unique index `uq_messages_account_platform_msg_id` on `(social_account_id, platform_message_id) WHERE social_account_id IS NOT NULL AND platform_message_id IS NOT NULL`.
   - Echo events (`is_echo=true`) for messages already sent from SocialPilot AI hit the existing `platform_message_id` and are skipped without creating duplicate outbound rows; echoes sent from Meta's native inbox are stored once as `outbound`/`staff` without incrementing `unread_count`.

---

## 3. Out-of-Order & Edge-Case Handling

- **Forward-only Delivery Statuses**: Delivery status transitions follow `queued (0) -> sent (1) -> delivered (2) -> read (3)`. A delayed `delivered` webhook arriving after a `read` watermark never regresses `read` back to `delivered`.
- **Read Watermarks**: Read receipts only promote outbound messages created at or before `watermark_timestamp` that are currently `sent` or `delivered`.
- **Unknown Accounts**: Events referencing an unrecognized or disconnected `platform_account_id` are logged and marked `processed`/`ignored` without failing the worker.
- **Account Revocation**: Permission revocation events update `social_accounts.status = 'revoked'` and push `account.status_changed` over SSE so the owner sees an immediate reconnect alert.

---

## 4. Retry Policy & Failure Handling

- `process_webhook_event` retries up to **5 times** with exponential backoff + jitter (`min(300, 2^attempt * 5 + jitter)` seconds).
- `dispatch_outbound_message` retries **only** transient/retryable errors (HTTP 429, Meta rate-limit codes `4, 17, 32, 613, 80001..80006`, 5xx, network timeouts) up to **4 times**. Permanent errors (revoked token, closed 24h window, unavailable recipient) immediately mark the message `delivery_status = 'failed'` with a human-readable `failure_reason` and notify the UI via SSE.
- Exhausted webhook failures remain persisted in `webhook_events` (`status = 'failed'`, `error`, `attempts`) for inspection.

---

## 5. Meta Privacy Callbacks

- `POST /api/v1/webhooks/meta/data-deletion`: Verifies Meta `signed_request`, anonymizes customer PII matching `platform_user_id`, records a `data_deletion_requests` row, and returns `{ "url": ".../status?code=...", "confirmation_code": "..." }`.
- `GET /api/v1/webhooks/meta/data-deletion/status?code=...`: Returns deletion confirmation status.
- `POST /api/v1/webhooks/meta/deauthorize`: Verifies `signed_request` and writes an audit log entry.
