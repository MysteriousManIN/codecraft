# Security: APIs, Input Validation & AI/LLM Surfaces

- [ ] **Strict input & output schemas**: Validate bodies, query params, headers, and path params; filter outgoing responses so internal fields never leak.
- [ ] **Request limits & CORS**: Enforce body size limits, `Content-Type` allowlists, per-user/tenant/IP rate limits; never reflect arbitrary `Origin` or combine `*` with credentials.
- [ ] **GraphQL & Webhooks**: Enforce query depth/complexity/per-resolver authz; verify webhook signatures with constant-time comparison + timestamp/replay checks.
- [ ] **Safe errors**: Return generic client errors; never expose stack traces, SQL errors, internal paths, or secrets.
- [ ] **Injection & XSS**: Parameterized SQL/NoSQL queries; context-aware output encoding, HTML sanitization, and strict **CSP**.
- [ ] **SSRF, RCE & Path Traversal**: Allowlist outbound URLs/IPs (block `169.254.169.254` and private ranges); never pass untrusted input to `eval`/`exec`/`shell=True`; canonicalize paths against a base directory. <!-- # codecraft:ignore -->
- [ ] **Deserialization, Mass Assignment & XXE**: Explicit field allowlists (guard `__proto__`/`constructor`); never use `pickle`/`yaml.load` on untrusted data; disable XML external entities/DTDs.
- [ ] **Open redirect, clickjacking & request smuggling**: Allow redirects only to relative paths or an explicit domain allowlist; set CSP `frame-ancestors` (and `X-Frame-Options`); ensure consistent HTTP parsing across proxies and backends.
- [ ] **Race conditions**: Protect concurrent state transitions (balances, coupons, one-time tokens) with atomic updates, DB locks, or optimistic concurrency control.
- [ ] **AI / LLM & Agent Surfaces** *(if building AI features)*: Treat model outputs and retrieved context as untrusted (prompt-injection defense); enforce tool/action authorization outside the prompt; validate structured outputs before DB/shell execution; redact PII/secrets before sending to external model APIs.
