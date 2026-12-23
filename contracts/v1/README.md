# Blood Oath session contract v1

This contract describes the existing `GET /api/auth/get-session` endpoint. The version applies to the document and [JSON Schema](session.schema.json). There is no version prefix or negotiation header. Future optional fields are additive. A breaking change requires a separate contract and migration path.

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

Use the stable user ID to scope application data. Names and emails are profile fields. This response makes no assertion about verified email, roles or permissions. The expiry is UTC Unix time in seconds. Discard expired sessions even if a server returns one. Ignore unknown fields and expose only the documented fields.

## Failure and freshness

Check each protected request with a fresh lookup. Never reuse the last successful result on failure. Treat non-200 statuses, redirects, transport failures, timeouts, wrong media types, invalid UTF-8, invalid JSON and schema violations as unavailable. The Node implementation imposes a 16 KiB body limit and a three-second default deadline including body reads. The [example backend](../../clients/typescript/sample/app.ts) returns 401 for anonymous requests and 503 for unavailable authentication.

The [integration test](../../clients/typescript/test/integration.test.ts) checks authenticated and anonymous responses from the compiled Blood server against the schema and exercises revocation across independent clients.
