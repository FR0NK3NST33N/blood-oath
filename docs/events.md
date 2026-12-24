# Authentication events

The embedded library and standalone server record authentication actions in the database table `oath_events`. Each row has a monotonic `id`, Unix time in seconds (`occurred_at`), a fixed `action`, and an internal `user_id`. For `service.*` events this field contains a service ID prefixed with `svc_`. Consumers should distinguish these from user IDs. For `api_key.*` events it contains the public `key_` ID. Rejected passwords have an empty user ID. There is no payload field for names, addresses, credentials, cookies, request bodies or provider responses. Protect access to the database since user IDs still connect activity to accounts.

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

With the layer in scope, call `oath.dispatch_events(cursor)?` and persist its return value after each successful page. An unchanged cursor means there are no new events. A failed callback leaves the caller's cursor unchanged. Use event IDs for deduplication because the next attempt can replay events. See the [tests](../packages/oath/events_tests.blood).

## Retention and access

Embedded applications choose when to call `oath.purge_events_before(unix_seconds)`. The standalone server removes older records on startup and during cleanup. Configure `auditRetentionDays` from 1 to 3650 in server JSON. The default is 30. Consumers must keep up with retention. For local inspection use a protected, consistent database backup and query the following fields.

```sql
SELECT id, occurred_at, action, user_id FROM oath_events ORDER BY id DESC LIMIT 100;
```

No public event endpoint is mounted. The local table is mutable by database administrators. Use an independently protected destination if you need tamper-resistant retention.
