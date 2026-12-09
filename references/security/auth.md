# Security: Auth, Identity & Sessions

- [ ] **Strong MFA** required for privileged/admin accounts and high-risk actions (step-up auth).
- [ ] **Passwordless / SSO**: Use FIDO2/WebAuthn for passkeys; OAuth 2.0 + OIDC with **PKCE** for public clients; validate SAML assertions strictly.
- [ ] **Brute-force & credential stuffing**: Enforce rate limiting by account + IP/source, progressive delays/lockout, and breached-password screening.
- [ ] **Session fixation**: Regenerate session IDs after login and after any privilege change.
- [ ] **Password reset & recovery**: Use short-lived, single-use, cryptographically random tokens; invalidate active sessions on password reset.
- [ ] **Password hashing**: Use **Argon2id**, **bcrypt**, or **scrypt** with a unique cryptographic salt per password. Never use MD5, SHA-1, or plain SHA-256.
- [ ] **JWT validation**: Explicitly validate signature, `alg` (allowlist; reject `none` and algorithm confusion), `iss`, `aud`, and `exp`/`nbf`.
- [ ] **Token lifecycle**: Short-lived access tokens; **refresh token rotation** with **reuse detection**; server-side invalidation on logout/password change/revocation.
- [ ] **Cookie flags & CSRF**: `HttpOnly`, `Secure`, `SameSite` (`Lax`/`Strict`); avoid `localStorage` for sensitive tokens; protect state-changing browser endpoints against CSRF.
- [ ] **Authorization**: Default deny & least privilege; verify object-level (IDOR), function-level (RBAC/ABAC), and tenant isolation on every read/write/delete.
- [ ] **Privilege escalation & separation of duties**: Prevent users from modifying their own roles/permissions; require independent or dual approval for high-impact actions; revoke active access immediately when permissions change.
