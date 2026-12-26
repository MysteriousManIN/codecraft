# Security: Infrastructure, Supply Chain & Operations

- [ ] **HTTPS & headers**: Enforce HTTPS + **HSTS**; configure `CSP`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `frame-ancestors`.
- [ ] **Network & container isolation**: Isolate DB/internal services in private networks; run containers non-root with minimal privileges and scanned images; isolate dev/staging/prod.
- [ ] **Dependencies & CI/CD**: Pin dependencies, verify licenses, generate SBOMs, run **SAST**, **SCA**, and **secret scanning** in CI; require branch protection and code review.
- [ ] **Tamper-evident audit logs & incident readiness**: Centralize security audit logs (failed logins, privileged actions, abnormal data access) with tamper evidence, alerting, and documented incident/DR procedures.
- [ ] **Committed secret remediation**: Rotate/revoke exposed credentials *first*, then purge from code/history.
- [ ] **Command-output logs**: Captured command output may contain secrets. Keep logs private (`0600` in a `0700` directory on POSIX; Windows does not enforce `0600`/`0700` mode bits), outside the repo, short-lived, and never commit or paste them whole.
