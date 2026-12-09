# Security: Database, Cryptography & Data Protection

- [ ] **Secrets management**: Never hardcode API keys, passwords, JWT secrets, or private keys; fail closed if required secrets are missing in production.
- [ ] **Modern cryptography & KMS**: **AES-256-GCM** or **ChaCha20-Poly1305**; **TLS 1.2+** (`verify=True` / `rejectUnauthorized: true`); manage encryption keys in a KMS/HSM with defined rotation; use CSPRNG (`secrets`, `crypto.randomBytes`, `crypto/rand`) for tokens, never `Math.random()`.
- [ ] **Encryption at rest & in transit**: Encrypt sensitive data; use field-level encryption for high-sensitivity PII/financial fields.
- [ ] **PII & log masking**: Mask/redact passwords, tokens, cards, and PII in logs, audit trails, and UIs.
- [ ] **DB least privilege & backups**: Separate app, migration, and admin DB roles; encrypt backups and periodically test restoration.
- [ ] **Audit logging & retention**: Log sensitive data access/mutations; enforce data retention and secure deletion policies.
