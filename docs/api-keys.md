# Scoped API keys

Give each machine a [service account](subjects.md) and issue a separate key for each workload. Only routes that explicitly accept API keys can use them. User sessions, general service sessions and API keys have separate authentication paths.

If using an [explicit plugin selection](configuration.md#select-plugins), enable `apiKeys` on the server and CLI. This includes service accounts.

## Provision a key

Use Bash and the [compiled CLI](../apps/server/README.md#run-locally) in the server’s working directory. The CLI writes directly to the database. For custom deployments, append `--config FILE.json` to each CLI command.

**Keep shell tracing off.** Creation and rotation print the ID and secret once. Save the secret in a secret manager and redact Authorization headers.

```bash
service=$(bin/oath service create Monitor)
read -r id token < <(bin/oath key create "$service" status:read,reports:read)
printf 'Authorization: Bearer %s\n' "$token" |
  curl -fsS -H @- http://localhost:8787/api/auth/get-api-key
bin/oath key list "$service"
```

The lookup should return the key ID, service ID, scopes and expiry. Oath stores only a digest of the secret. CLI keys last 90 days. Embedded callers can choose 1 to 31,536,000 seconds.

### Choose scopes

Choose 1 to 32 unique, comma-separated scopes. Each accepts up to 64 lowercase ASCII letters, digits, dots, colons, hyphens or underscores. The full list is limited to 1,024 bytes. Matching is exact. There are no wildcards or implied scopes.

## Check a request

In Blood, call `oath.authenticate_key(req)` at the request boundary. Return 401 for `InvalidSession` and 503 for storage failure. On success, provide `oath.AuthenticatedKey(principal)` around the protected handler. The [projects example](../examples/blood-api/main.blood) uses this pattern for `GET /api/machine/status`.

```blood
priv fn machine_status() -> http.Response needs { oath.CurrentKey } {
    if !oath.CurrentKey.allows("status:read") { return http.Response.status_json(403) }
    http.Response.json(200, oath.CurrentKey.info().service_id)
}
```

### Check from another backend

Other backends can forward the bearer header alone to `GET /api/auth/get-api-key` over a trusted connection. Validate the response on every request. A successful lookup returns HTTP 200 with these fields.

```json
{
  "id": "key_…",
  "service_id": "svc_…",
  "scopes": ["status:read", "reports:read"],
  "expires_at": 1800000000
}
```

Missing, invalid, expired, revoked or mixed credentials return HTTP 200 with JSON `null`. Database failures return 503. Fail closed on errors and never cache the result. Check the exact required scope and the service's access to the resource. The application owns those decisions.

## Rotate or revoke

Rotation replaces the ID and secret in one transaction, preserving the service and scopes. The old key stops working immediately. For a staged rollout, create a second key, deploy it and then revoke the original. Disabling a service revokes all its keys and sessions.

```bash
read -r new_id new_token < <(bin/oath key rotate "$id")
unset token
```

To retire the replacement key, revoke it in the same shell.

```bash
bin/oath key revoke "$new_id"
unset new_token
```

## Inspect usage

`key list` returns public metadata including revoked and expired keys. Times are Unix seconds. A zero `last_used_at` means no recorded use. Each successful validation increments `uses`, including introspection and requests the application later denies. This requires a database write per validation. Key metadata remains after expiry for operator review.

## Provision keys in Blood

Embedded provisioning code can provide `oath.ManageKeys` and call `oath.KeyAdmin.create(service_id, scopes, seconds)`, `rotate(id, seconds)`, `revoke(id)` and `list(service_id)`. Keep this capability outside request handlers. [Audit events](events.md) record creation, rotation and revocation.
