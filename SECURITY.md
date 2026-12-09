# Security policy — ServeJá

## Security status

ServeJá is an offline-first client prototype intended to work with a trusted SaborOS instance. The current default demonstration login codes (1001, 1002, 1003) are not authentication and must never be treated as production credentials.

## Known limitations to resolve before production

- The browser interface currently keeps its offline queue in browser storage. Browser storage is not encrypted and can be cleared by the user or browser.
- The Python queue currently treats malformed JSON as an empty queue. This can silently discard pending orders and must be changed to fail closed and preserve the damaged file for recovery.
- The browser login codes are hard-coded client-side and do not establish server-side identity.
- The HTTP client currently has no configurable authentication header or TLS enforcement.
- The JavaScript UI and Python core have separate implementations; both need contract tests against the real SaborOS API.

## Deployment requirements

1. Keep the SaborOS API bound to loopback unless a deliberate network deployment is configured.
2. For access across a network, deploy behind a TLS-terminating reverse proxy and require authenticated access. Never expose plain HTTP with credentials to an untrusted network.
3. Use unique staff credentials managed by the server; remove demonstration codes.
4. Restrict filesystem permissions on the offline queue and database backups.
5. Back up the queue and database, test restoration, and alert on corrupted or unconfirmed operations.
6. Treat a queued operation as pending until the server confirms its UUID. Never discard malformed or unrecognized queue data automatically.

## Reporting

Do not publish secrets, tokens, customer data, or production database files in issues. Report suspected vulnerabilities privately to the repository maintainer.
