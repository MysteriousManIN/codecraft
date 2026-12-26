# Security: Financial, Banking & Payments

*(Apply whenever handling balances, transfers, billing, or payment gateways.)*

- [ ] **Atomic & double-spending safe**: Execute balance/ledger updates inside atomic DB transactions with row locking or serializable isolation; prevent negative/double-spent balances.
- [ ] **Double-entry & ledger integrity**: Record balanced debit/credit entries in an append-only ledger with full audit trail.
- [ ] **Idempotency keys**: Require and enforce idempotency keys on all payment/transfer/refund mutations to prevent duplicate processing on retries.
- [ ] **Transaction integrity & signing**: Never trust client-supplied prices, amounts, or fees; bind authorization to exact amount/currency/recipient; verify payment webhooks cryptographically.
- [ ] **Fraud, velocity & limits**: Enforce velocity checks, withdrawal limits, beneficiary verification, step-up auth, and dual approval for high-value operations.
- [ ] **Reconciliation & PCI DSS**: Reconcile internal ledgers against provider/bank records; never store raw PAN/CVV outside PCI-compliant vaults.
