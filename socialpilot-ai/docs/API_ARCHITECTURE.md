# SocialPilot AI — API Architecture

This document defines the REST API conventions, authentication and token lifecycle flows, pagination contracts, rate limiting rules, complete endpoint catalog across all modules, and standardized error codes for SocialPilot AI.

---

## 1. API Conventions

### Base URL & Versioning
- **API Prefix**: `/api/v1` for all versioned application endpoints.
- **Root System Probes**: `/health` and `/ready` are exposed at the application root (outside `/api/v1`) for container and load-balancer health checks.
- **Transport**: HTTPS in staging/production (HTTP/2 recommended for Server-Sent Events).

### Content Types & Serialization
- **Default Format**: `application/json; charset=utf-8` for all request and response bodies.
- **File Uploads**: `multipart/form-data` for endpoints accepting binary files (e.g., `POST /api/v1/knowledge/documents`, media uploads).
- **Streaming**: `text/event-stream` for `GET /api/v1/sse/events`.
- **Identifiers**: UUID v4 strings (`"550e8400-e29b-41d4-a716-446655440000"`).
- **Timestamps**: ISO 8601 UTC format (`"2026-11-26T17:15:00Z"`).
- **Field Naming**: `snake_case` across all JSON request/response payloads and query parameters.

### Standard Request Headers

| Header | Required | Description |
|---|---|---|
| `Authorization` | Conditional | `Bearer <access_token>` JWT for all authenticated endpoints. |
| `X-Business-ID` | Conditional | UUID of the active business workspace for business-scoped endpoints. Must never be supplied in the request body for tenant scoping. |
| `Content-Type` | Conditional | `application/json` for JSON bodies; `multipart/form-data` for file uploads. |
| `X-CSRF-Token` | Conditional | Double-submit CSRF token required on cookie-authenticated endpoints (`POST /api/v1/auth/refresh`, `POST /api/v1/auth/logout`). |
| `X-Request-ID` | Optional | Client-supplied correlation UUID; if omitted, the server generates one. |
| `Last-Event-ID` | Optional | Used by SSE clients on reconnect to resume missed events. |

### Standard Response Headers
- `X-Request-ID`: Correlation UUID echoed or generated for every request.
- `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`: Rate-limit state on rate-limited endpoints.
- Security headers applied globally: `Strict-Transport-Security`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Content-Security-Policy`.

### Standard Error Format
All `4xx` and `5xx` error responses follow a uniform envelope:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Human-readable description of the error.",
    "details": {
      "field": "email",
      "reason": "value is not a valid email address"
    },
    "request_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d"
  }
}
```

