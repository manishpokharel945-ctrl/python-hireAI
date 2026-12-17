# External Requirements

Document every external credential, account, and approval needed for SocialPilot AI.

## 1. Meta Developer App (Facebook + Instagram)
- **What you need**: Meta Developer account, registered app, Business Verification
- **Permissions needed (Part 2 — Least Privilege)**: `pages_show_list`, `pages_manage_metadata`, `pages_messaging`, `instagram_basic`, `instagram_manage_messages`
- **Additional permissions (Parts 3 & 4 incremental auth)**: `pages_read_engagement`, `pages_manage_posts`, `instagram_content_publish`, `instagram_manage_comments`, `read_insights`
- **App Review**: Required for public use. Must demonstrate real use case. Timeline: 2-6 weeks typically.
- **Webhook & Privacy callbacks**: Public HTTPS URLs (`/api/v1/webhooks/meta`, `/api/v1/webhooks/meta/data-deletion`, `/api/v1/webhooks/meta/deauthorize`)
- **What it blocks**: Live social account connections for Facebook Pages and Instagram Professional accounts
- **Can development proceed?**: YES — `MockAdapter` (`integrations/dev/mock_adapter.py`, strictly disabled in production) and HTTP-mocked integration tests allow full development and QA without live credentials; Development Mode app roles/testers work prior to App Review.
- **Important notes**:
  - Instagram requires a Professional account (Business or Creator) linked to a Facebook Page
  - 24-hour messaging window policy on Messenger and Instagram (up to 7 days for Click-to-Messenger/Direct ads)
  - Rate limits apply per app and per page
  - See [INTEGRATIONS_META.md](file:///c:/Users/LOQ/OneDrive/Desktop/social/socialpilot-ai/docs/INTEGRATIONS_META.md) for step-by-step setup.

## 2. LLM Provider API Key
- **What you need**: API key from OpenAI, Google AI (Gemini), Anthropic, or similar
- **What it blocks**: AI features (auto-replies, content generation, intent detection, embeddings)
- **Can development proceed?**: YES — build a provider-agnostic LLM interface. Use mock responses for testing. The abstraction should support swapping providers.
- **Cost considerations**:
  - Per-token pricing means cost control is critical
  - Nepal market = price-sensitive, need to optimize prompt length
  - Nepali language may have lower quality than English; test and document quality differences
  - Consider embedding model costs separately (`ada-002` is cheap but quality varies)

## 3. Embedding Model
- **What you need**: API key (same provider or dedicated, e.g. OpenAI `text-embedding-ada-002`)
- **Dimension**: 1536 (`ada-002`) — this is what the database schema is designed for
- **What it blocks**: Knowledge base RAG, semantic search
- **Can development proceed?**: YES — mock with random vectors for schema testing

## 4. Payment Provider
- **What you need**: Merchant account with eSewa, Khalti, Stripe, or similar
- **Nepal-specific**:
  - eSewa and Khalti are the dominant payment providers in Nepal
  - Stripe is not fully available in Nepal (no direct payout to Nepali banks)
  - International cards have adoption challenges in the target market
- **What it blocks**: Paid subscriptions, billing management
- **Can development proceed?**: YES — build a `PaymentProvider` interface. Checkout returns `"payment provider not configured"` error. Never simulate successful payments.
- **Implementation notes**: Build adapter pattern so multiple providers can coexist

## 5. SMTP / Email Service
- **What you need**: SMTP credentials or email API key (SendGrid, AWS SES, Mailgun, etc.)
- **What it blocks**: Email verification, password reset, invitation emails, notifications
- **Can development proceed?**: YES — use console/file email backend in development. Emails are printed to logs/saved to filesystem. Clearly stated as not real delivery.
- **Nepal consideration**: Email deliverability to Nepali email providers varies; consider SMS as an alternative notification channel (future)

## 6. Object Storage
- **What you need**: S3-compatible storage (AWS S3, MinIO, DigitalOcean Spaces, etc.)
- **What it blocks**: File uploads (media, documents, profile pictures)
- **Can development proceed?**: YES — local filesystem implementation for development. Abstract interface so S3 is a drop-in replacement.

## 7. Error Monitoring Service
- **What you need**: Account with Sentry, Bugsnag, or similar
- **What it blocks**: Production error tracking and alerting
- **Can development proceed?**: YES — structured logging covers development needs. Sentry integration is a configuration change.

## 8. Domain and TLS
- **What you need**: Domain name, TLS certificate (Let's Encrypt is free)
- **What it blocks**: Production deployment, webhook callbacks (must be HTTPS), OAuth redirect URIs
- **Can development proceed?**: YES — localhost for development. Use ngrok or similar for webhook testing.

## 9. Webhook Callback URL
- **What you need**: Public HTTPS URL for Meta webhook delivery
- **What it blocks**: Real-time message reception from Facebook/Instagram
- **Can development proceed?**: YES — mock webhook delivery in development. Use ngrok for integration testing. Document the webhook verification flow.

---

## Technical Limitations and Risks

### 1. Meta Platform Messaging Windows
- Facebook Messenger and Instagram DMs have a 24-hour messaging window
- After 24h of customer inactivity, only approved Message Templates can be sent
- This fundamentally limits AI auto-reply capabilities for dormant conversations
- **Mitigation**: Track last customer message time, warn users, support template sending

### 2. Meta App Review Timeline
- App Review can take 2-6 weeks and may require revisions
- Each permission must be individually justified
- Business Verification requires legal documents
- **Risk**: Delays launch timeline. No workaround.
- **Mitigation**: Start App Review early, prepare thorough documentation

### 3. Instagram Requirements
- Instagram API only works with Professional accounts (Business or Creator)
- Must be linked to a Facebook Page
- Some features require Instagram Graph API, others use Instagram Messaging API
- **Impact**: Users must have proper account setup; we need onboarding guidance

### 4. Nepal-Specific Payment Constraints
- No direct Stripe payout to Nepal
- eSewa and Khalti have different API patterns and may have reliability issues
- Currency conversion considerations for international tools
- **Mitigation**: Build provider abstraction, support multiple providers

### 5. LLM Nepali Language Quality
- Most LLMs are weaker in Nepali than English
- Code-mixed content (Nepali + English in one message, common in Nepal) may confuse intent detection
- Devanagari script tokenization is less efficient (more tokens per word)
- **Mitigation**: Test extensively, provide English fallback, optimize prompts, consider fine-tuning embeddings

### 6. Cost Control
- LLM costs can escalate with high-volume messaging businesses
- Need per-business usage limits, prompt optimization, caching
- Nepal market is price-sensitive; NPR 999/month leaves thin margins
- **Mitigation**: Usage metering, plan-based limits, prompt caching, model selection per task

### 7. Connectivity
- Target market may have modest internet connectivity
- Mobile-first usage patterns
- **Mitigation**: Lazy loading, pagination, small payloads, offline-tolerant UI patterns, responsive design

### 8. Data Privacy and Compliance
- Nepal's Privacy Act 2018 (Niji Gopaniyata Ain) has data protection requirements
- Storing customer messages has privacy implications
- AI processing of customer data needs transparency
- **Mitigation**: Clear privacy policy, data retention policies, encryption at rest
