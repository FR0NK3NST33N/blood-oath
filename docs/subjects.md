# User and service subjects

Choose the credentials each endpoint accepts. In the [projects example](../examples/blood-api/main.blood), only users can own projects.

| Route | Accepted credentials | Blood call |
| --- | --- | --- |
| `/api/projects` | User session | `oath.authenticate(req)` |
| `/api/whoami` | User session or service token | `oath.authenticate_subject(req)` |
| `/api/machine/status` | [API key](api-keys.md) with `status:read` | `oath.authenticate_key(req)` |

## Custom subject schemas

Add `plugins.subjects` to [your configuration](configuration.md#select-plugins) to associate one typed set of fields with an authenticated user or service. Use stable identifiers to look up business records in your application. The application still decides what that identity can do.

```json
{
  "plugins": {
    "subjects": [
      {
        "kind": "employee",
        "fields": [
          { "name": "teamId" },
          { "name": "level", "kind": "integer" },
          { "name": "active", "kind": "boolean", "required": false }
        ]
      },
      {
        "kind": "worker",
        "source": "service",
        "fields": [{ "name": "region" }]
      }
    ]
  }
}
```

Each kind has one source, `user` by default. A service schema enables the services dependency. Declare at most 32 unique kinds with 1–32 fields each. Names start with an ASCII letter and contain up to 64 letters, digits or underscores. The kind names `user` and `service` are reserved. Strings default to required and can contain up to 512 bytes. Integers must fit the JavaScript safe integer range. Null, arrays, nested objects, unknown fields, duplicate properties and missing required values are rejected.

### Provision trusted attributes

Save the following as `employee.json` on the administrative host. All these fields are visible to the identity owner. Keep secrets out of this file.

```json
{"kind":"employee","properties":{"teamId":"T1","level":3,"active":true}}
```

Use the same configuration as the server and an existing user's ID. Setting a record replaces the previous record atomically. Provisioning and clearing write audit events without copying the properties into the audit stream.

```sh
bin/oath subject set user "$user_id" employee.json --config oath.json
# To remove the custom fields later
bin/oath subject clear user "$user_id" --config oath.json
```

For a worker, use `service` instead of `user` and a payload matching the worker schema. There is no public write route. The JSON supplied at registration cannot assign a subject kind.

### Read a resolved identity

Use `GET /api/auth/get-identity` with a user session cookie or service bearer token. The existing `get-subject` and session contracts stay unchanged.

```json
{
  "subject": {"kind":"user","id":"usr_example","name":"Ada"},
  "attributes": {"kind":"employee","properties":{"teamId":"T1","level":3,"active":true}}
}
```

An authenticated owner without assigned fields receives `attributes: null`. Invalid or ambiguous credentials return 401. Storage errors and assigned data that no longer matches the configured schema return 503. Re-provision or clear incompatible records after changing a schema. Removing all schemas disables the route and retains the records. Request handlers must enforce their required kind and permissions even when authentication succeeds.

### Supply a resolver in Blood

Set `oath.Plugins.subjects` to a vector of `oath.SubjectSchema` values and call `oath.install(config.plugins)?`. In a matched, host-validated handler, use the built-in resolver or provide your own implementation of `oath.SubjectResolver` that looks up properties by the verified owner kind and ID.

```blood
if req.route_id == oath.IDENTITY_ROUTE {
    provide { oath.StoredSubjects } {
        return oath.handle_identity(req, config.plugins)
    }
}
```

For business logic, call `oath.resolve_identity(principal, config.plugins)?` with the principal from `oath.authenticate_subject(req)?`. The resolver supplies attributes only. The authenticated subject remains the source of the owner ID. Scope `oath.ManageSubjects(config.plugins.clone())` and `oath.SubjectAdmin` to trusted provisioning code.

## Embedded Blood

Run `oath.install()` for the compatibility defaults, or enable `services` and pass `config.plugins` to `oath.install` for an [explicit selection](configuration.md#select-plugins). The application chooses which identity providers to trust. Bind the Oath layer at the request boundary and pass the capability to business logic.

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

### Provision services in Blood

Provide `oath.ManageServices` only in trusted provisioning code. With database, clock and random capabilities, call `oath.ServiceAdmin.create(name)`, `issue(id, seconds)` or `disable(id)`. Session lifetimes range from 1 to 3600 seconds. Anyone with direct write access to the authentication database is inside this trust boundary.

## Standalone server

[Build the CLI](../apps/server/README.md#run-locally) and use the same working directory, config and database environment as the server. The CLI accesses SQLite or PostgreSQL directly. There are no HTTP administration routes. The following example assumes the default local server and database. Add `--config FILE.json` to each command for a configured deployment.

Create a test service and look up its identity. Keep shell tracing off. The token appears only once and expires in 15 minutes.

```sh
id=$(bin/oath service create Indexer)
token=$(bin/oath service issue "$id")
printf 'Authorization: Bearer %s\n' "$token" |
  curl -fsS -H @- http://localhost:8787/api/auth/get-subject
unset token
```

Expect a service record with the ID you created.

```text Output
{"kind":"service","id":"svc_…","name":"Indexer"}
```

When finished, permanently disable the test service. This invalidates all its sessions and keys and blocks new ones.

```sh
bin/oath service disable "$id"
```

Protect stdout and authorization headers. Oath stores only a token digest.

[Audit events](events.md) record these operations. For longer-lived credentials with explicit permissions, see [scoped API keys](api-keys.md).

## HTTP lookup

Send either the `__Host-oath` cookie or the service bearer token to `GET /api/auth/get-subject`. Forward only the chosen credential over a trusted connection. Check each protected request and fail closed on transport or response errors.

- A valid request returns HTTP 200 with the subject record. User records have the same fields and `kind: "user"`.
- Missing, invalid, expired, disabled or mixed credentials return HTTP 200 with JSON `null`. Repeated Authorization or Cookie headers and duplicate Oath cookies are rejected.
- Storage failures return HTTP 503. Responses use `Cache-Control: no-store`.
- The existing `/api/auth/get-session` endpoint and session SDKs continue to use user cookies only.

## Share fields with another app

A schema alone grants no OAuth client access. [Choose fields for each registered client](issuer.md#share-selected-subject-fields) and request explicit consent to share them through OAuth profile or OpenID UserInfo. [Signed access token snapshots](issuer.md#signed-subject-snapshots) require separate opt-in.
