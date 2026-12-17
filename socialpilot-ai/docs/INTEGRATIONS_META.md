# Meta Integration Guide (Facebook Pages & Instagram Professional)

SocialPilot AI integrates with Meta's **Graph API** (pinned and configurable via `META_GRAPH_API_VERSION`, currently `v23.0`) using **Facebook Login (Page-linked)** so a business owner can connect a Facebook Page and its linked Instagram Professional (Business or Creator) account in a single OAuth flow.

---

## 1. Requested Permissions (Least Privilege — Part 2)

Part 2 requests only the permissions strictly required for Page discovery, Messenger/Instagram DMs, and webhook subscriptions. Publishing (`pages_manage_posts`, `instagram_content_publish`) and insights (`read_insights`, `instagram_manage_insights`) are requested later via incremental authorization in Parts 3 and 4.

| Permission | Purpose | App Review Required? | Business Verification Required? |
|---|---|---|---|
| `pages_show_list` | List Facebook Pages the user manages | Yes (Advanced Access) | Yes |
| `pages_manage_metadata` | Subscribe Pages to webhook fields & read linked IG account ID | Yes (Advanced Access) | Yes |
| `pages_messaging` | Receive and reply to Facebook Messenger messages | Yes (Advanced Access) | Yes |
| `instagram_basic` | Read linked Instagram Professional profile name & avatar | Yes (Advanced Access) | Yes |
| `instagram_manage_messages` | Receive and reply to Instagram Direct Messages | Yes (Advanced Access) | Yes |

> **Note on Meta Login Paths:** Meta also supports *Instagram API with Instagram Login* (`graph.instagram.com`, scopes `instagram_business_basic` + `instagram_business_manage_messages`) for standalone Instagram accounts without a Facebook Page. Because SocialPilot AI connects Facebook Pages and their linked Instagram Professional accounts together, this module targets `graph.facebook.com` via Page-linked Facebook Login.

---

## 2. Meta Developer App Setup Steps

1. Go to [Meta for Developers](https://developers.facebook.com/) and create a new **Business** app.
2. Add the **Messenger** and **Instagram** (or Facebook Login for Business) products to the app.
3. Under **App Settings → Basic**:
   - Copy **App ID** into `META_APP_ID` and **App Secret** into `META_APP_SECRET`.
   - Set **App Domains**, **Privacy Policy URL**, and **User Data Deletion Callback URL**:
     - Data Deletion Callback: `https://<your-domain>/api/v1/webhooks/meta/data-deletion`
     - Deauthorize Callback: `https://<your-domain>/api/v1/webhooks/meta/deauthorize`
4. Under **Facebook Login → Settings**:
   - Add **Valid OAuth Redirect URIs**: `http://localhost:5173/social-accounts/callback/meta` (dev) and `https://<your-domain>/social-accounts/callback/meta` (prod).
5. Under **Webhooks**:
   - Callback URL: `https://<your-domain>/api/v1/webhooks/meta`
   - Verify Token: exact value of `META_WEBHOOK_VERIFY_TOKEN`
   - Subscribe to `page` object fields: `messages`, `messaging_postbacks`, `messaging_optins`, `message_deliveries`, `message_reads`, `message_echoes`.
   - Subscribe to `instagram` object fields: `messages`, `messaging_postbacks`, `messaging_optins`, `message_reads`, `message_echoes`.

---

## 3. Exposing Localhost for Webhook Development

Meta requires a public **HTTPS** URL for webhook verification and delivery:

1. Start SocialPilot AI locally (`docker compose up` or local backend on port `8000`).
2. Start a secure tunnel (e.g., Cloudflare Tunnel or ngrok):
   ```bash
   ngrok http 8000
   ```
3. Copy the HTTPS forwarding URL (`https://xxxx.ngrok-free.app`) and register `https://xxxx.ngrok-free.app/api/v1/webhooks/meta` in the Meta App Dashboard.
4. Ensure `META_WEBHOOK_VERIFY_TOKEN` in `.env` matches the Verify Token entered in the dashboard.

---

## 4. Development Without App Review (App Roles & Test Users)

While the app is in **Development Mode** (prior to Meta App Review & Business Verification):
- Only **App Administrators, Developers, and Testers** added under **App Roles → Roles** can complete OAuth and send/receive messages with your app.
- The Instagram account **must** be a Professional (Business or Creator) account linked to a Facebook Page managed by that Admin/Developer/Tester. Personal Instagram accounts are rejected by Meta's API.
- For automated tests and local UI exercise without Meta credentials, `MockAdapter` (`backend/app/integrations/dev/mock_adapter.py`) is available **only** when `APP_ENV=development` or `test` and `ENABLE_MOCK_SOCIAL_ADAPTER=true`. Production startup fails validation if `ENABLE_MOCK_SOCIAL_ADAPTER=true`.

---

## 5. Known Limitations & Policy Constraints

1. **24-Hour Messaging Window**: Standard free-form replies are permitted only within 24 hours of the customer's last inbound message (7 days for Click-to-Messenger/Direct ad referrals). SocialPilot AI computes and enforces this on both backend and UI composer.
2. **Cross-Business Uniqueness**: A single Facebook Page or Instagram Professional account can only be actively connected (`status != 'disconnected'`) to **one** SocialPilot AI business workspace at a time (enforced via `uq_active_social_account_platform`), ensuring deterministic webhook routing.
3. **Cold Outreach Prohibited**: Businesses cannot initiate messages to users who have not messaged the Page/Instagram account first.
4. **Token Security**: Access tokens are encrypted at rest with Fernet (`key_id:ciphertext`), support key rotation via `TOKEN_ENCRYPTION_PREVIOUS_KEYS`, are redacted from logs (`redact_sensitive_processor`), and are never returned in API schemas.
