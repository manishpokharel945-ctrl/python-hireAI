# Role-Based Access Control (RBAC) — SocialPilot AI

This document defines the roles, permission strings, permission matrix, staff permission customization rules, backend/frontend enforcement patterns, and future impersonation requirements for SocialPilot AI.

---

## 1. Role Overview

SocialPilot AI uses a two-tier access model separating **platform-level administration** from **business-scoped roles**:

### Platform Administrator (`platform_admin`)
- **Scope**: Platform-wide; not tied to any individual business tenant.
- **Responsibilities**:
  - Manages platform users and accounts (`platform.users.*`).
  - Views registered businesses (`platform.businesses.view`).
  - Manages subscription plans and pricing tiers (`platform.plans.manage`).
  - Monitors platform usage metrics, integration health, and application errors (`platform.metrics.view`, `platform.errors.view`).
  - Manages global platform configuration and feature flags (`platform.settings.manage`).
- **Privacy Boundary**: **CANNOT read customer message content by default.** Platform admins do not inherit business-level permissions (`business.*`, `inbox.*`, `customers.*`, etc.).
- **Future Impersonation**: Support access into a business will require explicit, audited, time-limited impersonation (not built in the current release; see [Section 6](#6-future-impersonation-not-built-now)).

### Business Owner (`owner`)
- **Scope**: Full control within their active business (`business_members` role).
- **Responsibilities**:
  - Manages business profile and settings, including business deletion.
  - Connects and manages social media accounts (Facebook Pages, Instagram Professional accounts).
  - Configures AI settings, automation rules, and pause/resume controls.
  - Invites, manages, and removes staff members, and customizes staff permissions.
  - Views and manages all inbox conversations, replies, assignments, and closures.
  - Creates, edits, approves, publishes, and deletes content posts.
  - Manages customers, leads, knowledge base documents, products, analytics exports, and billing/subscriptions.

### Business Staff Member (`staff`)
- **Scope**: Limited, operational access within their assigned business (`business_members` role).
- **Default Responsibilities**:
  - Views assigned inbox conversations and replies to customers.
  - Views AI settings/runs (read-only) and reviews AI suggestions.
  - Views, creates, and edits content posts (cannot approve, publish, or delete by default).
  - Views customers, leads, knowledge base documents, products, and authorized analytics reports.
- **Customization**: The Business Owner can grant additional permissions or revoke default permissions per staff member via the `permissions` JSONB column on `business_members` (see [Section 4](#4-staff-permission-customization)).

---

## 2. Permission Strings

Permissions follow a `<resource>.<action>` naming convention. Business-scoped permissions apply within the context of an active business; platform permissions apply globally to `platform_admin` users.

### Business Management
- `business.view` — View business profile
- `business.edit` — Edit business profile and settings
- `business.delete` — Delete business (owner only)

### Team Management
- `team.view` — View team members
- `team.manage` — Invite, change roles, remove members
- `team.manage_permissions` — Edit staff permissions

### Social Accounts
- `accounts.view` — View connected social accounts
- `accounts.connect` — Connect/disconnect social accounts
- `accounts.manage` — Manage account settings

### Inbox
- `inbox.view_all` — View all conversations
- `inbox.view_assigned` — View only assigned conversations
- `inbox.reply` — Reply to messages
- `inbox.assign` — Assign conversations to team members
- `inbox.manage` — Change conversation status, close conversations

### AI
- `ai.view` — View AI settings and runs
- `ai.configure` — Configure AI settings
- `ai.pause` — Pause/resume AI automation
- `ai.manage_rules` — Create/edit automation rules

### Content
- `content.view` — View content posts
- `content.create` — Create content posts
- `content.edit` — Edit content posts
- `content.approve` — Approve content for publishing
- `content.publish` — Publish/schedule content
- `content.delete` — Delete content posts

### Customers & Leads
- `customers.view` — View customers
- `customers.edit` — Edit customer info
- `leads.view` — View leads
- `leads.manage` — Create, edit, convert leads
- `leads.assign` — Assign leads to staff

### Analytics
- `analytics.view` — View analytics and reports
- `analytics.export` — Export analytics data

### Knowledge Base
- `knowledge.view` — View knowledge documents
- `knowledge.manage` — Upload, edit, delete knowledge documents

### Billing
- `billing.view` — View billing info and usage
- `billing.manage` — Change plans, manage payment

### Products
- `products.view` — View products
- `products.manage` — Create, edit, delete products

### Platform Administration
- `platform.users.view` — View platform user accounts
- `platform.users.manage` — Create, suspend, or modify platform users
- `platform.businesses.view` — View business directory and tenant metadata (no message content)
- `platform.plans.manage` — Create and modify subscription plans
- `platform.metrics.view` — View platform-wide usage metrics and integration health
- `platform.errors.view` — View platform error logs and diagnostics
- `platform.settings.manage` — Manage global platform settings

---

## 3. Permission Matrix

Legend:
- `✅` — Permitted
- `❌` — Denied by default (may be overridden for `staff` via `business_members.permissions` unless restricted by business policy)
- `-` — Not applicable (Platform Admin operates outside business tenant boundaries)

### Business-Scoped Permissions

| Permission | Platform Admin | Business Owner | Staff (Default) |
|------------|:--------------:|:--------------:|:---------------:|
| `business.view` | - | ✅ | ✅ |
| `business.edit` | - | ✅ | ❌ |
| `business.delete` | - | ✅ | ❌ |
| `team.view` | - | ✅ | ✅ |
| `team.manage` | - | ✅ | ❌ |
| `team.manage_permissions` | - | ✅ | ❌ |
| `accounts.view` | - | ✅ | ✅ |
| `accounts.connect` | - | ✅ | ❌ |
| `accounts.manage` | - | ✅ | ❌ |
| `inbox.view_all` | - | ✅ | ❌ |
| `inbox.view_assigned` | - | ✅ | ✅ |
| `inbox.reply` | - | ✅ | ✅ |
| `inbox.assign` | - | ✅ | ❌ |
| `inbox.manage` | - | ✅ | ❌ |
| `ai.view` | - | ✅ | ✅ |
| `ai.configure` | - | ✅ | ❌ |
| `ai.pause` | - | ✅ | ❌ |
| `ai.manage_rules` | - | ✅ | ❌ |
| `content.view` | - | ✅ | ✅ |
| `content.create` | - | ✅ | ✅ |
| `content.edit` | - | ✅ | ✅ |
| `content.approve` | - | ✅ | ❌ |
| `content.publish` | - | ✅ | ❌ |
| `content.delete` | - | ✅ | ❌ |
| `customers.view` | - | ✅ | ✅ |
| `customers.edit` | - | ✅ | ❌ |
| `leads.view` | - | ✅ | ✅ |
| `leads.manage` | - | ✅ | ❌ |
| `leads.assign` | - | ✅ | ❌ |
| `analytics.view` | - | ✅ | ✅ |
| `analytics.export` | - | ✅ | ❌ |
| `knowledge.view` | - | ✅ | ✅ |
| `knowledge.manage` | - | ✅ | ❌ |
| `billing.view` | - | ✅ | ❌ |
| `billing.manage` | - | ✅ | ❌ |
| `products.view` | - | ✅ | ✅ |
| `products.manage` | - | ✅ | ❌ |

### Platform Admin Permissions (Separate from Business Roles)

| Permission | Platform Admin |
|------------|:--------------:|
| `platform.users.view` | ✅ |
| `platform.users.manage` | ✅ |
| `platform.businesses.view` | ✅ |
| `platform.plans.manage` | ✅ |
| `platform.metrics.view` | ✅ |
| `platform.errors.view` | ✅ |
| `platform.settings.manage` | ✅ |

> **Privacy Note:** Platform Admins do **NOT** have access to customer message content (`inbox.*` permissions are not granted to `platform_admin`). Any future access for support troubleshooting must go through the audited impersonation workflow described in [Section 6](#6-future-impersonation-not-built-now).

---

## 4. Staff Permission Customization

A Business Owner (or a user granted `team.manage_permissions`) can customize individual staff permissions via the `permissions` JSONB column on the `business_members` table.

### JSONB Schema

```json
{
  "granted": ["content.approve", "inbox.assign"],
  "revoked": ["content.create"]
}
```

- `granted` (`string[]`, optional, default `[]`): Permission strings added to the staff member's baseline permissions.
- `revoked` (`string[]`, optional, default `[]`): Permission strings removed from the staff member's effective permissions.

### Resolution Order

Effective permissions for a user in an active business are resolved deterministically in the following order:

1. **Start with default staff permissions**: Initialize the permission set from the `Staff (Default)` column in the Permission Matrix.
2. **Add `granted` permissions**: Union all valid business permission strings listed in `permissions.granted`.
3. **Remove `revoked` permissions**: Subtract all permission strings listed in `permissions.revoked`. (If a permission appears in both `granted` and `revoked`, `revoked` wins because step 3 runs after step 2.)
4. **Non-customizable roles**: Business Owner (`owner`) and Platform Administrator (`platform_admin`) permissions are **not** customizable via `business_members.permissions`; any JSONB override on non-staff roles is ignored.

### Validation Rules
- Only valid business-scoped permission strings may be stored in `granted` or `revoked`. `platform.*` permissions cannot be granted via `business_members.permissions`.
- `business.delete` is owner-only and should not be assignable to staff members.
- Updating staff permissions requires the `team.manage_permissions` permission.

---

## 5. Implementation

### Backend (FastAPI)

Access control is enforced on every protected API endpoint using a `require_permission(permission_string)` FastAPI dependency:

```python
@router.post("/posts/{post_id}/approve")
async def approve_post(
    post_id: UUID,
    ctx: AuthContext = Depends(require_permission("content.approve")),
):
    ...
```

#### Resolution Flow Inside `require_permission(permission_string)`
1. **Authentication check**: Verify the user is authenticated (valid session/JWT); otherwise return `401 Unauthorized`.
2. **Platform permission branch (`platform.*`)**:
   - If `permission_string` starts with `platform.`, check that the authenticated user holds the `platform_admin` role and that the permission is in the Platform Admin permission set.
   - If not, return `403 Forbidden`.
   - Note: `platform_admin` users cannot satisfy business-scoped `require_permission(...)` checks unless they are explicitly members of that business (and even then, platform role alone does not grant business access).
3. **Business permission branch**:
   - Resolve the active business context (e.g., from path/header/session active business ID) and verify the user has an active membership record in `business_members` for that business.
   - If the user is not a member of the active business, return `403 Forbidden`.
   - Resolve the member's effective permission set based on their role (`owner` gets all business permissions; `staff` applies the default staff set + `granted` - `revoked` JSONB overrides).
   - Verify `permission_string` is present in the resolved permission set; otherwise return `403 Forbidden`.

#### Data-Scope Enforcement (Inbox & Leads)
- Permissions gate *capability*, while queries also enforce *row-level scope*:
  - If a member has `inbox.view_all`, queries return all conversations in the active business.
  - If a member only has `inbox.view_assigned` (and not `inbox.view_all`), queries must filter conversations to those assigned to the current user.

### Frontend (React)

#### `usePermission(permission)` Hook
- Returns a `boolean` indicating whether the current user holds the requested `permission` string in the active context (`platform_admin` permissions or resolved active-business permissions).
- Used to conditionally render, hide, or disable UI controls (e.g., hiding the "Approve" button when `usePermission("content.approve")` is `false`, or hiding billing settings when `usePermission("billing.view")` is `false`).
- Note: Frontend checks are for UX only; all authorization is strictly enforced on the backend.

#### Route Guards
- Protected routes check the user's authentication state and required permission(s) before rendering the target page.
- If an authenticated user navigates to a route without the required permission, the route guard redirects them to the dashboard and displays a toast notification explaining that they lack permission to access that page.

---

## 6. Future: Impersonation (Not Built Now)

> **Status:** Planned for a future release. Not implemented in the current codebase.

Platform Administrators may occasionally need to inspect a business workspace to troubleshoot customer support issues. When built, impersonation must satisfy all of the following security and privacy requirements:

1. **Explicit Opt-In**: The Platform Administrator must explicitly initiate an impersonation session with a stated reason/ticket reference; passive or silent switching into business data is prohibited.
2. **Time-Limited Sessions**: Impersonation sessions automatically expire after a strict maximum duration (**max 1 hour**) and can be terminated early.
3. **Full Audit Trail**: Every API request and action performed during an impersonation session is recorded in an immutable audit log tagged with both the impersonator's `platform_admin` identity and the target business ID.
4. **Read-Only by Default**: Impersonation sessions start in read-only mode. Any state-mutating (write) operation requires a separate explicit confirmation step.
5. **Restricted Message Content Access**: Access to customer message content (inbox messages/conversations) remains blocked during standard impersonation and requires additional explicit approval.
6. **Owner Visibility**: All impersonation sessions (start time, end time, admin identity, reason, and actions taken) are visible to the Business Owner in their business audit log.
