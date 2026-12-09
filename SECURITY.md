# Security policy — ServeJá

## Security status

ServeJá is an offline-first client prototype intended to work with a trusted SaborOS instance.

- The default demonstration login codes (1001, 1002, 1003) are not authentication and must never be treated as production credentials.
- The Python queue validates its structure and UUIDs; malformed queue data is preserved and fails closed.
- Queue writes use a temporary file, fsync and atomic replacement where supported.
- The browser queue preserves malformed raw data and blocks synchronization when invalid.
- Pending operations are removed only after server confirmation.
- The Python HTTP client rejects plaintext HTTP to non-loopback hosts. Remote backends must use HTTPS with normal certificate verification.

## Known limitations

- There are no server-verified staff identities, RBAC or device credentials.
- HTTPS transport alone does not authenticate the device or authorize the employee.
- Browser storage is not encrypted and can be cleared; it is not a backup.
- The browser client must be configured to use the trusted same-origin SaborOS endpoint; no production token lifecycle exists yet.
- The JavaScript UI and Python core are separate implementations; shared contract tests against the real SaborOS API remain necessary.
- The marketing page is static and does not implement registration or billing.

## Deployment requirements

1. Keep SaborOS bound to loopback until authenticated network access is implemented and reviewed.
2. For network access, require TLS, server-side identity, authorization, device credential rotation/revocation and network restrictions.
3. Replace demonstration codes with unique server-managed staff identities.
4. Restrict filesystem permissions on local queues and backups.
5. Add recoverable queue schema migrations, reconciliation states, retry/backoff and explicit handling for rejected operations.
6. Verify idempotency under concurrent retries, timeouts after server commit, and device/server restarts.
7. Never treat browser storage as a durable backup.

## Reporting

Do not publish secrets, tokens, customer data or production database files in issues. Report suspected vulnerabilities privately to the repository maintainer.
