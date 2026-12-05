# Production Security Checklist

Actionable security controls distilled for engineering work. Load this
when implementing, modifying, or reviewing authentication, authorization,
APIs, databases, payments, cryptography, or infrastructure.

Do not treat this checklist as a substitute for threat modeling, automated
tests, and observed verification.

---

## 1. Authentication & Identity

- [ ] **Strong MFA** required for privileged/admin accounts and high-risk actions (step-up auth).
- [ ] **Passwordless / SSO**: Use FIDO2/WebAuthn for passkeys; OAuth 2.0 + OIDC with **PKCE** for public clients; validate SAML assertions strictly.
- [ ] **Brute-force & credential stuffing**: Enforce rate limiting by account + IP/source, progressive delays/lockout, and breached-password screening.
- [ ] **Session fixation**: Regenerate session IDs after login and after any privilege change.
- [ ] **Password reset & recovery**: Use short-lived, single-use, cryptographically random tokens; invalidate active sessions on password reset.

## 2. Passwords, Secrets & Cryptography

- [ ] **Password hashing**: Use **Argon2id**, **bcrypt**, or **scrypt** with a unique cryptographic salt per password (plus server-side pepper where appropriate). **Never** use MD5, SHA-1, or plain SHA-256 for passwords.
- [ ] **Secrets management**: Never hardcode API keys, passwords, JWT secrets, or private keys in source code, configs, or container images. Use a secret manager or environment injection; rotate credentials periodically and after suspected compromise.
- [ ] **No default credentials**: Fail closed if required secrets are missing in production; never ship default passwords/keys.
- [ ] **Modern cryptography**:
  - Symmetric: **AES-256-GCM** or **ChaCha20-Poly1305** (authenticated encryption).
  - Integrity/signatures: **HMAC** or asymmetric signatures (**RSA** / **ECC**).
  - Transport: **TLS 1.2+** (prefer **TLS 1.3**); validate certificate chains and hostnames (`verify=True` / `rejectUnauthorized: true`).
  - Randomness: Use CSPRNG (`secrets`, `crypto.randomBytes`, `crypto/rand`) -- never `Math.random()` or `random.random()` for security tokens.
  - Keys: Manage via KMS/HSM with defined key rotation and cryptographic agility.

## 3. Token & Session Security

- [ ] **JWT validation**: Explicitly validate signature, `alg` (allowlist; reject `none` and algorithm confusion), `iss`, `aud`, and `exp`/`nbf`.
- [ ] **Token lifecycle**: Keep access tokens short-lived; implement **refresh token rotation** with **reuse detection** (revoke the token family on reuse).
- [ ] **Logout & revocation**: Invalidate server-side sessions and refresh-token families on logout, password change, or permission revocation.
- [ ] **Cookie flags**: Set `HttpOnly`, `Secure`, and appropriate `SameSite` (`Lax` or `Strict`) on session/auth cookies; avoid storing sensitive tokens in `localStorage`.
- [ ] **CSRF protection**: Protect state-changing browser endpoints (anti-CSRF tokens, `SameSite`, origin/referer checks).
- [ ] **Replay protection**: Use nonces, timestamps, one-time tokens, or idempotency keys for sensitive operations.

## 4. Authorization & Access Control

- [ ] **Default deny & least privilege**: Require explicit authorization on every protected endpoint and operation; grant minimum required permissions.
- [ ] **Object- & resource-level authz (IDOR)**: Verify ownership or access rights for the specific record/object ID on every read/write/delete -- never rely solely on authentication or unguessable IDs.
- [ ] **Function-level authz**: Restrict admin/sensitive operations to explicitly authorized roles (RBAC/ABAC/PBAC).
- [ ] **Tenant isolation**: Enforce tenant boundaries in both application logic and database queries/row-level policies.
- [ ] **Privilege escalation & separation of duties**: Prevent users from modifying their own roles/permissions; require independent/dual approval for high-impact operations where applicable.
- [ ] **Immediate revocation**: Invalidate active access when permissions or roles are revoked.

## 5. API Security & Validation

- [ ] **Strict input & output schemas**: Validate request bodies, query params, headers, and path params against strict schemas; validate/filter outgoing responses so internal fields never leak.
- [ ] **Request limits**: Enforce body size limits, `Content-Type` allowlists, and explicit HTTP method handling.
- [ ] **Rate limiting & abuse protection**: Apply per-user, per-tenant, per-IP, and per-endpoint limits.
- [ ] **CORS**: Allow only explicitly trusted origins -- never reflect arbitrary `Origin` headers or combine wildcard `*` with credentials.
- [ ] **GraphQL**: Enforce query depth, complexity, introspection, and per-resolver authorization limits.
- [ ] **Webhook verification**: Verify webhook signatures (HMAC/asymmetric) with constant-time comparison and timestamp/replay checks.
- [ ] **Safe error responses**: Return generic client errors; never expose stack traces, SQL errors, internal paths, or secrets.
- [ ] **API hygiene**: Maintain an inventory of public/internal/deprecated endpoints and retire unsupported versions.

