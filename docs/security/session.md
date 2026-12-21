# Local console authentication

Synthetic accounts are provisioned by the explicit seed command after database upgrade. Their generated passwords are stored only in the ignored local profile console file under .private/profiles. Use the local file on the owner-controlled Windows machine; do not share its contents. Existing passwords are preserved if seed is rerun.

Argon2id verifies password hashes using bounded memory/time in a thread. Login requires a permitted loopback Origin and has a bounded request budget. Sessions use high-entropy opaque HttpOnly SameSite=Strict cookies and hashed tokens at rest, with 30-minute idle and 8-hour absolute expiry. CSRF uses a separate browser cookie and header verified against the server-side binding. The loopback HTTP profile permits non-Secure cookies; future remote operation requires TLS and Secure cookies.

Membership checks scope the tenant within a transaction. A membership change revokes affected principal sessions, and the last active administrator cannot be demoted or disabled. Admin key creation shows the new signing material once, while list endpoints expose metadata only. Rotation permits at most five minutes overlap; revocation prevents further signed requests from the key. Key material remains local under the ignored profile directory; DB records hold only a reference.

Windows ACL inheritance was removed for project-local .private and docs/interview-preparation, granting current local owner and SYSTEM full access. The profile credential file inherited only those two grants. No system-wide security configuration changed. This is local single-user isolation and trusts the OS owner.

Console reads, exports and operator replay recheck active session and membership then set transaction-local tenant context. Tenant IDs and event references are scoped in SQL. Fixed receiver alias and active delivery metadata prevent arbitrary URLs; proxy environment ignored and redirects disabled. Route pause disables new acceptance without retargeting already accepted jobs. HTTP response headers include restrictive CSP, no-store, nosniff and frame denial. API reference is an offline link to OpenAPI JSON.
