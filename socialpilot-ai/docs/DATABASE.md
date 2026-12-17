# SocialPilot AI — Database Design Document

> **Target Engine:** PostgreSQL 16+ with `pgvector`, `pgcrypto`, and `citext` extensions  
> **ORM / Migrations:** SQLAlchemy 2.x (async) + Alembic  
> **Scope:** Multi-tenant SaaS schema for AI-assisted social inbox, RAG knowledge base, content studio, CRM/leads, billing, and observability.

---

## Table of Contents

1. [Design Principles](#1-design-principles)
2. [Entity Relationship Diagram](#2-entity-relationship-diagram)
3. [Index Strategy](#3-index-strategy)
4. [ON DELETE Behavior](#4-on-delete-behavior)
5. [Soft Deletion](#5-soft-deletion)
6. [JSONB Schemas](#6-jsonb-schemas)
7. [RLS Policies](#7-rls-policies)

---

## 1. Design Principles

SocialPilot AI's PostgreSQL schema is governed by nine foundational engineering rules:

### 1.1 UUID v4 Primary Keys (`gen_random_uuid()`)
- Every table uses a `UUID` primary key defaulting to `gen_random_uuid()` (built-in PostgreSQL 13+ / `pgcrypto`).
- **Why:** Prevents sequential ID enumeration across tenants (IDOR defense-in-depth), allows safe client/worker pre-generation of IDs (e.g., idempotency keys, file upload paths), and simplifies future sharding or cross-environment data merging.

### 1.2 UTC Timezone-Aware Audit Timestamps (`created_at`, `updated_at`)
- Every mutable table includes `created_at TIMESTAMPTZ NOT NULL DEFAULT now()` and `updated_at TIMESTAMPTZ NOT NULL DEFAULT now()`.
- All timestamps are stored in **UTC** (`TIMESTAMPTZ`). Business-local display and business-hours calculations convert using `businesses.timezone` (e.g., `Asia/Kathmandu`, UTC+05:45).
- `updated_at` is maintained consistently via a shared PostgreSQL `BEFORE UPDATE` trigger (`set_updated_at()`) in addition to ORM `onupdate` hooks so raw SQL and bulk updates remain accurate.
- **Append-only exception:** `audit_logs` is strictly immutable (`INSERT`-only) and carries only `created_at` (no `updated_at`, as rows may never be updated).

### 1.3 Soft Deletion (`deleted_at`) Where Appropriate
- Business-critical entities whose premature physical deletion would break historical references, billing/audit trails, or accidental-deletion recovery use `deleted_at TIMESTAMPTZ NULL` (see [Section 5](#5-soft-deletion)).
- Unique constraints on soft-deletable tables use partial unique indexes (`WHERE deleted_at IS NULL`) so identifiers such as `businesses.slug` or `products.sku` can be reused after deletion.

### 1.4 Deliberate Foreign Key `ON DELETE` Behavior
- Every relationship explicitly declares `ON DELETE CASCADE`, `ON DELETE RESTRICT`, or `ON DELETE SET NULL` based on ownership, auditability, and referential safety (see [Section 4](#4-on-delete-behavior)).
- No implicit `NO ACTION` defaults are left unexamined.

### 1.5 Indexes on Every Foreign Key and Common Filter
- PostgreSQL does **not** automatically index foreign key columns. Every FK column has a dedicated B-tree index (standalone or as the leading/covered column of a composite index) to avoid sequential scans on joins and parent deletes.
- Common query patterns (tenant inbox sorting, due scheduled posts, unread counts, vector similarity, JSONB containment) have tailored composite, partial, GIN, and HNSW indexes (see [Section 3](#3-index-strategy)).

### 1.6 Database Transactions for Multi-Step Operations
- Multi-table mutations execute inside a single ACID transaction (`async with session.begin():`):
  - **Business onboarding:** Creating `businesses` + owner `business_members` + default `ai_settings` + initial trial `subscriptions` + `audit_logs` entry.
  - **Refresh token rotation:** Validating current `refresh_tokens`, marking `revoked_at`/`replaced_by`, and inserting the successor token atomically (with reuse detection revoking the entire `family_id` in one transaction).
  - **Inbound webhook ingestion:** Upserting `webhook_events`, upserting `customers`, upserting `conversations`, inserting `messages`, incrementing `unread_count`, and updating `last_inbound_at`.
  - **AI reply dispatch:** Recording `ai_runs`, inserting outbound `messages`, updating `conversations.last_outbound_at`, and incrementing `usage_records`.
  - **Knowledge base re-indexing:** Updating `knowledge_documents.version` & `status`, replacing `knowledge_chunks` atomically.
- Deferred circular FKs (e.g., `messages.ai_run_id` ↔ `ai_runs.message_id`) are updated cleanly inside the same transaction.

### 1.7 `pgvector` Extension for Embeddings
- `CREATE EXTENSION IF NOT EXISTS vector;` enables native vector storage and similarity search in `knowledge_chunks.embedding` (`vector(1536)`), avoiding external vector DB operational overhead while keeping RAG retrieval inside the same tenant-isolated, RLS-enforced transactional boundary.

### 1.8 Mandatory Non-Null `business_id` on All Business-Owned Tables
- Every tenant-owned table carries `business_id UUID NOT NULL REFERENCES businesses(id)` as a structural invariant.
- Only **platform/identity tables** (`users`, `refresh_tokens`, `subscription_plans`), the **tenant root** (`businesses`), and **dual-scope system logs** (`audit_logs`, `webhook_events`, where `business_id` is nullable for platform-level events or unattributed webhooks) are exempt from non-null `business_id`.

### 1.9 Row-Level Security (RLS) on All Business-Owned Tables
- Defense-in-depth tenant isolation is enforced at the database layer via PostgreSQL RLS policies (`ENABLE` + `FORCE ROW LEVEL SECURITY`) keyed off `current_setting('app.current_business_id', true)` (see [Section 7](#7-rls-policies)).
- Even if an application repository omits a `WHERE business_id = ...` predicate, PostgreSQL prevents cross-tenant reads and writes.

---

## 2. Entity Relationship Diagram

The schema comprises **22 tables** organized across four cohesive domains. Below is a high-level cross-domain overview followed by detailed domain ER diagrams containing every table, column, key marker, and cardinality.

### 2.0 Cross-Domain Overview

```mermaid
flowchart LR
    subgraph Identity["1. Identity & Multi-Tenancy"]
        users
        refresh_tokens
        businesses
        business_members
    end

    subgraph InboxCRM["2. Social, Inbox & CRM"]
        social_accounts
        customers
        conversations
        messages
        leads
        products
    end

    subgraph AIKnowledge["3. Knowledge Base & AI Engine"]
        knowledge_documents
        knowledge_chunks
        ai_settings
        automation_rules
        ai_runs
    end

    subgraph StudioBillingOps["4. Content, Billing & Platform Ops"]
        content_posts
        scheduled_posts
        subscription_plans
        subscriptions
        usage_records
        audit_logs
        webhook_events
    end

    businesses --> business_members
    users --> business_members
    businesses --> social_accounts
    businesses --> customers
    social_accounts --> conversations
    customers --> conversations
    conversations --> messages
    conversations --> leads
    products --> leads
    businesses --> knowledge_documents
    knowledge_documents --> knowledge_chunks
    businesses --> ai_settings
    businesses --> automation_rules
    conversations --> ai_runs
    messages <--> ai_runs
    content_posts --> scheduled_posts
    social_accounts --> scheduled_posts
    subscription_plans --> subscriptions
    businesses --> subscriptions
    businesses --> usage_records
    businesses -.-> audit_logs
    businesses -.-> webhook_events
```

---

### 2.1 Domain 1: Identity, Authentication & Multi-Tenancy

Tables: `users`, `refresh_tokens`, `businesses`, `business_members`

```mermaid
erDiagram
    users ||--o{ refresh_tokens : "owns"
    users ||--o{ business_members : "belongs_to"
    users ||--o{ business_members : "invites"
    businesses ||--o{ business_members : "has_members"

    users {
        uuid id PK "gen_random_uuid()"
        citext email UK "unique, case-insensitive"
        text password_hash
        varchar full_name
        boolean is_platform_admin
        boolean is_active
        timestamptz email_verified_at
        timestamptz last_login_at
        varchar preferred_language
        text avatar_url
        timestamptz created_at
        timestamptz updated_at
        timestamptz deleted_at
    }

    refresh_tokens {
        uuid id PK "gen_random_uuid()"
        uuid user_id FK "-> users.id"
        varchar token_hash UK
        uuid family_id "rotation family"
        timestamptz expires_at
        timestamptz revoked_at
        uuid replaced_by FK "-> refresh_tokens.id (self)"
        text user_agent
        inet ip
        timestamptz created_at
        timestamptz updated_at
    }

    businesses {
        uuid id PK "gen_random_uuid()"
        varchar name
        varchar slug UK "partial unique WHERE deleted_at IS NULL"
        varchar category
        text description
        varchar country
        varchar timezone
        varchar currency
        varchar phone
        citext email
        text address
        text website
        text logo_url
        jsonb business_hours
        varchar status
        timestamptz onboarding_completed_at
        timestamptz created_at
        timestamptz updated_at
        timestamptz deleted_at
    }

    business_members {
        uuid id PK "gen_random_uuid()"
        uuid business_id FK "-> businesses.id"
        uuid user_id FK "-> users.id"
        varchar role "owner | staff"
        jsonb permissions
        varchar status "invited | active | suspended"
        uuid invited_by FK "-> users.id"
        timestamptz invited_at
        timestamptz joined_at
        timestamptz created_at
        timestamptz updated_at
    }
```

> **Unique Constraints:**
> - `users(email)` — case-insensitive uniqueness via `CITEXT` (or `UNIQUE INDEX ON users (lower(email)) WHERE deleted_at IS NULL`).
> - `businesses(slug)` — unique among active/non-deleted businesses (`WHERE deleted_at IS NULL`).
> - `business_members(business_id, user_id)` — prevents duplicate membership rows per user/business pair.

---

### 2.2 Domain 2: Social Accounts, Unified Inbox & CRM

Tables: `social_accounts`, `customers`, `conversations`, `messages`, `leads`, `products`

```mermaid
erDiagram
    businesses ||--o{ social_accounts : "connects"
    businesses ||--o{ customers : "tracks"
    businesses ||--o{ conversations : "owns"
    businesses ||--o{ messages : "owns"
    businesses ||--o{ leads : "owns"
    businesses ||--o{ products : "catalogs"

    social_accounts ||--o{ conversations : "receives"
    customers ||--o{ conversations : "participates_in"
    customers ||--o{ leads : "generates"
    conversations ||--o{ messages : "contains"
    conversations ||--o{ leads : "originates"
    products ||--o{ leads : "referenced_by"

    users ||--o{ conversations : "assigned_to"
    users ||--o{ messages : "sends_as_staff"
    users ||--o{ leads : "assigned_to"
    ai_runs ||--o| messages : "generates"

    social_accounts {
        uuid id PK
        uuid business_id FK "-> businesses.id"
        varchar platform "facebook | instagram"
        varchar platform_account_id
        varchar display_name
        varchar username
        text profile_picture_url
        text access_token_encrypted
        text refresh_token_encrypted
        timestamptz token_expires_at
        text_arr scopes_granted
        varchar status
        text last_error
        timestamptz last_synced_at
        jsonb capabilities
        jsonb metadata
        timestamptz created_at
        timestamptz updated_at
    }

    customers {
        uuid id PK
        uuid business_id FK "-> businesses.id"
        varchar platform
        varchar platform_user_id
        varchar display_name
        text profile_picture_url
        varchar phone
        citext email
        text notes
        jsonb communication_preferences
        timestamptz first_seen_at
        timestamptz last_interaction_at
        timestamptz created_at
        timestamptz updated_at
    }

    conversations {
        uuid id PK
        uuid business_id FK "-> businesses.id"
        uuid social_account_id FK "-> social_accounts.id"
        uuid customer_id FK "-> customers.id"
        varchar platform_conversation_id
        conversation_status status "new | open | ai_handling | waiting_for_customer | waiting_for_staff | resolved"
        uuid assigned_to FK "-> users.id"
        timestamptz last_message_at
        timestamptz last_inbound_at "24h window tracking"
        timestamptz last_outbound_at
        integer unread_count
        boolean ai_enabled
        timestamptz messaging_window_expires_at
        varchar messaging_window_type "standard_24h | ad_7d | closed"
        text summary
        varchar detected_language
        jsonb metadata
        timestamptz created_at
        timestamptz updated_at
    }

    messages {
        uuid id PK
        uuid business_id FK "-> businesses.id"
        uuid conversation_id FK "-> conversations.id"
        uuid social_account_id FK "-> social_accounts.id"
        varchar direction "inbound | outbound"
        varchar sender_type "customer | staff | ai | system"
        uuid sender_user_id FK "-> users.id (nullable)"
        varchar platform_message_id
        varchar client_idempotency_key
        varchar content_type "text | image | video | audio | file | template"
        text body
        jsonb attachments
        varchar delivery_status "queued | sent | delivered | read | failed"
        text failure_reason
        uuid ai_run_id FK "-> ai_runs.id (nullable)"
        timestamptz platform_timestamp
        timestamptz created_at
        timestamptz updated_at
    }

    products {
        uuid id PK
        uuid business_id FK "-> businesses.id"
        varchar name
        text description
        varchar category
        varchar sku
        numeric price
        varchar currency
        varchar availability_status
        integer stock_quantity
        jsonb attributes
        jsonb image_urls "JSONB array"
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
        timestamptz deleted_at
    }

    leads {
        uuid id PK
        uuid business_id FK "-> businesses.id"
        uuid customer_id FK "-> customers.id"
        uuid conversation_id FK "-> conversations.id"
        varchar source
        uuid interested_product_id FK "-> products.id"
        text interest_text
        numeric purchase_intent_score
        varchar status
        uuid assigned_to FK "-> users.id"
        timestamptz follow_up_at
        text notes
        numeric converted_value
        varchar created_by_type "ai | staff | system"
        timestamptz created_at
        timestamptz updated_at
        timestamptz deleted_at
    }
```

> **Unique Constraints:**
> - `social_accounts(business_id, platform, platform_account_id)`
> - `customers(business_id, platform, platform_user_id)`
> - `conversations(business_id, social_account_id, platform_conversation_id)` (partial or unique when `platform_conversation_id IS NOT NULL`)
> - `messages(business_id, conversation_id, platform_message_id)` (partial unique `WHERE platform_message_id IS NOT NULL` for webhook deduplication)

---

### 2.3 Domain 3: Knowledge Base & AI Engine

Tables: `knowledge_documents`, `knowledge_chunks`, `ai_settings`, `automation_rules`, `ai_runs`

```mermaid
erDiagram
    businesses ||--o{ knowledge_documents : "uploads"
    businesses ||--o{ knowledge_chunks : "owns"
    knowledge_documents ||--o{ knowledge_chunks : "splits_into"

    businesses ||--|| ai_settings : "configures"
    users ||--o{ ai_settings : "pauses"
    businesses ||--o{ automation_rules : "defines"

    businesses ||--o{ ai_runs : "executes"
    conversations ||--o{ ai_runs : "evaluated_in"
    messages ||--o{ ai_runs : "triggers"

    knowledge_documents {
        uuid id PK
        uuid business_id FK "-> businesses.id"
        varchar title
        varchar source_type "upload | url | faq | product_sync"
        text file_path
        varchar mime_type
        varchar status "pending | processing | indexed | failed"
        text error
        integer version
        varchar content_hash
        timestamptz created_at
        timestamptz updated_at
        timestamptz deleted_at
    }

    knowledge_chunks {
        uuid id PK
        uuid business_id FK "-> businesses.id"
        uuid document_id FK "-> knowledge_documents.id"
        integer chunk_index
        text content
        vector_1536 embedding "vector(1536) HNSW"
        integer token_count
        jsonb metadata
        timestamptz created_at
        timestamptz updated_at
    }

    ai_settings {
        uuid id PK
        uuid business_id FK "-> businesses.id (UNIQUE)"
        varchar automation_mode "off | suggest | semi_auto | auto"
        varchar brand_voice
        jsonb language_preferences
        numeric confidence_threshold
        integer max_auto_messages_per_conversation
        boolean auto_reply_enabled
        timestamptz paused_at
        uuid paused_by FK "-> users.id"
        boolean business_hours_only
        jsonb escalation_rules
        text custom_instructions
        timestamptz created_at
        timestamptz updated_at
    }

    automation_rules {
        uuid id PK
        uuid business_id FK "-> businesses.id"
        varchar name
        varchar rule_type
        varchar intent
        varchar action
        jsonb conditions
        integer priority
        boolean is_active
        timestamptz created_at
        timestamptz updated_at
    }

    ai_runs {
        uuid id PK
        uuid business_id FK "-> businesses.id"
        uuid conversation_id FK "-> conversations.id"
        uuid message_id FK "-> messages.id"
        varchar detected_language
        varchar detected_intent
        numeric confidence
        jsonb retrieved_sources
        varchar model
        integer prompt_tokens
        integer completion_tokens
        numeric cost_estimate
        jsonb policy_decision
        varchar final_action
        integer latency_ms
        text error
        timestamptz created_at
        timestamptz updated_at
    }
```

> **Key Notes:**
> - `ai_settings.business_id` is `UNIQUE` (strict 1:1 configuration per business).
> - `messages.ai_run_id` references the `ai_runs` row that generated an AI outbound message, while `ai_runs.message_id` references the inbound customer `messages` row that triggered the evaluation.

---

### 2.4 Domain 4: Content Studio, Billing & Platform Operations

Tables: `content_posts`, `scheduled_posts`, `subscription_plans`, `subscriptions`, `usage_records`, `audit_logs`, `webhook_events`

```mermaid
erDiagram
    businesses ||--o{ content_posts : "authors"
    users ||--o{ content_posts : "creates"
    users ||--o{ content_posts : "approves"
    businesses ||--o{ scheduled_posts : "schedules"
    content_posts ||--o{ scheduled_posts : "published_via"
    social_accounts ||--o{ scheduled_posts : "publishes_to"

    subscription_plans ||--o{ subscriptions : "defines_tier"
    businesses ||--o{ subscriptions : "subscribes"
    businesses ||--o{ usage_records : "meters"

    businesses |o--o{ audit_logs : "scoped_to"
    users |o--o{ audit_logs : "acts_in"
    businesses |o--o{ webhook_events : "attributed_to"

    content_posts {
        uuid id PK
        uuid business_id FK "-> businesses.id"
        uuid created_by FK "-> users.id"
        varchar title
        text caption
        jsonb hashtags "JSONB array"
        jsonb media
        jsonb target_platforms "JSONB array"
        varchar content_type
        varchar language
        varchar tone
        varchar objective
        varchar status "draft | pending_approval | approved | scheduled | published | archived"
        uuid approved_by FK "-> users.id"
        timestamptz approved_at
        boolean ai_generated
        jsonb generation_metadata
        timestamptz created_at
        timestamptz updated_at
        timestamptz deleted_at
    }

    scheduled_posts {
        uuid id PK
        uuid business_id FK "-> businesses.id"
        uuid content_post_id FK "-> content_posts.id"
        uuid social_account_id FK "-> social_accounts.id"
        timestamptz scheduled_for
        varchar status "pending | queued | publishing | published | failed | cancelled"
        integer attempts
        timestamptz next_retry_at
        varchar platform_post_id
        timestamptz published_at
        text last_error
        varchar idempotency_key UK
        timestamptz created_at
        timestamptz updated_at
    }

    subscription_plans {
        uuid id PK
        varchar code UK
        varchar name
        numeric price_amount
        varchar currency
        varchar billing_interval "monthly | yearly"
        jsonb entitlements
        boolean is_active
        integer sort_order
        timestamptz created_at
        timestamptz updated_at
    }

    subscriptions {
        uuid id PK
        uuid business_id FK "-> businesses.id"
        uuid plan_id FK "-> subscription_plans.id"
        varchar status "trialing | active | past_due | canceled | expired"
        timestamptz current_period_start
        timestamptz current_period_end
        boolean cancel_at_period_end
        varchar payment_provider "esewa | khalti | stripe | manual"
        varchar provider_customer_id
        varchar provider_subscription_id
        timestamptz created_at
        timestamptz updated_at
    }

    usage_records {
        uuid id PK
        uuid business_id FK "-> businesses.id"
        varchar metric
        timestamptz period_start
        timestamptz period_end
        bigint count
        bigint limit_value
        timestamptz last_recorded_at
        timestamptz created_at
        timestamptz updated_at
    }

    audit_logs {
        uuid id PK
        uuid business_id FK "-> businesses.id (nullable)"
        uuid actor_user_id FK "-> users.id (nullable)"
        varchar actor_type "user | system | ai | webhook"
        varchar action
        varchar entity_type
        uuid entity_id
        jsonb metadata
        inet ip
        text user_agent
        timestamptz created_at "APPEND-ONLY"
    }

    webhook_events {
        uuid id PK
        varchar provider "meta | esewa | khalti | stripe"
        varchar event_id
        varchar event_type
        uuid business_id FK "-> businesses.id (nullable)"
        jsonb payload
        boolean signature_valid
        varchar status "received | processing | processed | failed | ignored"
        integer attempts
        text error
        timestamptz received_at
        timestamptz processed_at
        timestamptz created_at
        timestamptz updated_at
    }
```

> **Unique Constraints:**
> - `scheduled_posts(idempotency_key)` — prevents duplicate social publishes across Celery worker retries.
> - `subscription_plans(code)` — unique plan slug (`free_trial`, `starter`, `growth`, `pro`).
> - `usage_records(business_id, metric, period_start)` — supports atomic `INSERT ... ON CONFLICT DO UPDATE SET count = usage_records.count + 1`.
> - `webhook_events(provider, event_id)` — guarantees idempotent webhook ingestion across provider retries.

---

## 3. Index Strategy

### 3.1 Vector Search Strategy (`pgvector` HNSW on `knowledge_chunks.embedding`)

| Property | Configuration | Rationale |
|---|---|---|
| **Column Type** | `vector(1536)` | Matches 1536-dimension embeddings (compatible with OpenAI `text-embedding-ada-002`, `text-embedding-3-small`, and equivalent provider abstractions). |
| **Index Type** | `HNSW` (`USING hnsw`) | Provides significantly faster approximate nearest neighbor (ANN) query latency with high recall for RAG retrieval compared to IVFFlat. Unlike IVFFlat, HNSW requires **no pre-training step** (`lists` clustering), works accurately starting from row 1, and supports incremental document uploads without periodic index rebuilds. |
| **Distance Operator** | `vector_cosine_ops` (`<=>`) | Normalized semantic similarity invariant to chunk length / embedding magnitude. |
| **Build Parameters** | `m = 16, ef_construction = 64` | Balanced recall/memory footprint for SME knowledge bases (hundreds to tens of thousands of chunks per business). |
| **Query Tuning** | `SET LOCAL hnsw.ef_search = 40` | Adjustable per query if higher recall is required; paired with `btree (business_id)` and `btree (business_id, document_id)` for tenant-filtered RAG queries. |

```sql
CREATE INDEX idx_knowledge_chunks_embedding_hnsw
    ON knowledge_chunks
    USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

CREATE INDEX idx_knowledge_chunks_business_id
    ON knowledge_chunks (business_id);

CREATE INDEX idx_knowledge_chunks_doc_chunk
    ON knowledge_chunks (business_id, document_id, chunk_index);
```

> **Multi-Tenant Filtered Vector Search Note:** Because HNSW indexes are global across the table while queries filter by `business_id` (both explicitly and via RLS), **pgvector 0.8.0+ iterative index scans** (`SET LOCAL hnsw.iterative_scan = relaxed_order;`) should be enabled on RAG queries so small-tenant vector lookups never suffer from post-filtering under-retrieval.

### 3.2 Complete Index Catalog (All Foreign Keys & Common Filters)

Every foreign key has an index, and high-traffic endpoints have covering composite or partial indexes:

| Table | Index Definition | Purpose |
|---|---|---|
| `users` | `UNIQUE (email)` (`CITEXT`) | Case-insensitive login/lookup. |
| `users` | `INDEX (is_active) WHERE deleted_at IS NULL` | Active user filtering. |
| `refresh_tokens` | `UNIQUE (token_hash)` | Fast token validation on `/auth/refresh`. |
| `refresh_tokens` | `INDEX (user_id)` | FK index; `/auth/logout-all` revocation. |
| `refresh_tokens` | `INDEX (family_id)` | Reuse detection bulk family revocation. |
| `refresh_tokens` | `INDEX (replaced_by) WHERE replaced_by IS NOT NULL` | FK index on self-reference. |
| `refresh_tokens` | `INDEX (expires_at) WHERE revoked_at IS NULL` | Expired token cleanup job. |
| `businesses` | `UNIQUE (slug) WHERE deleted_at IS NULL` | Public/API slug resolution for active workspaces. |
| `businesses` | `INDEX (status) WHERE deleted_at IS NULL` | Active/suspended workspace queries. |
| `business_members` | `UNIQUE (business_id, user_id)` | Covers `business_id` FK & prevents duplicate membership. |
| `business_members` | `INDEX (user_id, status)` | FK index; "List my businesses" on login/switcher. |
| `business_members` | `INDEX (invited_by) WHERE invited_by IS NOT NULL` | FK index on inviter user. |
| `social_accounts` | `UNIQUE (business_id, platform, platform_account_id)` | Covers `business_id` FK & OAuth account upsert. |
| `social_accounts` | `INDEX (platform, platform_account_id)` | Inbound webhook routing to business & account. |
| `social_accounts` | `INDEX (token_expires_at) WHERE status = 'connected'` | Proactive OAuth token refresh scheduler. |
| `customers` | `UNIQUE (business_id, platform, platform_user_id)` | Covers `business_id` FK & webhook customer upsert. |
| `customers` | `INDEX (business_id, last_interaction_at DESC)` | CRM customer list sorted by recent activity. |
| `customers` | `INDEX (business_id, phone) WHERE phone IS NOT NULL` | Phone lookup / customer deduplication. |
| `conversations` | `INDEX (business_id, status, last_message_at DESC)` | Primary Unified Inbox query (filter by status, newest first). |
| `conversations` | `INDEX (business_id, assigned_to, status)` | Staff "Assigned to me" inbox filter & `assigned_to` FK. |
| `conversations` | `INDEX (social_account_id)` | FK index on `social_account_id`. |
| `conversations` | `INDEX (customer_id)` | FK index; customer conversation history. |
| `conversations` | `UNIQUE (business_id, social_account_id, platform_conversation_id) WHERE platform_conversation_id IS NOT NULL` | Webhook conversation matching. |
| `conversations` | `INDEX (business_id) WHERE unread_count > 0` | Fast unread inbox badge count. |
| `messages` | `INDEX (business_id, conversation_id, created_at DESC)` | Covers FKs (`business_id`, `conversation_id`) & paginated chat thread view. |
| `messages` | `UNIQUE (business_id, conversation_id, platform_message_id) WHERE platform_message_id IS NOT NULL` | Webhook message idempotency. |
| `messages` | `INDEX (sender_user_id) WHERE sender_user_id IS NOT NULL` | FK index on staff sender. |
| `messages` | `INDEX (ai_run_id) WHERE ai_run_id IS NOT NULL` | FK index linking outbound reply to `ai_runs`. |
| `leads` | `INDEX (business_id, status, created_at DESC) WHERE deleted_at IS NULL` | Pipeline/CRM board queries. |
| `leads` | `INDEX (business_id, assigned_to, follow_up_at) WHERE deleted_at IS NULL` | Staff follow-up reminders & `assigned_to` FK. |
| `leads` | `INDEX (customer_id)` | FK index; leads per customer. |
| `leads` | `INDEX (conversation_id)` | FK index; leads linked to conversation. |
| `leads` | `INDEX (interested_product_id) WHERE interested_product_id IS NOT NULL` | FK index; product interest analytics. |
| `products` | `INDEX (business_id, is_active, category) WHERE deleted_at IS NULL` | Active catalog filtering for UI & AI product context. |
| `products` | `UNIQUE (business_id, sku) WHERE sku IS NOT NULL AND deleted_at IS NULL` | Per-business unique SKU among active products. |
| `products` | `GIN INDEX (attributes)` | Optional attribute filtering on JSONB specs. |
| `knowledge_documents` | `INDEX (business_id, status) WHERE deleted_at IS NULL` | KB list & pending document worker polling. |
| `knowledge_documents` | `INDEX (business_id, content_hash) WHERE deleted_at IS NULL` | Duplicate upload detection. |
| `knowledge_chunks` | `HNSW INDEX (embedding vector_cosine_ops)` | Fast semantic ANN search for RAG. |
| `knowledge_chunks` | `INDEX (business_id)` | Required for tenant isolation / RLS filtering. |
| `knowledge_chunks` | `INDEX (business_id, document_id, chunk_index)` | Covers `document_id` FK & ordered chunk reconstruction. |
| `ai_settings` | `UNIQUE (business_id)` | Enforces 1:1 per business & covers FK. |
| `ai_settings` | `INDEX (paused_by) WHERE paused_by IS NOT NULL` | FK index on `paused_by`. |
| `automation_rules` | `INDEX (business_id, is_active, priority ASC)` | Ordered rule evaluation during AI pipeline. |
| `content_posts` | `INDEX (business_id, status, created_at DESC) WHERE deleted_at IS NULL` | Content Studio drafts/approval queue. |
| `content_posts` | `INDEX (created_by)` | FK index on post author. |
| `content_posts` | `INDEX (approved_by) WHERE approved_by IS NOT NULL` | FK index on post approver. |
| `scheduled_posts` | `UNIQUE (idempotency_key)` | Prevents duplicate publishing. |
| `scheduled_posts` | `INDEX (status, scheduled_for) WHERE status IN ('pending', 'queued')` | Celery Beat due-post dispatcher poll. |
| `scheduled_posts` | `INDEX (status, next_retry_at) WHERE status = 'failed' AND next_retry_at IS NOT NULL` | Retry backoff queue. |
| `scheduled_posts` | `INDEX (business_id, scheduled_for DESC)` | Covers `business_id` FK & Content Calendar range queries. |
| `scheduled_posts` | `INDEX (content_post_id)` | FK index. |
| `scheduled_posts` | `INDEX (social_account_id)` | FK index; per-channel schedule lookup. |
| `subscription_plans` | `UNIQUE (code)` | Plan lookup (`free_trial`, `starter`, etc.). |
| `subscription_plans` | `INDEX (is_active, sort_order)` | Pricing page display. |
| `subscriptions` | `INDEX (business_id, status)` | Active subscription / entitlement resolution. |
| `subscriptions` | `UNIQUE (business_id) WHERE status IN ('trialing', 'active', 'past_due')` | Guarantees at most one live subscription per business. |
| `subscriptions` | `INDEX (plan_id)` | FK index. |
| `subscriptions` | `INDEX (payment_provider, provider_subscription_id) WHERE provider_subscription_id IS NOT NULL` | Payment webhook correlation. |
| `usage_records` | `UNIQUE (business_id, metric, period_start)` | Covers `business_id` FK & atomic quota upsert. |
| `audit_logs` | `INDEX (business_id, created_at DESC) WHERE business_id IS NOT NULL` | Tenant audit log viewer. |
| `audit_logs` | `INDEX (actor_user_id, created_at DESC) WHERE actor_user_id IS NOT NULL` | FK index; user activity trace. |
| `audit_logs` | `INDEX (entity_type, entity_id, created_at DESC)` | Entity history inspection. |
| `webhook_events` | `UNIQUE (provider, event_id)` | Idempotent webhook deduplication. |
| `webhook_events` | `INDEX (status, received_at) WHERE status IN ('received', 'failed')` | Worker retry/processing queue. |
| `webhook_events` | `INDEX (business_id, received_at DESC) WHERE business_id IS NOT NULL` | FK index & per-tenant webhook debugging. |
| `ai_runs` | `INDEX (business_id, created_at DESC)` | AI usage/cost analytics & observability. |
| `ai_runs` | `INDEX (conversation_id, created_at DESC)` | FK index; conversation AI trace. |
| `ai_runs` | `INDEX (message_id)` | FK index; inbound message trigger lookup. |

---

## 4. ON DELETE Behavior

Every foreign key explicitly specifies its `ON DELETE` rule to prevent accidental data loss, orphaned records, or blocked deletions:

| Child Table | Column | Referenced Table | `ON DELETE` Rule | Rationale |
|---|---|---|---|---|
| `refresh_tokens` | `user_id` | `users(id)` | `CASCADE` | Tokens have no meaning without the user account. |
| `refresh_tokens` | `replaced_by` | `refresh_tokens(id)` | `SET NULL` | Allows pruning expired ancestor tokens without breaking newer rows. |
| `business_members` | `business_id` | `businesses(id)` | `CASCADE` | Membership is strictly owned by the business workspace. |
| `business_members` | `user_id` | `users(id)` | `CASCADE` | If a user is permanently purged, their workspace memberships are removed. |
| `business_members` | `invited_by` | `users(id)` | `SET NULL` | Preserve membership record if the inviting admin later leaves or is deleted. |
| `social_accounts` | `business_id` | `businesses(id)` | `CASCADE` | Channel connections belong exclusively to the business. |
| `customers` | `business_id` | `businesses(id)` | `CASCADE` | Customer CRM records belong to the business. |
| `conversations` | `business_id` | `businesses(id)` | `CASCADE` | Tenant-owned data cleaned up if workspace is hard-purged. |
| `conversations` | `social_account_id` | `social_accounts(id)` | `RESTRICT` | Prevents accidental hard-deletion of a channel while historical conversations exist; disconnect via `status = 'disconnected'` instead. |
| `conversations` | `customer_id` | `customers(id)` | `CASCADE` | Deleting a customer removes their conversations (e.g., GDPR/privacy erasure). |
| `conversations` | `assigned_to` | `users(id)` | `SET NULL` | Unassigns conversation back to queue if staff member leaves. |
| `messages` | `business_id` | `businesses(id)` | `CASCADE` | Tenant-owned messages purged with business. |
| `messages` | `conversation_id` | `conversations(id)` | `CASCADE` | Messages are strict sub-resources of a conversation. |
| `messages` | `sender_user_id` | `users(id)` | `SET NULL` | Retains historical message content while clearing deleted staff user reference. |
| `messages` | `ai_run_id` | `ai_runs(id)` | `SET NULL` | Preserves sent message even if telemetry/AI run logs are archived or purged. |
| `leads` | `business_id` | `businesses(id)` | `CASCADE` | Tenant-owned CRM data. |
| `leads` | `customer_id` | `customers(id)` | `CASCADE` | Lead cannot exist without its customer record. |
| `leads` | `conversation_id` | `conversations(id)` | `SET NULL` | Preserves sales lead even if source conversation is purged. |
| `leads` | `interested_product_id` | `products(id)` | `SET NULL` | Retains lead and `interest_text` if product is hard-deleted (products normally soft-delete). |
| `leads` | `assigned_to` | `users(id)` | `SET NULL` | Unassigns lead if staff member is deleted. |
| `products` | `business_id` | `businesses(id)` | `CASCADE` | Tenant-owned catalog. |
| `knowledge_documents` | `business_id` | `businesses(id)` | `CASCADE` | Tenant-owned KB. |
| `knowledge_chunks` | `business_id` | `businesses(id)` | `CASCADE` | Tenant-owned vector chunks. |
| `knowledge_chunks` | `document_id` | `knowledge_documents(id)` | `CASCADE` | Deleting/re-indexing a document automatically removes all its chunks. |
| `ai_settings` | `business_id` | `businesses(id)` | `CASCADE` | 1:1 settings belong solely to the business. |
| `ai_settings` | `paused_by` | `users(id)` | `SET NULL` | Retains pause state even if the pausing user is later removed. |
| `automation_rules` | `business_id` | `businesses(id)` | `CASCADE` | Tenant-owned rules. |
| `content_posts` | `business_id` | `businesses(id)` | `CASCADE` | Tenant-owned content. |
| `content_posts` | `created_by` | `users(id)` | `SET NULL` | Keeps content post intact if author account is deleted (`created_by` nullable). |
| `content_posts` | `approved_by` | `users(id)` | `SET NULL` | Retains approval timestamp/status if approver leaves. |
| `scheduled_posts` | `business_id` | `businesses(id)` | `CASCADE` | Tenant-owned publishing jobs. |
| `scheduled_posts` | `content_post_id` | `content_posts(id)` | `CASCADE` | Hard-deleting a post removes pending schedule entries. |
| `scheduled_posts` | `social_account_id` | `social_accounts(id)` | `CASCADE` | Removing a social account cancels/removes its channel schedules. |
| `subscriptions` | `business_id` | `businesses(id)` | `CASCADE` | Tenant-owned subscription record (normally businesses soft-delete so billing history remains). |
| `subscriptions` | `plan_id` | `subscription_plans(id)` | `RESTRICT` | Prevents deleting a plan while any subscription references it; deactivate via `is_active = false`. |
| `usage_records` | `business_id` | `businesses(id)` | `CASCADE` | Tenant-owned usage counters. |
| `audit_logs` | `business_id` | `businesses(id)` | `SET NULL` | Preserves immutable audit history even if a business is hard-purged (compliance). |
| `audit_logs` | `actor_user_id` | `users(id)` | `SET NULL` | Preserves audit trail with `actor_type` if the user account is deleted. |
| `webhook_events` | `business_id` | `businesses(id)` | `SET NULL` | Retains raw webhook event log if business is removed. |
| `ai_runs` | `business_id` | `businesses(id)` | `CASCADE` | Tenant-owned AI execution logs. |
| `ai_runs` | `conversation_id` | `conversations(id)` | `CASCADE` | AI runs tied to a conversation are purged alongside it. |
| `ai_runs` | `message_id` | `messages(id)` | `SET NULL` | Retains AI cost/token telemetry if the triggering message is deleted; declared `DEFERRABLE INITIALLY DEFERRED` if inserted alongside message updates. |

> **Circular FK Handling (`messages` ↔ `ai_runs`):**
> During inbound message processing + AI auto-reply:
> 1. Insert inbound `messages` row (`ai_run_id = NULL`).
> 2. Insert `ai_runs` row referencing `message_id = inbound_message.id`.
> 3. Insert outbound AI `messages` row referencing `ai_run_id = ai_run.id`.
> Because inbound and outbound are distinct rows in `messages`, there is no single-row cycle, and `ON DELETE SET NULL` on both directions prevents deletion deadlocks.

---

## 5. Soft Deletion

### 5.1 Tables Using Soft Deletion (`deleted_at TIMESTAMPTZ NULL`)

| Table | Why Soft Deletion Is Used | Interaction with Constraints & Related Data |
|---|---|---|
| `businesses` | Protects against accidental workspace deletion, preserves billing/subscription/audit correlation, and enables grace-period recovery. | Partial unique index `UNIQUE (slug) WHERE deleted_at IS NULL`. Active queries filter `deleted_at IS NULL`; RLS or repository base scope hides soft-deleted workspaces. |
| `users` | Preserves authorship, audit references, and billing identity while deactivating access and scrubbing/anonymizing PII after retention expiry. | Case-insensitive uniqueness `UNIQUE (email) WHERE deleted_at IS NULL` (if re-registration is allowed) or permanent anonymization on GDPR purge. |
| `products` | Products may be referenced by historical `leads.interested_product_id` and past AI conversation recommendations. | Partial unique index `UNIQUE (business_id, sku) WHERE sku IS NOT NULL AND deleted_at IS NULL`. Soft-deleted products are excluded from AI RAG context. |
| `leads` | Prevents accidental loss of sales pipeline history and conversion attribution. | Excluded from active CRM boards via `WHERE deleted_at IS NULL`. |
| `knowledge_documents` | Allows safe async cleanup of `knowledge_chunks` and object storage files, plus undo/audit visibility of removed training material. | Soft-deleting a document marks `deleted_at = now()` and triggers a background task to delete its `knowledge_chunks` (or excludes them via join/filter immediately). |
| `content_posts` | Preserves published post history, approval records, and AI generation telemetry even if removed from the active Content Studio list. | Pending `scheduled_posts` are explicitly cancelled in the same transaction when a `content_post` is soft-deleted. |

### 5.2 Tables Without Soft Deletion (and Why)

- **State-managed entities (`social_accounts`, `business_members`, `subscriptions`, `conversations`):** Lifecycle states (`disconnected`, `suspended`, `canceled`, `archived`) carry richer domain semantics than a binary `deleted_at`.
- **Immutable / Append-only / Event logs (`audit_logs`, `webhook_events`, `ai_runs`, `usage_records`):** Never soft-deleted; retained for compliance, idempotency, and billing reconciliation, with time-based retention/archival policies if needed.
- **Ephemeral / Dependent child rows (`refresh_tokens`, `knowledge_chunks`, `scheduled_posts`, `automation_rules`, `ai_settings`):** Either rotated/revoked (`revoked_at`), replaced cleanly on document re-chunking, cancelled via status (`cancelled`), or toggled via `is_active`.
- **Global catalog (`subscription_plans`):** Retired plans set `is_active = false` so existing `subscriptions` keep pointing to historical plan terms.

### 5.3 Repository Scoping Convention
All repositories inheriting from `BaseRepository` automatically append `.where(Model.deleted_at.is_(None))` on read queries for soft-deletable models unless `include_deleted=True` is explicitly requested by an admin/recovery workflow.

---

## 6. JSONB Schemas

All JSONB columns are validated at the application boundary using strict **Pydantic v2** schemas before persistence.

### 6.1 `businesses.business_hours`
Stores weekly operating schedule used by `ai_settings.business_hours_only` and inbox SLA calculations (evaluated in `businesses.timezone`).

```json
{
  "sunday":    { "is_open": true,  "open": "09:00", "close": "18:00" },
  "monday":    { "is_open": true,  "open": "09:00", "close": "18:00" },
  "tuesday":   { "is_open": true,  "open": "09:00", "close": "18:00" },
  "wednesday": { "is_open": true,  "open": "09:00", "close": "18:00" },
  "thursday":  { "is_open": true,  "open": "09:00", "close": "18:00" },
  "friday":    { "is_open": true,  "open": "09:00", "close": "18:00" },
  "saturday":  { "is_open": false, "open": null,    "close": null },
  "holidays":  ["2026-10-20", "2026-11-01"]
}
```
*(Note: Nepal businesses typically operate Sunday–Friday with Saturday closed.)*

### 6.2 `business_members.permissions`
Optional per-member overrides layered on top of default role permissions (`owner` / `staff`). Empty `{}` means inherit full role defaults.

```json
{
  "overrides": {
    "inbox.reply": true,
    "content.approve": false,
    "ai.manage_settings": false,
    "billing.manage": false
  },
  "restricted_social_account_ids": []
}
```

### 6.3 `social_accounts.capabilities` and `social_accounts.metadata`
- **`capabilities`**: Feature flags supported by the connected channel/API permissions.
  ```json
  {
    "can_dm": true,
    "can_reply_comments": true,
    "can_publish_feed": true,
    "can_publish_reels": false,
    "supports_templates": true
  }
  ```
- **`metadata`**: Platform-specific identifiers (e.g., Instagram Professional account linked to Facebook Page).
  ```json
  {
    "fb_page_id": "102938475610293",
    "ig_business_account_id": "17841400123456789",
    "follower_count": 4820,
    "token_type": "page_long_lived"
  }
  ```

### 6.4 `customers.communication_preferences`
```json
{
  "preferred_language": "ne",
  "opt_out_marketing": false,
  "opt_out_ai_auto_reply": false,
  "preferred_contact_channel": "instagram_dm"
}
```

### 6.5 `conversations.metadata`
```json
{
  "thread_type": "dm",
  "post_id": null,
  "tags": ["vip", "cod_inquiry"],
  "window_24h_expires_at": "2026-11-27T17:15:00Z",
  "escalation_reason": null
}
```

### 6.6 `messages.attachments`
JSONB array of normalized media/template attachment descriptors:
```json
[
  {
    "type": "image",
    "url": "https://cdn.socialpilot.local/media/uuid/photo.jpg",
    "platform_url": "https://scontent.xx.fbcdn.net/...",
    "mime_type": "image/jpeg",
    "size_bytes": 245120,
    "filename": "kurta-red.jpg"
  }
]
```

### 6.7 `products.attributes` and `products.image_urls`
- **`attributes`**: Flexible domain-specific product specs injected into AI RAG/context:
  ```json
  {
    "variants": [
      { "size": "M", "color": "Red", "stock": 8 },
      { "size": "L", "color": "Blue", "stock": 4 }
    ],
    "delivery_available": true,
    "delivery_charge_npr": 100,
    "warranty": "6 months"
  }
  ```
- **`image_urls`**: JSONB array of strings:
  ```json
  [
    "https://cdn.socialpilot.local/products/p1/front.jpg",
    "https://cdn.socialpilot.local/products/p1/side.jpg"
  ]
  ```

### 6.8 `knowledge_chunks.metadata`
```json
{
  "document_title": "Return & COD Policy 2026",
  "source_type": "upload",
  "page_number": 2,
  "section_heading": "Kathmandu Valley Delivery",
  "char_start": 1024,
  "char_end": 1840,
  "language": "en"
}
```

### 6.9 `ai_settings.language_preferences` and `ai_settings.escalation_rules`
- **`language_preferences`**:
  ```json
  {
    "primary": "en",
    "supported": ["en", "ne", "romanized_ne"],
    "match_customer_language": true,
    "fallback": "en"
  }
  ```
- **`escalation_rules`**:
  ```json
  {
    "escalate_on_intents": ["complaint", "refund_request", "human_agent_request"],
    "escalate_on_low_confidence": true,
    "escalate_keywords": ["manager", "fraud", "police", "complain"],
    "notify_roles": ["owner", "staff"],
    "pause_ai_on_escalation": true
  }
  ```

### 6.10 `automation_rules.conditions`
```json
{
  "platforms": ["facebook", "instagram"],
  "keywords_any": ["price", "kati ho", "cost", "rate"],
  "min_confidence": 0.70,
  "within_business_hours": null,
  "customer_tags_exclude": ["do_not_automate"]
}
```

### 6.11 `content_posts` JSONB Columns (`hashtags`, `media`, `target_platforms`, `generation_metadata`)
- **`hashtags`** (JSONB array): `["#KathmanduFashion", "#DashainSale", "#Nepal"]`
- **`target_platforms`** (JSONB array): `["facebook", "instagram"]`
- **`media`**:
  ```json
  {
    "items": [
      {
        "storage_key": "businesses/<uuid>/content/<uuid>.png",
        "mime_type": "image/png",
        "width": 1080,
        "height": 1080,
        "alt_text": "Festive collection display"
      }
    ]
  }
  ```
- **`generation_metadata`**:
  ```json
  {
    "model": "gpt-4o-mini",
    "prompt_tokens": 310,
    "completion_tokens": 185,
    "prompt_version": "content_v2",
    "variants_generated": 3
  }
  ```

### 6.12 `subscription_plans.entitlements`
Authoritative limit/feature map evaluated by `EntitlementService` (`-1` denotes unlimited):
```json
{
  "max_workspaces": 1,
  "max_staff": 3,
  "max_social_accounts": 4,
  "monthly_ai_messages": 2000,
  "monthly_content_generations": 50,
  "max_knowledge_documents": 25,
  "max_knowledge_storage_mb": 100,
  "features": {
    "auto_reply": true,
    "rag_knowledge_base": true,
    "lead_scoring": true,
    "content_approval_workflow": true,
    "analytics_export": false
  }
}
```

### 6.13 `audit_logs.metadata`
```json
{
  "before": { "role": "staff", "status": "active" },
  "after":  { "role": "owner", "status": "active" },
  "reason": "Ownership transfer approved",
  "request_id": "req_01J..."
}
```

### 6.14 `webhook_events.payload`
Raw JSON payload received from the external provider (`meta`, `esewa`, `khalti`, `stripe`) preserved verbatim for replayability and auditability.

### 6.15 `ai_runs.retrieved_sources` and `ai_runs.policy_decision`
- **`retrieved_sources`**:
  ```json
  [
    {
      "chunk_id": "uuid",
      "document_id": "uuid",
      "document_title": "Pricing FAQ",
      "similarity": 0.892
    }
  ]
  ```
- **`policy_decision`**:
  ```json
  {
    "allowed": true,
    "automation_mode": "auto",
    "confidence_passed": true,
    "within_24h_window": true,
    "auto_message_count": 2,
    "max_auto_messages": 5,
    "matched_rule_ids": ["uuid"],
    "blocked_reason": null
  }
  ```

---

## 7. RLS Policies

### 7.1 Architecture & Session Context

PostgreSQL Row-Level Security provides mandatory tenant isolation on **all business-owned tables**. The backend connects using a **non-superuser, non-`BYPASSRLS`** database role (`socialpilot_app`), while Alembic migrations run under a separate privileged owner/migration role (`socialpilot_migrator`).

At the start of every tenant-scoped request or background job transaction, the application sets transaction-local GUCs:

```sql
BEGIN;
SET LOCAL app.current_business_id = '550e8400-e29b-41d4-a716-446655440000';
-- Optional for platform-admin or internal webhook-routing lookups:
-- SET LOCAL app.bypass_rls = 'true';
```

Using `SET LOCAL` guarantees the context automatically clears when the transaction commits or rolls back, preventing connection-pool state leakage across requests in async SQLAlchemy / `asyncpg`.

### 7.2 Standard Tenant Isolation Policy (Business-Owned Tables)

Applied to all **16 strictly business-owned tables**:
`social_accounts`, `customers`, `conversations`, `messages`, `leads`, `products`, `knowledge_documents`, `knowledge_chunks`, `ai_settings`, `automation_rules`, `content_posts`, `scheduled_posts`, `subscriptions`, `usage_records`, `ai_runs`, and `business_members` (when scoped inside an active workspace).

```sql
ALTER TABLE conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE conversations FORCE ROW LEVEL SECURITY;

CREATE POLICY tenant_isolation_policy ON conversations
    USING (
        current_setting('app.bypass_rls', true) = 'true'
        OR business_id = NULLIF(current_setting('app.current_business_id', true), '')::uuid
    )
    WITH CHECK (
        current_setting('app.bypass_rls', true) = 'true'
        OR business_id = NULLIF(current_setting('app.current_business_id', true), '')::uuid
    );
```

**Why `NULLIF(..., '')::uuid`:**
- When `app.current_business_id` is unset (`NULL`) or empty (`''`), `NULLIF` evaluates to `NULL`.
- `business_id = NULL` evaluates to `UNKNOWN` (falsy), **failing closed** with zero rows returned and `INSERT`/`UPDATE` rejected unless `app.bypass_rls = 'true'` is explicitly set inside a privileged platform operation.

### 7.3 Special Cases

#### A. Dual-Scope Tables (`audit_logs`, `webhook_events`)
These tables have a **nullable** `business_id` (to hold platform-level events or unattributed webhooks before tenant resolution):

```sql
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs FORCE ROW LEVEL SECURITY;

-- Tenants can read only their own audit logs; platform admins bypass RLS.
CREATE POLICY audit_logs_select_policy ON audit_logs
    FOR SELECT
    USING (
        current_setting('app.bypass_rls', true) = 'true'
        OR (
            business_id IS NOT NULL
            AND business_id = NULLIF(current_setting('app.current_business_id', true), '')::uuid
        )
    );

-- Inserts allowed for current tenant or system bypass.
CREATE POLICY audit_logs_insert_policy ON audit_logs
    FOR INSERT
    WITH CHECK (
        current_setting('app.bypass_rls', true) = 'true'
        OR business_id = NULLIF(current_setting('app.current_business_id', true), '')::uuid
    );
```

#### B. Append-Only Enforcement on `audit_logs`
In addition to omitting `UPDATE`/`DELETE` RLS policies (which blocks those operations by default under RLS), `audit_logs` enforces immutability at the role and trigger levels:
```sql
REVOKE UPDATE, DELETE, TRUNCATE ON audit_logs FROM socialpilot_app;

CREATE OR REPLACE FUNCTION prevent_audit_log_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'audit_logs is append-only and cannot be modified or deleted';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_audit_logs_immutable
    BEFORE UPDATE OR DELETE ON audit_logs
    FOR EACH ROW EXECUTE FUNCTION prevent_audit_log_mutation();
```

#### C. Cross-Tenant Auth & Membership Resolution (`users`, `refresh_tokens`, `businesses`, `business_members`, `subscription_plans`)
- `users`, `refresh_tokens`, and `subscription_plans` are **global/platform tables** without RLS.
- `businesses` and `business_members` require pre-tenant queries during login / workspace switching ("List my businesses"). Two clean patterns work together:
  1. `businesses` / `business_members` either run membership discovery under an explicit `SET LOCAL app.current_user_id = '<user_uuid>'` RLS policy (`user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid`) or under scoped `TenantContext.platform_scope()` for auth/workspace-switch endpoints only.
  2. Once a business workspace is selected, `app.current_business_id` is set and all downstream queries are strictly isolated.

### 7.4 Reusable Migration Helper Macro
To ensure zero drift across Alembic migrations, a PostgreSQL helper function applies standard RLS consistently to any business-owned table:

```sql
CREATE OR REPLACE FUNCTION enable_tenant_rls(target_table regclass)
RETURNS void AS $$
BEGIN
    EXECUTE format('ALTER TABLE %s ENABLE ROW LEVEL SECURITY;', target_table);
    EXECUTE format('ALTER TABLE %s FORCE ROW LEVEL SECURITY;', target_table);
    EXECUTE format($p$
        CREATE POLICY tenant_isolation_policy ON %s
        USING (
            current_setting('app.bypass_rls', true) = 'true'
            OR business_id = NULLIF(current_setting('app.current_business_id', true), '')::uuid
        )
        WITH CHECK (
            current_setting('app.bypass_rls', true) = 'true'
            OR business_id = NULLIF(current_setting('app.current_business_id', true), '')::uuid
        );
    $p$, target_table);
END;
$$ LANGUAGE plpgsql;
```

### 7.5 Verification Requirements (Milestone 2 Test Gate)
- **Fail-closed test:** Executing `SELECT * FROM conversations` with `app.current_business_id` unset returns `0` rows (verified using non-superuser `socialpilot_app` role).
- **Cross-tenant read test:** Setting `app.current_business_id = Business A` never returns rows belonging to `Business B`.
- **Cross-tenant write test:** Attempting `INSERT` or `UPDATE` with `business_id = Business B` while `app.current_business_id = Business A` raises a PostgreSQL `insufficient_privilege` RLS violation (`42501`).
- **Immutability test:** Attempting `UPDATE` or `DELETE` on `audit_logs` raises an exception.
