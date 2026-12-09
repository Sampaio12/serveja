# Security policy — ServeJá

## Security status

ServeJá is an offline-first client prototype intended to work with a trusted SaborOS instance. The default demonstration login codes (1001, 1002, 1003) are not authentication and must never be treated as production credentials.

## Verified safeguards

- The Python offline queue validates its structure and UUIDs.
- A malformed or unreadable Python queue is preserved as a separate recovery copy and causes a fail-closed error instead of being treated as empty.
- Queue writes use a temporary file, fsync, and atomic replacement where supported.
- The browser queue preserves malformed raw data for recovery and blocks synchronization when its structure is invalid.
- Pending operations are removed only after server confirmation.

## Known limitations

- Browser storage is not encrypted and can be cleared by the browser or user; it is not a backup.
- Browser login codes remain client-side demonstration data and do not establish server-side identity.
- The HTTP transport does not yet enforce authenticated device credentials or TLS.
- The JavaScript UI and Python core are separate implementations; shared contract tests against the real SaborOS API remain necessary.
- The marketing page is static and does not implement registration, billing, or subscription management.

## Deployment requirements

1. Keep the SaborOS API bound to loopback until authenticated network access is implemented and reviewed.
2. For network access, require TLS, server-side identity, authorization, device credential rotation/revocation, and network restrictions.
3. Use unique staff identities managed by the server; remove demonstration codes.
4. Restrict filesystem permissions on local queues and backups.
5. Add recoverable queue schema migrations, reconciliation states, retry/backoff, and explicit operator handling for rejected operations.
6. Verify idempotency under concurrent retries, timeouts after server commit, and device/server restarts.
7. Never treat browser storage as durable backup.

## Reporting

Do not publish secrets, tokens, customer data, or production database files in issues. Report suspected vulnerabilities privately to the repository maintainer.
