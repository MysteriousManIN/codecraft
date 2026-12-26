# Production Security Checklist (Index & Pre-Release Gates)

Load **only the domain file(s)** relevant to the task rather than reading
everything wholesale:

| Domain | File | Load when |
|---|---|---|
| Auth & Identity | `references/security/auth.md` | Login, MFA, OAuth/OIDC, JWT, sessions, RBAC/IDOR |
| APIs & AI Surfaces | `references/security/api.md` | Endpoints, validation, SQLi/XSS/SSRF, webhooks, LLM/agent features |
| Data & Crypto | `references/security/data.md` | Secrets, encryption, hashing, PII masking, DB roles, backups |
| Payments & Ledger | `references/security/payments.md` | Balances, transfers, billing, idempotency, PCI |
| Infra & Supply Chain | `references/security/infra.md` | Headers, containers, CI/CD, dependency audits, secret rotation |

Do not treat checklists as a substitute for threat modeling, automated tests,
and observed verification.

---

## Pre-Release Security Gates

Before declaring a production/security-sensitive change ready:

1. No plaintext passwords, weak password hashes, or hardcoded secrets in code or build artifacts.
2. Authn and authz (including object/tenant checks) verified on every protected endpoint.
3. Input/output schema validation, SQLi/XSS/CSRF/SSRF protections, and rate limiting verified.
4. Token/session lifecycle (JWT checks, cookie flags, rotation, logout invalidation) verified.
5. Sensitive data excluded from logs and error responses.
6. Financial/state-changing mutations protected by atomic transactions and idempotency.
7. Security tests (negative/abuse cases) executed and observed passing after the last edit.
