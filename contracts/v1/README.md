# Blood Oath session contract v1

Call `GET /api/auth/get-session` on every protected request. The v1 [JSON Schema](session.schema.json) applies to the response. No URL prefix or version header is required.

| Oath result | Backend action |
| --- | --- |
| `200` with a valid session | Check the user’s permissions for the requested resource. |
| `200` with `null` | Treat as anonymous. Return `401` on private routes. |
| Timeout, malformed response or other status | Treat authentication as unavailable. Return `503`. |

## Request

Use the public Host configured in Oath. Supply only the `__Host-oath` cookie over a trusted connection. Its value is a bearer secret consisting of 64 lowercase hexadecimal characters. Keep this value out of URLs, logs and JSON. A client can return anonymous locally if the cookie is missing, malformed or ambiguous. Never use a session management ID as a credential.

## Response

A successful lookup returns HTTP 200 with `Content-Type: application/json` and `Cache-Control: no-store`. The body is JSON `null` for a missing, expired, revoked or unknown session. An authenticated response has this shape.

```json
{
  "user": {
    "id": "3128ed064a7b405b830ed4bb9eb54dec",
    "email": "ada@example.org",
    "name": "Ada"
  },
  "expires_at": 2000000000
}
```

Use the stable user ID to scope application data. Names and emails are profile fields. This response makes no assertion about verified email, roles or permissions. The expiry is UTC Unix time in seconds. Discard expired sessions even if a server returns one. Ignore unknown fields and expose only documented fields. Optional fields can be added. Breaking changes require a new contract and migration path.

## Failure and freshness

Never reuse the last successful result on failure. Treat non-200 statuses, redirects, transport failures, timeouts, wrong media types, invalid UTF-8, invalid JSON and schema violations as unavailable. The Node implementation imposes a 16 KiB body limit and a three-second default deadline including body reads. The [example backend](../../examples/node-api/app.ts) returns 401 for anonymous requests and 503 for unavailable authentication.

The [integration test](../../examples/node-api/integration.test.ts) checks authenticated and anonymous responses from the compiled Blood server against the schema and exercises revocation across independent clients.

## Try a protected endpoint

[Start Oath](../../apps/server/README.md#run-locally) with Docker or Blood using the default localhost configuration. Start one of the [Go](../../clients/go/README.md), [ASP.NET Core](../../clients/dotnet/README.md) or [Axum](../../clients/rust/README.md) examples in a second terminal. Each exposes `GET /me` on port 8080. Use a fresh test address and a private cookie jar.

```sh
base=http://localhost:8787
jar=$(mktemp)
curl -fsS -c "$jar" -H "Origin: $base" -H 'Content-Type: application/json' \
  -d '{"name":"Ada","email":"ada-client@example.org","password":"example passphrase"}' \
  "$base/api/auth/sign-up/email"
curl -i -b "$jar" http://localhost:8080/me
```

Expect the user’s profile. In the same terminal, sign out and send the old cookie again. Expect `401`.

```sh
curl -fsS -b "$jar" -H "Origin: $base" -X POST "$base/api/auth/sign-out"
curl -i -b "$jar" http://localhost:8080/me
rm "$jar"
```

## Deploy a backend

Localhost cookies can cross ports. Use a single public origin behind a reverse proxy in a deployed application. Configure the public origin and optional direct endpoint from trusted server settings. The endpoint defaults to the public origin. Use HTTPS for remote connections. A direct HTTP endpoint is supported only on loopback. Keep resource ownership checks and protection against cross-site writes in your application.

## Test a client

The [contributor guide](../../CONTRIBUTING.md) covers tests for all four SDKs. The [shared harness](check_client.py) starts each of the three middleware examples against a temporary native Oath server. It then substitutes controlled upstream responses to check cookie isolation, redirect rejection, schema validation, body limits, deadlines and failure handling. The Node client has its own unit and integration suites.
