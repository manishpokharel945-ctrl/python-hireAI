# Security Review

## Automated findings addressed
- Refresh/reset token comparisons normalize SQLite's timezone-naive values.
- Sensitive log fields and token patterns are redacted.
- Mock adapters are blocked in production configuration.
- Tenant RLS policies cover business-owned CRM and analytics tables.
- Meta integrations use concrete Facebook/Instagram adapters and explicit signatures.
- Customer exports and anonymisation are audit logged.
- Payment checkout remains unconfigured and cannot mark a payment successful.

## Open risks
- Mandatory MFA for platform administrators is recommended, not implemented.
- Real secret scanning, dependency scanning and penetration testing must run in CI/hosting.
- Meta App Review, production domains, SMTP, TLS and payment credentials require manual setup.
- Nepal privacy obligations and Meta terms require reviewed legal text.
- A production database least-privilege role and container image scan should be configured by operations.