- `code` (`string`): Machine-readable error code (see [Section 6](#6-error-codes)).
- `message` (`string`): Safe, user-presentable explanation without internal stack traces.
- `details` (`object`): Optional structured metadata (e.g., field validation errors, limit metadata, retry hints). Defaults to `{}`.
- `request_id` (`uuid`): Correlation ID matching structured server logs.

### HTTP Status Code Conventions
- `200 OK`: Successful read, update (`PATCH`), or action (`POST` non-creation action).
- `201 Created`: Resource successfully created.
- `202 Accepted`: Asynchronous background job accepted for processing.
- `204 No Content`: Successful deletion or state action returning no body.
- `400 Bad Request`: Malformed request syntax, missing required header (e.g., `X-Business-ID`), or invalid state.
- `401 Unauthorized`: Missing, invalid, expired, or reused authentication credentials.
- `403 Forbidden`: Authenticated user lacks required permission, business membership, or plan entitlement.
- `404 Not Found`: Target resource or business does not exist (or is invisible to the tenant).
- `409 Conflict`: Uniqueness collision (e.g., duplicate email) or conflicting resource state.
- `422 Unprocessable Entity`: Pydantic schema validation failure or domain rule violation.
- `429 Too Many Requests`: Rate limit exceeded.
- `500 Internal Server Error`: Unexpected unhandled server failure.
- `503 Service Unavailable`: Dependency outage or unconfigured external provider (e.g., `PAYMENT_NOT_CONFIGURED`).

---

## 2. Authentication Flow

SocialPilot AI uses short-lived **JWT access tokens** paired with rotating **opaque refresh tokens** stored in `HttpOnly` cookies.

### Token & Storage Design
- **Access Token (JWT)**:
  - Signed with asymmetric or strong HMAC secret (`HS256` / `RS256`).
  - Short **15-minute expiry** (`exp`).
  - Claims: `sub` (`user_id`), `role` (platform role if applicable), `type: "access"`, `jti`, `iat`, `exp`.
  - Returned in the JSON response body (`access_token`) and held **in-memory only** by the React SPA (never stored in `localStorage` or `sessionStorage`).
- **Refresh Token (Opaque)**:
  - Cryptographically random opaque string.
  - Stored **hashed** in PostgreSQL (`refresh_tokens`) along with `family_id`, `user_id`, `expires_at`, `revoked_at`, and `replaced_by_id`.
  - Delivered via cookie: `HttpOnly; Secure; SameSite=Lax; Path=/api/v1/auth` (with `Secure` enforced in HTTPS environments).
  - Protected against CSRF on cookie-reading endpoints using a double-submit CSRF cookie (`csrf_token` readable by JS, echoed in `X-CSRF-Token`).

### Lifecycle Sequence

```mermaid
sequenceDiagram
    autonumber
    participant Client as React SPA
    participant API as FastAPI Auth API
    participant DB as PostgreSQL

    Client->>API: POST /api/v1/auth/login (email, password)
    API->>DB: Verify Argon2id hash & create token family
    API-->>Client: 200 OK { access_token, token_type, expires_in, user } + Set-Cookie(refresh_token, HttpOnly)

    Note over Client,API: Access token expires after 15 minutes
    Client->>API: POST /api/v1/auth/refresh (Cookie: refresh_token + X-CSRF-Token)
    API->>DB: Lookup hashed refresh_token
    alt Token is valid & unused
        API->>DB: Mark current token revoked, issue child token in same family_id
        API-->>Client: 200 OK { access_token, expires_in } + Set-Cookie(new refresh_token)
    else Token was already rotated/revoked (REUSE DETECTED)
        API->>DB: Revoke ENTIRE token family (all tokens sharing family_id)
        API-->>Client: 401 Unauthorized { code: "AUTH_REFRESH_REUSE" } + Clear-Cookie
    end
```

### Detailed Endpoints & Flows

1. **Registration — `POST /api/v1/auth/register`**
   - Validates `email`, `password` (strength rules), and `full_name`.
   - Hashes password with `Argon2id`.
   - Creates the user record (`is_verified = false`), generates a single-use email verification token (stored hashed with TTL), and dispatches a verification email via the email backend (console/file in development, SMTP in production).
   - Returns `201 Created` with user summary (does not bypass email verification if verification is enforced).

2. **Login — `POST /api/v1/auth/login`**
   - Rate-limited (`5 req/min` per IP) plus progressive account/IP lockout on repeated failed attempts.
   - Verifies email + `Argon2id` password hash.
   - Creates a new refresh token `family_id` and stores the hashed initial refresh token.
   - Returns `200 OK` with `{ "access_token": "...", "token_type": "bearer", "expires_in": 900, "user": { ... } }` and sets the `HttpOnly` `refresh_token` cookie (plus CSRF cookie).

3. **Refresh — `POST /api/v1/auth/refresh`**
   - Reads `refresh_token` from the `HttpOnly` cookie and validates `X-CSRF-Token`.
   - Looks up the hashed token in PostgreSQL:
     - **Valid & active**: Marks the presented token as used/revoked, inserts a newly generated refresh token in the **same `family_id`**, links `replaced_by_id`, issues a fresh 15-minute `access_token`, and sets the new `refresh_token` cookie.
     - **Expired**: Returns `401 AUTH_TOKEN_EXPIRED` and clears the cookie.
     - **Already revoked / previously rotated (Reuse Detection)**: Immediately revokes **all** active tokens belonging to that `family_id`, logs a security audit event, clears the cookie, and returns `401 AUTH_REFRESH_REUSE`. This mitigates stolen refresh token replay.

4. **Logout — `POST /api/v1/auth/logout`**
   - Reads the `refresh_token` cookie (and validates `X-CSRF-Token`), revokes the current refresh token (or its token family), and clears the `refresh_token` cookie.
   - Returns `204 No Content` (or `200 OK`).

5. **Logout All — `POST /api/v1/auth/logout-all`**
   - Requires valid `Bearer` access token.
   - Revokes **all** active refresh token families belonging to the authenticated `user_id`, forcing re-authentication across all devices/sessions, and clears the current `refresh_token` cookie.
   - Returns `204 No Content`.

6. **Current User — `GET /api/v1/auth/me`**
   - Requires valid `Bearer` access token.
   - Returns the authenticated user's profile, verification status, platform role (if `platform_admin`), and summary of active business memberships.

7. **Change Password — `POST /api/v1/auth/change-password`**
   - Requires valid `Bearer` access token.
   - Accepts `current_password` and `new_password`.
   - Verifies `current_password`, hashes `new_password` with `Argon2id`, updates the user record, and revokes existing refresh token families (optionally keeping or rotating the current session) so compromised sessions are invalidated.

8. **Forgot Password — `POST /api/v1/auth/forgot-password`**
   - Rate-limited (`5 req/min` per IP).
   - Accepts `{ "email": "..." }`.
   - If the account exists, creates a time-limited single-use password reset token (stored hashed) and sends a reset email.
   - Always returns `200 OK` with a generic confirmation message regardless of whether the email exists, preventing account enumeration.

9. **Reset Password — `POST /api/v1/auth/reset-password`**
   - Accepts `{ "token": "...", "new_password": "..." }`.
   - Validates the reset token hash and expiration, updates the user's password with `Argon2id`, marks the reset token as consumed, and revokes all active refresh tokens for the user.

10. **Verify Email — `POST /api/v1/auth/verify-email`**
    - Accepts `{ "token": "..." }`.
    - Validates the verification token hash and expiration, sets `is_verified = true` (`verified_at = now()`), and invalidates the token.

---

## 3. Pagination

SocialPilot AI uses two distinct pagination strategies depending on data volume, mutability, and UX requirements.

### Cursor-Based Pagination
Used for high-volume, append-heavy, or real-time streams where offset drift would skip or duplicate items:
- **Collections**: `messages`, `conversations`, `audit logs`, `webhook events` (and `ai/runs`, `platform/errors`).
- **Query Parameters**:
  - `cursor` (`string`, optional): Opaque base64-encoded cursor token (typically encoding `(created_at, id)` or sort key). Omit on the first page.
  - `limit` (`integer`, optional): Number of items to return. Default `20`, minimum `1`, maximum `100`.
- **Response Envelope**:
  ```json
  {
    "items": [],
    "next_cursor": "eyJjcmVhdGVkX2F0IjoiMjAyNi0xMS0yNlQxNzowMDowMFoiLCJpZCI6IjU1MGU4NDAwLi4uIn0=",
    "has_more": true
  }
  ```
  - `next_cursor` is `null` when `has_more` is `false`.

### Offset-Based Pagination
Used for bounded administrative, catalog, and management lists where total counts and page jumping are expected:
- **Collections**: `businesses`, `members`, `plans`, `products` (as well as `customers`, `leads`, `content/posts`, `knowledge/documents`, `platform/users`, `platform/businesses`, `platform/subscriptions`).
- **Query Parameters**:
  - `page` (`integer`, optional): 1-indexed page number. Default `1`, minimum `1`.
  - `page_size` (`integer`, optional): Items per page. Default `20`, minimum `1`, maximum `100`.
- **Response Envelope**:
  ```json
  {
    "items": [],
    "total": 84,
    "page": 1,
    "page_size": 20,
    "total_pages": 5
  }
  ```
  - `total_pages` is `ceil(total / page_size)` (`0` when `total` is `0`).

---

## 4. Rate Limiting

Rate limiting is enforced via **Redis-backed sliding-window / token-bucket counters** in FastAPI middleware and route dependencies.

### Limit Tiers

| Scope | Limit | Key | Applies To |
|---|---|---|---|
| **Global** | `100 req/min` | Client IP | All unauthenticated / baseline API requests |
| **Authenticated** | `300 req/min` | `user_id` | All authenticated API requests (subject to stricter route overrides below) |
| **Auth Endpoints** | `5 req/min` | Client IP | `POST /api/v1/auth/login`, `POST /api/v1/auth/register`, `POST /api/v1/auth/forgot-password` |
| **AI Endpoints** | Subscription plan limits | `business_id` | AI generation (`POST /api/v1/content/generate`), AI auto-replies, knowledge reprocessing, plus burst protection |

### Response Headers
Every rate-limited response includes:
- `X-RateLimit-Limit`: Maximum requests allowed in the current window.
- `X-RateLimit-Remaining`: Remaining requests in the current window (`0` when exhausted).
- `X-RateLimit-Reset`: Unix epoch timestamp (seconds) when the current window resets.

When a client exceeds a limit, the API returns **`429 Too Many Requests`** with `Retry-After` (seconds) and error code `RATE_LIMITED` (or `403` / `402` `ENTITLEMENT_EXCEEDED` when a monthly subscription AI quota is exhausted rather than a per-minute rate window).

---

## 5. Complete Endpoint List

> **Legend**:
> - **Auth**: `Public` (no JWT), `JWT` (Bearer access token), `JWT + X-Business-ID` (Bearer token + active business header), `Cookie` (HttpOnly refresh cookie), `Signature` (provider webhook HMAC/token).
> - **Permission**: Exact permission string enforced via `require_permission(...)` as defined in [RBAC.md](file:///c:/Users/LOQ/OneDrive/Desktop/social/socialpilot-ai/docs/RBAC.md).

---

### Auth Module (Part 1)

| Method | Path | Auth | Summary |
|---|---|---|---|
| `POST` | `/api/v1/auth/register` | Public | Register a new user account and dispatch verification email (`5 req/min` per IP). |
| `POST` | `/api/v1/auth/login` | Public | Authenticate credentials; returns `access_token` in body and sets `refresh_token` `HttpOnly` cookie (`5 req/min` per IP). |
| `POST` | `/api/v1/auth/refresh` | Cookie + CSRF | Rotate `refresh_token` cookie, detect token-family reuse, and issue a new `access_token`. |
| `POST` | `/api/v1/auth/logout` | Cookie + CSRF | Revoke the current `refresh_token` and clear auth cookies. |
| `POST` | `/api/v1/auth/logout-all` | JWT | Revoke all active `refresh_token` families for the authenticated user. |
| `GET` | `/api/v1/auth/me` | JWT | Return current authenticated user profile, verification state, and business memberships. |
| `POST` | `/api/v1/auth/change-password` | JWT | Verify current password, set new `Argon2id` password hash, and revoke prior refresh tokens. |
| `POST` | `/api/v1/auth/forgot-password` | Public | Initiate password reset flow by sending reset token email; uniform response (`5 req/min` per IP). |
| `POST` | `/api/v1/auth/reset-password` | Public | Validate reset token, update password, and revoke active refresh tokens. |
| `POST` | `/api/v1/auth/verify-email` | Public | Validate email verification token and mark user email as verified. |

---

### Business Module (Part 1)

*Note: Business endpoints operate across a user's businesses or target `{id}` directly, so they require `JWT` and verify `business_members` membership for `{id}` rather than requiring `X-Business-ID`.*

| Method | Path | Auth | Permission | Pagination | Summary |
|---|---|---|---|---|---|
| `POST` | `/api/v1/businesses` | JWT | Authenticated user (enforces `max_workspaces` entitlement) | — | Create a new business workspace, assign creator as `owner`, and provision trial subscription. |
| `GET` | `/api/v1/businesses` | JWT | Authenticated user | Offset (`page`, `page_size`) | List businesses where the current user holds an active membership. |
| `GET` | `/api/v1/businesses/{id}` | JWT | `business.view` (on `{id}`) | — | Get business profile, category, brand voice, and settings for `{id}`. |
| `PATCH` | `/api/v1/businesses/{id}` | JWT | `business.edit` (on `{id}`) | — | Update business profile, category, timezone, or brand settings. |
| `DELETE` | `/api/v1/businesses/{id}` | JWT | `business.delete` (owner only on `{id}`) | — | Soft-delete business workspace (`deleted_at`) and revoke associated operational jobs. |
| `POST` | `/api/v1/businesses/{id}/switch` | JWT | Active member of `{id}` | — | Set `{id}` as the user's active business workspace and return updated active context/permissions. |

---

### Team Module (requires `X-Business-ID`) (Part 1)

| Method | Path | Auth | Permission | Pagination | Summary |
|---|---|---|---|---|---|
| `GET` | `/api/v1/team/members` | JWT + `X-Business-ID` | `team.view` | Offset (`page`, `page_size`) | List active/suspended members, roles, and effective permissions for the active business. |
| `POST` | `/api/v1/team/invite` | JWT + `X-Business-ID` | `team.manage` (enforces `max_staff` entitlement) | — | Create a staff invitation token and send an invitation email. |
| `POST` | `/api/v1/team/invitations/{token}/accept` | JWT | Authenticated invited user | — | Accept a pending team invitation via `{token}` and activate membership in the target business (`X-Business-ID` not required prior to joining). |
| `PATCH` | `/api/v1/team/members/{id}` | JWT + `X-Business-ID` | `team.manage` | — | Update member role or active/suspended status (cannot demote sole owner). |
| `PATCH` | `/api/v1/team/members/{id}/permissions` | JWT + `X-Business-ID` | `team.manage_permissions` | — | Update `permissions` JSONB (`granted` / `revoked`) for a `staff` member. |
| `DELETE` | `/api/v1/team/members/{id}` | JWT + `X-Business-ID` | `team.manage` | — | Remove a member from the active business workspace. |

---

### Social Integrations & Accounts Module (requires `X-Business-ID`) — Part 2

| Method | Path | Auth | Permission | Summary |
|---|---|---|---|---|
| `GET` | `/api/v1/social-accounts` | JWT + `X-Business-ID` | `accounts.view` | List connected social accounts, capabilities, missing scopes, and platform catalog. Never exposes tokens. |
| `POST` | `/api/v1/integrations/meta/connect` | JWT + `X-Business-ID` | `accounts.connect` | Generate single-use OAuth `state` and return Meta authorization URL. |
| `GET` | `/api/v1/integrations/meta/callback` | JWT + `X-Business-ID` | `accounts.connect` | Validate `state`, exchange code for long-lived token, return Pages & linked IG accounts behind `selection_token`. |
| `POST` | `/api/v1/integrations/meta/accounts/select` | JWT + `X-Business-ID` | `accounts.connect` | Connect selected Pages/IG accounts, encrypt tokens, enforce cross-business uniqueness, subscribe webhooks. |
| `POST` | `/api/v1/social-accounts/{id}/check` | JWT + `X-Business-ID` | `accounts.view` | Run live connection and scope health check. |
| `POST` | `/api/v1/social-accounts/{id}/reconnect` | JWT + `X-Business-ID` | `accounts.connect` | Initiate Meta OAuth reconnection flow. |
| `DELETE` | `/api/v1/social-accounts/{id}` | JWT + `X-Business-ID` | `accounts.connect` | Unsubscribe webhooks, wipe tokens, mark `disconnected`, retain conversations. |
| `POST` | `/api/v1/integrations/mock/connect` | JWT + `X-Business-ID` | `accounts.connect` | Dev/test-only MockAdapter account connection (disabled in production). |
| `POST` | `/api/v1/integrations/mock/simulate-inbound` | JWT + `X-Business-ID` | `accounts.view` | Dev/test-only simulated inbound customer message injection. |

### Webhooks Module — Part 2

| Method | Path | Auth | Summary |
|---|---|---|---|
| `GET` | `/api/v1/webhooks/meta` | Verify Token | Meta webhook verification handshake (`hub.mode`, `hub.verify_token`, `hub.challenge`). |
| `POST` | `/api/v1/webhooks/meta` | `X-Hub-Signature-256` | Verify HMAC-SHA256 signature, persist `webhook_events` idempotently, enqueue Celery processing. |
| `POST` | `/api/v1/webhooks/meta/data-deletion` | `signed_request` | Meta User Data Deletion callback returning confirmation code and status URL. |
| `GET` | `/api/v1/webhooks/meta/data-deletion/status` | Public (`code`) | Query status of a Meta data deletion request. |
| `POST` | `/api/v1/webhooks/meta/deauthorize` | `signed_request` | Meta deauthorization callback. |

---

### Unified Inbox Module (requires `X-Business-ID`) — Part 2

*Data Scope*: Members with `inbox.view_all` see all business conversations; members with only `inbox.view_assigned` see only conversations assigned to them (enforced at the repository layer and SSE stream).

| Method | Path | Auth | Permission | Pagination | Summary |
|---|---|---|---|---|---|
| `GET` | `/api/v1/conversations` | JWT + `X-Business-ID` | `inbox.view_all` or `inbox.view_assigned` | Cursor (`cursor`, `limit`) | List conversations with status, platform, account, assignee, unread, date range, and EN/Nepali `q` search. |
| `GET` | `/api/v1/conversations/unread-count` | JWT + `X-Business-ID` | `inbox.view_all` or `inbox.view_assigned` | — | Return total unread count scoped to the user's inbox visibility. |
| `GET` | `/api/v1/conversations/{id}` | JWT + `X-Business-ID` | `inbox.view_all` or `inbox.view_assigned` | — | Fetch single conversation metadata, customer profile, 24h messaging window, and capabilities. |
| `GET` | `/api/v1/conversations/{id}/messages` | JWT + `X-Business-ID` | `inbox.view_all` or `inbox.view_assigned` | Cursor (`cursor`, `limit`) | List messages newest-first for upward scroll. |
| `POST` | `/api/v1/conversations/{id}/messages` | JWT + `X-Business-ID` | `inbox.reply` | — | Queue outbound staff reply with `client_idempotency_key` and 24h window enforcement; dispatches Celery send task. |
| `POST` | `/api/v1/conversations/{id}/assign` | JWT + `X-Business-ID` | `inbox.assign` | — | Assign or unassign conversation `{id}` (`assignee_id`). |
| `PATCH` | `/api/v1/conversations/{id}/status` | JWT + `X-Business-ID` | `inbox.manage` | — | Transition conversation status via enforced state machine. |
| `POST` | `/api/v1/conversations/{id}/read` | JWT + `X-Business-ID` | `inbox.view_all` or `inbox.view_assigned` | — | Reset unread count to 0. |
| `POST` | `/api/v1/conversations/{id}/notes` | JWT + `X-Business-ID` | `inbox.reply` or `customers.edit` | — | Update customer notes from the inbox right panel. |
| `POST` | `/api/v1/sse/ticket` | JWT + `X-Business-ID` | `inbox.view_all` or `inbox.view_assigned` or `accounts.view` | — | Issue short-lived single-use SSE stream ticket. |
| `GET` | `/api/v1/sse/events` | `ticket` query param | Bound to ticket permissions | — | Stream realtime SSE events (`message.created`, `message.status_updated`, `conversation.updated`, `conversation.assigned`, `account.status_changed`). |

---

### AI Module (requires `X-Business-ID`) — Part 3

| Method | Path | Auth | Permission | Pagination | Summary |
|---|---|---|---|---|---|
| `GET` | `/api/v1/ai/settings` | JWT + `X-Business-ID` | `ai.view` | — | Get business AI configuration (enabled state, confidence threshold, tone/language preferences, handoff rules). |
| `PATCH` | `/api/v1/ai/settings` | JWT + `X-Business-ID` | `ai.configure` | — | Update business AI configuration and policy guardrails. |
| `POST` | `/api/v1/ai/pause` | JWT + `X-Business-ID` | `ai.pause` | — | Pause automated AI replies across the active business workspace. |
| `POST` | `/api/v1/ai/resume` | JWT + `X-Business-ID` | `ai.pause` | — | Resume automated AI replies for the active business workspace. |
| `GET` | `/api/v1/ai/runs` | JWT + `X-Business-ID` | `ai.view` | Cursor (`cursor`, `limit`) | List AI execution audit logs (intent, confidence, retrieved sources, token usage, policy decision). |
| `GET` | `/api/v1/ai/runs/{id}` | JWT + `X-Business-ID` | `ai.view` | — | Get detailed trace for a single AI run (`id`), including prompt/policy evaluation metadata. |
| `POST` | `/api/v1/ai/automation-rules` | JWT + `X-Business-ID` | `ai.manage_rules` | — | Create a trigger-condition-action automation rule (e.g., keyword/intent routing, auto-tag, auto-reply). |
| `GET` | `/api/v1/ai/automation-rules` | JWT + `X-Business-ID` | `ai.view` | Offset (`page`, `page_size`) | List configured automation rules for the business. |
| `PATCH` | `/api/v1/ai/automation-rules/{id}` | JWT + `X-Business-ID` | `ai.manage_rules` | — | Update an existing automation rule (conditions, actions, priority, enabled flag). |
| `DELETE` | `/api/v1/ai/automation-rules/{id}` | JWT + `X-Business-ID` | `ai.manage_rules` | — | Delete an automation rule. |

---

### Content Module (requires `X-Business-ID`) — Part 3

| Method | Path | Auth | Permission | Pagination | Summary |
|---|---|---|---|---|---|
| `POST` | `/api/v1/content/posts` | JWT + `X-Business-ID` | `content.create` | — | Create a draft social post with caption, target social accounts, and media references. |
| `GET` | `/api/v1/content/posts` | JWT + `X-Business-ID` | `content.view` | Offset (`page`, `page_size`) | List content posts filtered by status (`draft`, `pending_approval`, `approved`, `scheduled`, `published`, `failed`) or account. |
| `GET` | `/api/v1/content/posts/{id}` | JWT + `X-Business-ID` | `content.view` | — | Retrieve full details, media attachments, approval history, and publish results for post `{id}`. |
| `PATCH` | `/api/v1/content/posts/{id}` | JWT + `X-Business-ID` | `content.edit` | — | Edit post content, media, or target channels (while in editable state). |
| `DELETE` | `/api/v1/content/posts/{id}` | JWT + `X-Business-ID` | `content.delete` | — | Delete a draft or scheduled post. |
| `POST` | `/api/v1/content/posts/{id}/approve` | JWT + `X-Business-ID` | `content.approve` | — | Approve (or reject with feedback) a post in the approval workflow. |
| `POST` | `/api/v1/content/posts/{id}/schedule` | JWT + `X-Business-ID` | `content.publish` | — | Schedule an approved post for future publishing (`scheduled_at` UTC) or immediate dispatch. |
| `GET` | `/api/v1/content/calendar` | JWT + `X-Business-ID` | `content.view` | — | Return scheduled and published posts within a date range (`start_date`, `end_date`) formatted for calendar views. |
| `POST` | `/api/v1/content/generate` | JWT + `X-Business-ID` | `content.create` (subject to AI plan quota) | — | Generate AI post caption/hashtag suggestions using business profile, brand voice, and selected products. |

---

### Customers Module (requires `X-Business-ID`) — Part 4

| Method | Path | Auth | Permission | Pagination | Summary |
|---|---|---|---|---|---|
| `GET` | `/api/v1/customers` | JWT + `X-Business-ID` | `customers.view` | Offset (`page`, `page_size`) | List CRM customers (auto-created from inbound social interactions or added manually) with search/tag filters. |
| `GET` | `/api/v1/customers/{id}` | JWT + `X-Business-ID` | `customers.view` | — | Get customer profile, linked social identities, conversation history summary, and notes. |
| `PATCH` | `/api/v1/customers/{id}` | JWT + `X-Business-ID` | `customers.edit` | — | Update customer contact details, tags, and CRM notes. |
| `GET` | `/api/v1/leads` | JWT + `X-Business-ID` | `leads.view` | Offset (`page`, `page_size`) | List leads with pipeline stage, AI-suggested lead score, and assignee filters. |
| `POST` | `/api/v1/leads` | JWT + `X-Business-ID` | `leads.manage` | — | Create a new lead linked to a customer/conversation. |
| `PATCH` | `/api/v1/leads/{id}` | JWT + `X-Business-ID` | `leads.manage` (and `leads.assign` if changing assignee) | — | Update lead stage, estimated value, notes, or assignment. |

---

### Products Module (requires `X-Business-ID`) — Part 3

| Method | Path | Auth | Permission | Pagination | Summary |
|---|---|---|---|---|---|
| `GET` | `/api/v1/products` | JWT + `X-Business-ID` | `products.view` | Offset (`page`, `page_size`) | List business catalog products/services used for AI reply context and content generation. |
| `POST` | `/api/v1/products` | JWT + `X-Business-ID` | `products.manage` | — | Add a product (name, description, price/currency, SKU, availability, metadata). |
| `PATCH` | `/api/v1/products/{id}` | JWT + `X-Business-ID` | `products.manage` | — | Update product attributes or availability. |
| `DELETE` | `/api/v1/products/{id}` | JWT + `X-Business-ID` | `products.manage` | — | Remove a product from the business catalog. |

---

### Knowledge Base Module (requires `X-Business-ID`) — Part 3

| Method | Path | Auth | Permission | Pagination | Summary |
|---|---|---|---|---|---|
| `GET` | `/api/v1/knowledge/documents` | JWT + `X-Business-ID` | `knowledge.view` | Offset (`page`, `page_size`) | List uploaded knowledge documents with processing status (`pending`, `processing`, `indexed`, `failed`) and chunk counts. |
| `POST` | `/api/v1/knowledge/documents` | JWT + `X-Business-ID` | `knowledge.manage` | — | Upload a document (`multipart/form-data` or text/FAQ payload); stores file and enqueues Celery chunking + embedding (`1536`-dim `pgvector`) job (`202 Accepted` / `201 Created`). |
| `DELETE` | `/api/v1/knowledge/documents/{id}` | JWT + `X-Business-ID` | `knowledge.manage` | — | Delete a knowledge document, its stored object, and all associated `pgvector` chunks/embeddings. |
| `POST` | `/api/v1/knowledge/documents/{id}/reprocess` | JWT + `X-Business-ID` | `knowledge.manage` (subject to AI plan quota) | — | Re-enqueue chunk extraction and embedding generation for document `{id}`. |

---

### Analytics Module (requires `X-Business-ID`) — Part 4

| Method | Path | Auth | Permission | Summary |
|---|---|---|---|---|
| `GET` | `/api/v1/analytics/overview` | JWT + `X-Business-ID` | `analytics.view` | High-level KPIs over a date range (`start_date`, `end_date`): total conversations, messages, AI resolution rate, scheduled/published posts, and leads. |
| `GET` | `/api/v1/analytics/conversations` | JWT + `X-Business-ID` | `analytics.view` | Time-series conversation volume broken down by platform, status, and inbound/outbound direction. |
| `GET` | `/api/v1/analytics/ai-performance` | JWT + `X-Business-ID` | `analytics.view` | AI metrics: auto-reply rate, average confidence score, human handoff rate, and intent distribution. |
| `GET` | `/api/v1/analytics/content` | JWT + `X-Business-ID` | `analytics.view` | Post publishing counts and engagement metrics across connected social channels. |
| `GET` | `/api/v1/analytics/response-times` | JWT + `X-Business-ID` | `analytics.view` | First-response and resolution time percentiles (median, p95) comparing human vs. AI-assisted replies. |

---

### Billing Module — Part 4

| Method | Path | Auth | Permission | Pagination | Summary |
|---|---|---|---|---|---|
| `GET` | `/api/v1/billing/plans` | Public / JWT | — | Offset (`page`, `page_size`) | List active subscription plans, pricing (e.g., NPR tiers), and included entitlement limits. |
| `GET` | `/api/v1/billing/subscription` | JWT + `X-Business-ID` | `billing.view` | — | Get the active business's current subscription status, plan tier, trial end, and billing cycle dates. |
| `POST` | `/api/v1/billing/subscribe` | JWT + `X-Business-ID` | `billing.manage` | — | Initiate plan subscription/upgrade via configured `PaymentProvider` (returns checkout payload or `503 PAYMENT_NOT_CONFIGURED` if unconfigured). |
| `POST` | `/api/v1/billing/cancel` | JWT + `X-Business-ID` | `billing.manage` | — | Cancel the business's active paid subscription at period end (or immediately per policy). |
| `GET` | `/api/v1/billing/usage` | JWT + `X-Business-ID` | `billing.view` | — | Return current-period usage vs. plan limits (staff seats, workspaces, AI replies/tokens, knowledge docs, social accounts). |
| `POST` | `/api/v1/billing/webhooks/{provider}` | Signature (`{provider}`) | — | — | Receive and verify asynchronous payment provider callbacks (`esewa`, `khalti`, `stripe`) with idempotency key handling. |

---

### Platform Admin Module

*Platform Admin endpoints require `JWT` with the `platform_admin` role and `platform.*` permissions. They do **not** accept `X-Business-ID` and **never** expose private customer inbox message content.*

| Method | Path | Auth | Permission | Pagination | Summary |
|---|---|---|---|---|---|
| `GET` | `/api/v1/platform/users` | JWT (`platform_admin`) | `platform.users.view` | Offset (`page`, `page_size`) | List platform user accounts with verification, status, and role filters. |
| `GET` | `/api/v1/platform/businesses` | JWT (`platform_admin`) | `platform.businesses.view` | Offset (`page`, `page_size`) | List registered business tenants and metadata (plan, member count, status; no message content). |
| `GET` | `/api/v1/platform/subscriptions` | JWT (`platform_admin`) | `platform.plans.manage` | Offset (`page`, `page_size`) | List tenant subscriptions, statuses, and billing states across the platform. |
| `GET` | `/api/v1/platform/metrics` | JWT (`platform_admin`) | `platform.metrics.view` | — | View aggregate platform-wide metrics (active tenants, queue depth, AI usage totals, integration health). |
| `GET` | `/api/v1/platform/errors` | JWT (`platform_admin`) | `platform.errors.view` | Cursor (`cursor`, `limit`) | View recent sanitized platform error records and webhook/worker failure diagnostics. |

---

### System & Realtime

| Method | Path | Auth | Permission | Summary |
|---|---|---|---|---|
| `GET` | `/health` | Public | — | Lightweight liveness probe confirming the FastAPI process is responsive (`200 OK`). |
| `GET` | `/ready` | Public | — | Readiness probe verifying PostgreSQL (`SELECT 1`) and Redis (`PING`) connectivity (`200 OK` or `503 SERVICE_UNAVAILABLE`). |
| `GET` | `/api/v1/sse/events` | JWT + `X-Business-ID` | Active business member | Open a tenant-scoped Server-Sent Events stream (`sse:business:{business_id}`) emitting `new_message`, `conversation_update`, `notification`, and `task_complete` events with `Last-Event-ID` support. |

---

## 6. Error Codes

All error codes returned in `error.code` are stable uppercase snake-case identifiers designed for programmatic handling by the frontend and API clients.

### Authentication & Session Errors

| Code | HTTP Status | Description |
|---|---|---|
| `AUTH_REQUIRED` | `401` | Missing `Authorization` Bearer header or required auth cookie. |
| `AUTH_INVALID_TOKEN` | `401` | Malformed, tampered, or wrong-type JWT or opaque token. |
| `AUTH_TOKEN_EXPIRED` | `401` | Access token, refresh token, reset token, or verification token has expired. |
| `AUTH_INVALID_CREDENTIALS` | `401` | Email or password is incorrect during login or password verification. |
| `AUTH_REFRESH_REUSE` | `401` | Previously rotated/revoked refresh token was presented; entire token family revoked. |
| `AUTH_EMAIL_NOT_VERIFIED` | `403` | Action requires a verified email address. |
| `AUTH_ACCOUNT_LOCKED` | `423` | Account temporarily locked due to repeated failed authentication attempts. |
| `CSRF_VALIDATION_FAILED` | `403` | Missing or mismatched `X-CSRF-Token` double-submit cookie on cookie-authenticated endpoint. |

### Authorization & Multi-Tenancy Errors

| Code | HTTP Status | Description |
|---|---|---|
| `PERMISSION_DENIED` | `403` | Authenticated user lacks the required RBAC permission string (`require_permission`). |
| `BUSINESS_NOT_FOUND` | `404` | Target `X-Business-ID` or `{id}` business does not exist or has been soft-deleted. |
| `BUSINESS_ACCESS_DENIED` | `403` | User does not hold an active membership in the requested business workspace. |
| `TENANT_MISMATCH` | `403` | Attempted operation references a resource belonging to a different business tenant or supplies conflicting tenant context. |

### Validation, Resource & Rate-Limit Errors

| Code | HTTP Status | Description |
|---|---|---|
| `VALIDATION_ERROR` | `422` | Request body, query parameters, path parameters, or headers failed Pydantic validation. `details` lists invalid fields. |
| `NOT_FOUND` | `404` | Requested resource was not found within the active tenant scope. |
| `CONFLICT` | `409` | Resource already exists (e.g., email already registered, duplicate invitation) or optimistic/state conflict. |
| `INVALID_STATE_TRANSITION` | `409` | Requested workflow transition is invalid (e.g., scheduling an unapproved post or accepting an already-used invitation). |
| `RATE_LIMITED` | `429` | Per-IP, per-user, or endpoint rate limit exceeded. Check `Retry-After` and `X-RateLimit-Reset`. |
| `ENTITLEMENT_EXCEEDED` | `403` | Subscription plan limit reached (e.g., `max_staff`, `max_workspaces`, monthly AI quota, or social account cap). |

### Integration, Billing & Platform Errors

| Code | HTTP Status | Description |
|---|---|---|
| `PAYMENT_NOT_CONFIGURED` | `503` | Payment provider credentials/adapter are not configured in the current environment; checkout cannot proceed. |
| `SOCIAL_TOKEN_EXPIRED` | `401` | Connected social platform OAuth token is expired or revoked and requires user reconnection. |
| `MESSAGING_WINDOW_CLOSED` | `422` | Meta 24-hour customer messaging window has elapsed; only approved Message Templates may be sent. |
| `WEBHOOK_SIGNATURE_INVALID` | `401` | Inbound social or payment webhook failed cryptographic signature verification. |
| `EXTERNAL_SERVICE_ERROR` | `502` | Upstream social API, LLM provider, or payment gateway returned an unexpected error. |
| `SERVICE_UNAVAILABLE` | `503` | Required infrastructure dependency (PostgreSQL, Redis, storage) is temporarily unavailable. |
| `INTERNAL_ERROR` | `500` | Unhandled server exception; logged with `request_id` for investigation. |
