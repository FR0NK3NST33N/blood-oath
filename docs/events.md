# Authentication events

Read `oath_events` to track authentication changes. Use `session.created` to count new sessions. An accepted password or passkey can still lead to an MFA challenge.

## Event fields

| Field | Value |
| --- | --- |
| `id` | Increasing cursor. Gaps are possible. |
| `occurred_at` | Unix time in seconds |
| `action` | One of the actions below |
| `user_id` | User ID, `svc_` service ID for `service.*`, public `key_` ID for `api_key.*`, or empty for rejected passwords |

The table excludes names, addresses, credentials, cookies and request or provider payloads. Restrict database access because IDs still connect activity to accounts.

## Actions

| Actions | Meaning |
| --- | --- |
| `grant.approved`, `grant.exchanged`, `grant.refreshed`, `grant.replay`, `grant.revoked` | OAuth grant lifecycle for the authorizing user. Replay invalidates the grant. |
| `api_key.created`, `api_key.rotated`, `api_key.revoked` | Rotation records the retired ID and a creation event for the replacement. Service-wide disable emits one `service.disabled` event. |
| `service.created`, `service.session_issued`, `service.disabled` | Service provisioning, short-lived session issuance and account deactivation |
| `user.registered`, `email.verified` | Account creation or confirmation of a verification email |
| `password.accepted`, `password.rejected`, `oauth.accepted` | First-factor result. Further checks can still be required. |
| `session.created`, `session.signed_out`, `session.revoked`, `sessions.revoked` | Session issuance, sign-out, individual or all-session revocation |
| `password.changed`, `password.reset` | Credential replacement, including the associated session invalidations |
| `account.linked`, `account.unlinked` | Explicit social account changes |
| `passkey.registered`, `passkey.accepted`, `passkey.removed` | Credential enrollment, first-factor acceptance and removal. MFA can still be required. |
| `mfa.enrolled`, `mfa.challenged`, `mfa.rejected`, `mfa.verified`, `mfa.recovery_used` | Enrollment or replacement, challenge issuance, invalid proof for an active challenge, successful proof and recovery-code use |

Events for state changes commit in the same transaction as the change. A failed audit insert aborts that transaction. The stream excludes malformed requests, rate-limit responses, expired challenges and routine cleanup. A session created during registration or a password change also emits `session.created`.

## Consume from Blood

Call `oath.events_after(0)` to read the oldest available 100 records in ID order, then pass the last ID for the next page. For a callback, implement `oath.EventSink` and dispatch from a worker outside request transactions.

```blood
priv layer ConsoleEvents: oath.EventSink needs { std.sys.Stdio } {
    fn receive(event: oath.AuthEvent) fails { oath.Error } {
        std.sys.Stdio.eprintln(std.json.encode(event))
    }
}
```

1. With the layer in scope, call `oath.dispatch_events(cursor)?`.
2. Persist the returned cursor after each successful page. An unchanged cursor means you’re caught up.
3. On failure, retry with the previous cursor. Deduplicate by event ID because a page can replay. See the [event tests](../packages/oath/events_tests.blood).

## Retention and access

Embedded applications choose when to call `oath.purge_events_before(unix_seconds)`. The standalone server removes older records on startup and during cleanup. Configure `auditRetentionDays` from 1 to 3650 in server JSON. The default is 30. Consumers must keep up with retention. For local inspection use a protected, consistent database backup and query the following fields.

```sql
SELECT id, occurred_at, action, user_id
FROM oath_events
ORDER BY id DESC
LIMIT 100;
```

No public event endpoint is mounted. The local table is mutable by database administrators. Use an independently protected destination if you need tamper-resistant retention.
