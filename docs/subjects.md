# User and service subjects

Use `oath.authenticate_subject(req)` for endpoints that accept either a user or a machine. Keep `oath.authenticate(req)` and `oath.CurrentUser` for endpoints that require a user session. In the [projects example](../examples/blood-api/main.blood), both kinds can call `GET /api/whoami`. Only users can own projects.

## Embedded Blood

Run `oath.install()` to add the service tables. The application chooses which identity providers to trust. Bind the Oath layer at the request boundary and pass the capability to business logic.

```blood
priv fn whoami() -> http.Response needs { oath.CurrentSubject } {
    http.Response.json(200, oath.CurrentSubject.subject().info())
}

priv fn identify(req: http.Request) -> http.Response needs { sql.Db, std.sys.Clock } {
    let result = try oath.authenticate_subject(req)
    if result is .Err(oath.Error.InvalidSession) { return http.Response.status_json(401) }
    let .Ok(principal) = result else { return http.Response.status_json(503) }
    provide { oath.AuthenticatedSubject(principal) } {
        return whoami().with_header("Cache-Control", "no-store")
    }
}
```

Match `oath.CurrentSubject.subject()` on `.User(user)` and `.Service(account)` to apply your own permissions. Use the kind and stable ID for ownership checks. Names can repeat. The public subject is data. The Oath layer requires a principal with private fields returned by authentication. The existing `oath.Authenticated` layer supplies both capabilities for a validated user.

Provide `oath.ManageServices` only in trusted provisioning code. With database, clock and random capabilities, call `oath.ServiceAdmin.create(name)`, `issue(id, seconds)` or `disable(id)`. Session lifetimes range from 1 to 3600 seconds. Anyone with direct write access to the authentication database is inside this trust boundary.

## Standalone server

Use the same working directory, config and database environment as the server. The CLI accesses SQLite or PostgreSQL directly. There are no HTTP administration routes. The following example assumes the default local server and database. Add `--config FILE.json` to each command for a configured deployment.

```sh
id=$(bin/oath service create Indexer)
token=$(bin/oath service issue "$id")
printf 'Authorization: Bearer %s\n' "$token" |
  curl -fsS -H @- http://localhost:8787/api/auth/get-subject
unset token
bin/oath service disable "$id"
```

The CLI prints the token once. It expires after 15 minutes. Keep shell tracing off and protect stdout and authorization headers. Only a digest is stored. Disabling a service permanently invalidates all its sessions and prevents further issuance. [Audit events](events.md) record these operations. For longer-lived credentials with explicit permissions, see [scoped API keys](api-keys.md).

## HTTP lookup

Send either the `__Host-oath` cookie or the service bearer token to `GET /api/auth/get-subject`. Forward only the chosen credential over a trusted connection. Check each protected request and fail closed on transport or response errors.

- A valid request returns HTTP 200 with a minimal record such as `{"kind":"service","id":"svc_…","name":"Indexer"}`. User records have the same fields and `kind: "user"`.
- Missing, invalid, expired, disabled or mixed credentials return HTTP 200 with JSON `null`. Repeated Authorization or Cookie headers and duplicate Oath cookies are rejected.
- Storage failures return HTTP 503. Responses use `Cache-Control: no-store`.
- The existing `/api/auth/get-session` endpoint and session SDKs continue to use user cookies only.