## 6. Application Vulnerability Protection

- [ ] **SQL / NoSQL injection**: Use parameterized queries / prepared statements; prohibit untrusted query operators (e.g., `$where`, `$ne` injection in Mongo/NoSQL).
- [ ] **XSS**: Context-aware output encoding, safe templating, sanitization of untrusted HTML, and strict **CSP**.
- [ ] **SSRF**: Validate and restrict server-side outbound URLs/IPs to allowlisted destinations; block link-local/metadata (`169.254.169.254`) and private ranges; disable or re-validate redirects.
- [ ] **RCE & command injection**: Never pass untrusted input to `eval`, `exec`, or shell commands (`shell=True`); use parameterized process APIs.
- [ ] **Path traversal & LFI**: Canonicalize paths and verify they stay within an approved base directory; never pass user input directly to file/include APIs.
- [ ] **XXE**: Disable external entity resolution and DTDs in XML parsers.
- [ ] **Open redirect**: Restrict redirect targets to relative paths or an explicit domain allowlist.
- [ ] **Mass assignment & prototype pollution**: Use explicit field allowlists (DTOs/schemas); guard against `__proto__` / `constructor` / `prototype` keys when merging objects.
- [ ] **Unsafe deserialization**: Never deserialize untrusted data with `pickle`, `yaml.load` (use `yaml.safe_load`), Java `ObjectInputStream`, or PHP `unserialize`.
- [ ] **Clickjacking & request smuggling**: Set CSP `frame-ancestors` (and `X-Frame-Options`); ensure consistent HTTP parsing across proxies and backends.
- [ ] **Race conditions**: Protect concurrent state transitions (balances, inventory, coupons, one-time tokens) with DB locks, atomic updates, or optimistic concurrency control.

## 7. Database & Data Security

- [ ] **Encryption**: Encrypt sensitive data at rest and in transit (TLS 1.2/1.3); use field-level encryption for high-sensitivity PII/financial fields.
- [ ] **PII & log masking**: Mask/redact passwords, tokens, cards, and PII in application logs, audit trails, and UIs.
- [ ] **DB least privilege**: Use dedicated DB roles with minimal permissions; separate app, migration, and admin credentials.
- [ ] **Audit logging & retention**: Log sensitive data access/mutations; enforce data retention and secure deletion policies.
- [ ] **Backups**: Encrypt backups/snapshots and periodically test restoration integrity.

## 8. Financial, Banking & Payment Security

*(Apply whenever handling balances, transfers, billing, or payment gateways.)*

- [ ] **Atomic & double-spending safe**: Execute balance/ledger updates inside atomic DB transactions with row locking or serializable isolation; prevent negative/double-spent balances.
- [ ] **Double-entry & ledger integrity**: Record balanced debit/credit entries in an append-only/immutable-style ledger with full audit trail (who initiated, authorized, modified, completed).
- [ ] **Idempotency keys**: Require and enforce idempotency keys on all payment/transfer/refund mutations to prevent duplicate processing on retries.
- [ ] **Transaction integrity & signing**: Never trust client-supplied prices, amounts, or fees; bind authorization to exact amount/currency/recipient; verify payment webhooks cryptographically.
- [ ] **Fraud, velocity & limits**: Enforce account/risk-based velocity checks, withdrawal limits, beneficiary verification, step-up auth, and dual approval for high-value operations.
- [ ] **Reconciliation & PCI DSS**: Reconcile internal ledgers against provider/bank records; never store raw PAN/CVV outside PCI-compliant vaults.

## 9. Infrastructure, Supply Chain & Operations

- [ ] **HTTPS & headers**: Enforce HTTPS + **HSTS**; configure `CSP`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`.
- [ ] **Network & container isolation**: Isolate DB/internal services in private networks; run containers non-root with minimal privileges and scanned images; isolate dev/staging/prod.
- [ ] **Dependencies & CI/CD**: Pin dependencies, generate SBOMs, run **SAST**, **SCA**, and **secret scanning** in CI; require branch protection, code review, and signed commits/releases where appropriate.
- [ ] **Monitoring & incident readiness**: Centralize security audit logs (failed logins, privileged actions, abnormal data access) with tamper-evidence, alerting, and documented incident/DR procedures.

## 10. Pre-Release Security Gates

Before declaring a production/security-sensitive change ready:

1. No plaintext passwords, weak password hashes, or hardcoded secrets in code or build artifacts.
2. Authn and authz (including object/tenant checks) verified on every protected endpoint.
3. Input/output schema validation, SQLi/XSS/CSRF/SSRF protections, and rate limiting verified.
4. Token/session lifecycle (JWT checks, cookie flags, rotation, logout invalidation) verified.
5. Sensitive data excluded from logs and error responses.
6. Financial/state-changing mutations protected by atomic transactions and idempotency.
7. Security tests (negative/abuse cases) executed and observed passing after the last edit.
