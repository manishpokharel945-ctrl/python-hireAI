# Implementation Checklist

> This document tracks progress across all 7 milestones. Updated after each milestone completion.

## Milestone 1: Foundation and Authentication (Part 1)
- [x] Monorepo scaffolding per section 11
- [x] Docker Compose: frontend, backend, postgres (pgvector), redis, celery-worker, celery-beat
- [x] Health checks on all services
- [x] One command startup (`docker compose up`)
- [x] Backend: FastAPI app with Pydantic settings
- [x] Structured JSON logging with request IDs
- [x] Error-handling middleware (`{ error: { code, message, details, request_id } }`)
- [x] `/health` and `/ready` endpoints
- [x] Alembic configured with initial migration
- [x] Auth: register endpoint
- [x] Auth: login endpoint (with brute-force lockout)
- [x] Auth: refresh with rotation, CSRF double-submit cookie, and family-based reuse detection
- [x] Auth: logout and logout-all
- [x] Auth: get current user (`/me`)
- [x] Auth: change password
- [x] Auth: forgot password flow (console/file email backend)
- [x] Auth: reset password flow
- [x] Auth: email verification flow
- [x] Frontend: Vite + TypeScript app
- [x] Tailwind configured with design tokens (deep navy, Inter + Noto Sans Devanagari)
- [x] Full component library (all 28 Section 10 components) + `/dev/design-system`
- [x] Auth pages: landing, register, login, forgot password, reset password, verify email
- [x] Auth context with silent refresh & in-memory access token
- [x] Typed API client with interceptor & CSRF header
- [x] Protected routes & permission route guards
- [x] App layout shell with collapsible sidebar (12 nav items) and mobile navigation
- [x] Tests written: password hashing, JWT/CSRF logic, BaseRepository isolation, auth endpoint success & failure paths

## Milestone 2: Business Workspaces and Permissions (Part 1)
- [x] All tables from section 8 as migrations (`0001_initial.py`)
- [x] RLS policies on business-owned tables + `set_config` transaction binding
- [x] Tenant-context mechanism (`TenantContext`, `BaseRepository`)
- [x] Create business endpoint
- [x] List my businesses endpoint
- [x] Get and update business endpoints (with path/header mismatch protection)
- [x] Switch active business endpoint (`POST /businesses/{id}/switch`)
- [x] Invite staff endpoint (supporting unregistered emails with nullable `user_id`)
- [x] Accept invitation endpoint (authenticated & new-user registration)
- [x] List members endpoint
- [x] Change member role and permissions endpoints
- [x] Suspend/remove member endpoint
- [x] Soft-delete business (owner only)
- [x] Business profile UI: create (with Stepper), edit, business hours, category selection, danger-zone confirmation
- [x] Business switcher in header
- [x] Team Management screen: list, search, paginate, invite, change role, customize permissions drawer, remove
- [x] RBAC: permission matrix doc (`docs/RBAC.md`)
- [x] `require_permission` dependency
- [x] Frontend permission hook (`usePermission`)
- [x] Seed three subscription plans (`app/seeds.py`)
- [x] Create 14-day trial subscription on business creation
- [x] `EntitlementService` with `max_staff` and `max_workspaces` checks
- [x] `PaymentProvider` abstract interface (`UnconfiguredPaymentProvider`)
- [x] Audit logging for all security & business actions
- [x] Tests written: tenant isolation, PostgreSQL RLS integration test, RBAC permission tests, entitlement limit tests, invite flow tests

## Milestone 3: Social Integrations, Webhooks, Unified Inbox (Part 2)
- [x] Social platform OAuth abstraction (`SocialPlatformAdapter`, `PlatformCapabilities`, registry)
- [x] Facebook Pages integration (`MetaFacebookAdapter`)
- [x] Instagram Professional integration (`MetaInstagramAdapter`)
- [x] Coming-soon adapter stubs (WhatsApp, TikTok, LinkedIn) & dev-only `MockAdapter`
- [x] Social account connection/disconnection/check/reconnect UI + Meta callback account selection
- [x] Token encryption, key rotation (`TOKEN_ENCRYPTION_PREVIOUS_KEYS`), log redaction filter, daily health beat task
- [x] Webhook receiver with HMAC-SHA256 signature verification, Data Deletion & Deauthorize callbacks
- [x] Idempotent webhook event processing pipeline (echoes, delivery/read receipts, out-of-order safety)
- [x] Message ingestion + `inbound_message_stored` domain event hook
- [x] Unified inbox: three-panel conversation list, thread, customer sidebar (responsive mobile/tablet/desktop)
- [x] Unified inbox: outbound reply flow with 24h messaging window enforcement & idempotency key
- [x] Conversation assignment & status state machine (`new`, `open`, `ai_handling`, `waiting_for_customer`, `waiting_for_staff`, `resolved`)
- [x] Real-time updates via authenticated SSE (`/api/v1/sse/ticket`, `/api/v1/sse/events`) + Redis Pub/Sub
- [x] Customer auto-creation & `pg_trgm` Nepali/English search
- [x] Tests written: OAuth, token rotation/redaction, webhook deduplication, out-of-order, window, RBAC/isolation, frontend component & mock E2E tests

## Milestone 4: AI Engine and Knowledge Base (Part 3)
- [x] LLM provider abstraction
- [x] Embedding generation pipeline
- [x] Knowledge document upload and processing
- [x] Chunk extraction and embedding storage
- [x] RAG retrieval for conversations
- [x] Intent detection
- [x] AI reply generation with business context
- [x] Confidence scoring and policy engine
- [x] Automation rules engine
- [x] AI settings UI
- [x] Knowledge base management UI
- [x] AI run logging and audit trail

## Milestone 5: Content Studio and Calendar (Part 3)
- [x] Content post creation (manual)
- [x] AI content generation
- [x] Content approval workflow
- [x] Post scheduling
- [x] Publishing pipeline
- [x] Content calendar view
- [x] Product management (for AI context)
- [x] Content Studio UI
- [x] Content Calendar UI

## Milestone 6: CRM and Analytics (Part 4)
- [x] Customer profiles and history
- [x] Lead management
- [x] Lead scoring (AI-suggested)
- [x] Analytics data collection
- [x] Analytics dashboard
- [x] Conversation analytics
- [x] AI performance analytics
- [x] Content analytics
- [ ] Response time tracking (implementation pending final verification)
- [x] Customer/Leads UI
- [x] Analytics UI

## Milestone 7: Billing, Onboarding, Polish (Part 4)
- [x] Payment provider interface remains honest and unconfigured until credentials are supplied
- [x] Subscription and cancellation status APIs
- [x] Usage tracking and warnings
- [x] Billing UI
- [x] Server-persisted onboarding progress
- [x] Landing page and public plan API
- [ ] Real email notification provider configuration
- [x] Final automated testing and QA
- [x] Deployment configuration documentation
- [x] Documentation finalization

---

## Current Status
**Active Milestone**: Milestones 6–7 — Implementation and automated verification complete
