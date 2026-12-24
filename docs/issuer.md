# OAuth authorization server

Let registered public clients request a user’s ID and display name through [hosted sign-in](hosted-ui.md) and explicit consent. This experimental flow uses the `profile` scope and opaque tokens by default.

Enable the [OpenID Connect provider](openid-provider.md) for discovery and signed ID tokens. To sign users in through an external issuer, see [OpenID Connect](oidc.md).

## Enable the issuer

Add these fields to a [server configuration](../apps/server/README.md#configuration). With an empty or omitted client list, the issuer routes are absent.

```json
{
  "hostedUi": true,
  "oauthClients": [
    {
      "id": "notes",
      "name": "Notes",
      "redirectUri": "https://notes.example.org/oauth/callback"
    }
  ]
}
```

Register one exact callback per unique client ID. Use a full HTTPS URL with a path. Local development also accepts HTTP on localhost. Query strings, fragments and userinfo are disallowed. Use a dedicated callback without open redirects. Review registrations as trusted configuration and avoid reassigning IDs.

### Configure the proxy

Route `/oauth/*`, `/auth`, `/auth/*` and `/api/auth/*` to Oath on a single public origin. Use a separate trusted origin for the client. Keep unrelated scripts off the issuer origin. Disable logging of authorization query strings, tokens, request bodies and cookies. Apply traffic limits at the proxy. The existing password limits do not cover these endpoints.

### Embed the issuer

For embedded use, set `oath.Config.hosted_ui` and `oauth_clients` with `oath.OAuthClient { id, name, redirect_uri }`. Call `oath.install()` and `oath.mount`, reserve route IDs 1000–1049 and dispatch `oath.is_issuer_route(req.route_id)` to `oath.handle_issuer(req, config)` after checking the Host. Follow the [hosted UI integration](hosted-ui.md#embed-in-blood) for sign-in and provider callbacks.

## Choose an access token strategy

Each client defaults to an opaque access token with a five-minute lifetime. Pick this for immediate revocation on the next online check. For a resource server that must validate requests without contacting Oath, enable the [OpenID provider and signing keys](openid-provider.md#start-a-local-provider) and register a JWT client alongside your existing clients.

```json
{
  "hostedUi": true,
  "openidProvider": true,
  "oauthClients": [
    {
      "id": "admin",
      "name": "Administration",
      "redirectUri": "https://admin.example.org/callback"
    },
    {
      "id": "notes",
      "name": "Notes",
      "redirectUri": "https://notes.example.org/callback",
      "accessTokens": {
        "strategy": "jwt",
        "audience": "https://api.example.org",
        "lifetime": "2m"
      }
    }
  ]
}
```

- Use `opaque` or `jwt`. Both accept a whole number of seconds (`1s` through `300s`) or minutes (`1m` through `5m`). Expiry is capped by the parent session. A shorter lifetime also shortens any ID token issued in the same exchange.
- JWT clients require a trusted API origin as `audience`. Use HTTPS, or HTTP on localhost for development. Omit the path and trailing slash. The audience is fixed at registration. The consent screen shows it. A custom consent UI must echo the preview's `audience` on approval. Opaque clients omit it.
- In Blood, set `OAuthClient.access_tokens` to `oath.AccessTokens { strategy: "jwt", audience: "https://api.example.org", lifetime: "2m" }` and use the [signing handler](openid-provider.md#embed-and-verify). A plain OAuth request can get a JWT without requesting an ID token.
- Changing the policy blocks existing codes, refreshes and online lookups under the new configuration. Reauthorize the client. Restoring the previous settings can reactivate otherwise valid grants.

**Offline revocation window.** A locally verified JWT can remain valid until expiry after sign-out, refresh, replay detection or revocation. The current access token works at the usual profile or UserInfo endpoint, where the server checks its digest and live session. Refresh tokens always stay opaque and rotate. Restrict bearer tokens to the trusted API and issuer. An API holding one can also read the consented profile.

### Verify locally in Blood

Load public keys from the configured issuer's `/oauth/jwks` over a trusted connection. Cache the verifier and replace it as [keys rotate](openid-provider.md#rotate-keys). Never choose the issuer, key URL or expected audience from an incoming token.

```blood
let verifier = oath.access_verifier(jwks_json, oath.AccessRequirements {
    issuer: "https://auth.example.org",
    audience: "https://api.example.org",
    client_id: "notes",
})?
let claims = verifier.verify(bearer_token)?
```

Verification needs `std.sys.Clock` and synchronized clocks. Reject failures, including unknown keys. If refreshing keys, bound and rate-limit retries. Check the required scope as a complete space-delimited word and enforce application permissions for the issuer and subject. The `profile` scope alone grants no business permissions.

### Verify locally in another SDK

Use the [TypeScript](../clients/typescript/README.md#verify-jwt-access-tokens-offline), [Go](../clients/go/README.md#verify-jwt-access-tokens-offline), [.NET](../clients/dotnet/README.md#verify-jwt-access-tokens-offline) or [Rust](../clients/rust/README.md#verify-jwt-access-tokens-offline) verifier with a trusted public JWKS snapshot. Applications supply and refresh the snapshot. The SDKs accept the exact Oath header and claim set. A missing key, malformed token or mismatched claim fails verification. Keep the existing session middleware for cookie routes.

Run `mise run verify-access` to issue and refresh a real token, revoke it online, stop the issuer and run [the same checks](../contracts/access/check.py) in all four languages. The suite includes signed claim changes, retired keys and previous keys during rollover. Run `mise run verify-clients` to include the existing session contracts.

For other languages, configure a JWT library for [JWT access tokens](https://www.rfc-editor.org/rfc/rfc9068.html#section-4). Require the exact `at+jwt` type, RS256 signature from a trusted `kid`, matching `iss`, `aud` and `client_id`, nonempty `sub`, `jti` and `scope`, and `iat <= now < exp` with at most 300 seconds between issuance and expiry. Reject ID tokens. The payload is readable. It omits names and email. Custom fields require [explicit opt-in](#signed-subject-snapshots). Fetch [consented attributes](#share-selected-subject-fields) online when needed.

## Client flow

Generate a fresh state and PKCE verifier for each attempt. Keep them with the initiating browser session. Send the browser to `GET /oauth/authorize` with the URL-encoded parameters below. The client should exchange tokens from its backend. Cross-origin browser fetch is unsupported.

| Authorization field | Value |
| --- | --- |
| `response_type`, `scope` | `code` and `profile` |
| `client_id`, `redirect_uri` | Exact registered values |
| `state` | Unpredictable, nonempty, up to 512 bytes |
| `code_challenge_method` | `S256` |
| `code_challenge` | Unpadded base64url of the SHA-256 digest of the 43–128 character PKCE verifier |

### Handle the callback

The hosted UI keeps the public request in tab storage for up to ten minutes across sign-in. The user can allow or deny the request. The internal JSON endpoint `POST /oauth/consent` checks the origin, signed-in user and registration. Oath returns `code` or `error=access_denied` to the registered callback with `state` and `iss`. Invalid authorization requests fail locally.

Before exchange, verify the returned state and issuer against the original request. Reject missing, duplicate or mismatched values. Redeem the code within 120 seconds. Use form-encoded POSTs for token and revocation requests.

| Endpoint | Form fields |
| --- | --- |
| `POST /oauth/token` | `grant_type=authorization_code`, `client_id`, `redirect_uri`, `code`, `code_verifier` |
| `POST /oauth/token` | `grant_type=refresh_token`, `client_id`, `refresh_token` |
| `POST /oauth/revoke` | `client_id`, `token` containing the current access token or a refresh token |

### Read the profile

Call `GET /oauth/profile` with only `Authorization: Bearer ACCESS_TOKEN`. Check the returned `iss` and `client_id` before using `sub` and `name`. Never accept an access token as an Oath session or an ID token.

## Rotation and revocation

A token response contains `access_token`, `token_type` (`Bearer`), `expires_in` in seconds, `refresh_token` and `scope`. Access lasts at most five minutes. Refresh lasts only as long as the originating session.

Store the new pair atomically and serialize refresh operations. Each rotation replaces both tokens. A spent refresh token or a repeat exchange with a valid code and verifier inside the code lifetime revokes the whole grant. Concurrent refreshes can therefore leave both callers without access. Restart authorization after an ambiguous exchange.

Only digests are stored. Spent refresh digests remain for replay detection until the grant is deleted. Revoking a grant leaves the user's browser session intact. Signing out or revoking the session removes its grants. Profile lookups check the database every time, so revocation applies to the next online lookup after commit. In-flight requests can still complete.

Client removal blocks lookups while the registration is absent. Restoring the same registration can restore access to unexpired grants. Revoke outstanding grants before reusing a registration.

## Checks and limits

Run the [server checks](../CONTRIBUTING.md#standalone-server) and [PostgreSQL suite](storage.md#testing). With the CLI built, Playwright Chromium installed and `oauth4webapi` 3 available, test consent, exchange, refresh and revocation using an independent client.

```sh
node apps/server/hosted_smoke.cjs --issuer
```

The [replay model](../packages/oath/replay_tests.blood) covers two rotations under atomic writes. These tests do not establish standards certification or production readiness.

## Share selected subject fields

After configuring and provisioning an [employee schema](subjects.md#custom-subject-schemas), add a field list to the registered client in `oauthClients`.

```json
{
  "id": "notes",
  "name": "Notes",
  "redirectUri": "https://notes.example.org/cb",
  "subjectFields": ["employee.teamId", "employee.level"]
}
```

Choose up to 32 distinct `kind.field` names from user schemas. Startup rejects service fields, unknown names and duplicates. Blood clients set `OAuthClient.subject_fields`. Leave the list empty to disable sharing.

Request `profile oath:attributes` for OAuth or `openid profile oath:attributes` for OpenID Connect. The hosted consent page lists every configured field for that client. Approval covers the whole list. If you implement consent yourself, display the preview's `fields` and return the same array in the approval body. A stale or missing list fails. Changing the list or its order prevents existing codes and tokens from working under the new configuration. Restoring the old configuration can restore access for unexpired grants, so revoke them separately for permanent removal.

The profile or UserInfo response adds a single claim. For example, the OAuth response might contain the following data.

```json
{
  "iss": "https://auth.example.org",
  "client_id": "notes",
  "sub": "usr_example",
  "name": "Ada",
  "oath_attributes": {"employee.teamId": "T1", "employee.level": 3}
}
```

Oath reads stored user attributes on each lookup. Only matching fields appear, with their original JSON types. Clearing the record yields an empty object. An incompatible record fails the request. Check each field your application requires and handle missing values explicitly. Keep sensitive data out of consent labels and logs.

Ordinary scopes omit the claim. ID tokens never contain these fields. Refresh preserves the approved scope. The issuer uses the SQL records provisioned through the subject administrator, independently of any resolver supplied to embedded application code.

### Signed subject snapshots

With a JWT registration and a nonempty `subjectFields` list, set `jwtAttributes: true` on the client to include a snapshot in the access token. The default is false. For example, a registration using the employee schema can include these settings.

```json
{
  "id": "notes",
  "name": "Notes",
  "redirectUri": "https://notes.example.org/cb",
  "accessTokens": {"strategy":"jwt","audience":"https://api.example.org","lifetime":"2m"},
  "subjectFields": ["employee.teamId", "employee.level"],
  "jwtAttributes": true
}
```

Request `profile oath:attributes`. In the SDK options set `attributes: true` in TypeScript or Rust, `Attributes: true` in Go or .NET. The hosted page warns about offline disclosure. Custom consent pages must display the warning when the preview includes `snapshot: true` and return that flag, the audience and the exact fields on approval.

At exchange and refresh the issuer validates the stored record against its schema and copies only approved fields. The resulting `oath_attributes` map uses qualified names and JSON strings, booleans and safe integers. Oath rejects tokens larger than 3,500 characters and rolls back the exchange. Keep the field list small and avoid sensitive information. Anyone holding a JWT can read it. A snapshot can remain valid after a change, removal or sign-out until the token expires. Use a live lookup for current data.

| SDK | Signed fields | Value types |
| --- | --- | --- |
| TypeScript | `claims.oath_attributes` | string, number or boolean |
| Go | `claims.Attributes` | string, int64 or bool |
| .NET | `claims.Attributes` | JsonElement primitives |
| Rust | `claims.oath_attributes` | Attribute enum |

Treat missing fields as unavailable. Require the specific names and types your application expects before using them. Never convert arbitrary fields into roles.

## OAuth client SDKs

Use the [TypeScript](../clients/typescript/README.md#oauth-client), [Go](../clients/go/README.md#oauth-client), [.NET](../clients/dotnet/README.md#oauth-client) or [Rust](../clients/rust/README.md#oauth-client) OAuth client for the Blood Oath `profile` flow. Configure a trusted issuer, client ID and exact callback. Configure an audience only for JWT registrations. These helpers use the fixed Oath routes and work without OpenID discovery for opaque clients.

1. Create one client per registration. Start authorization and retain the pending object in a server-side session bound to that browser. Keep it in memory on the same process. It expires after ten minutes. Send only its authorization URL to the browser.
2. On callback, remove the pending object from the session. Pass the registered redirect URI plus the original query. Never derive the expected origin from request headers. The SDK checks the URI, state, issuer and code and sends the PKCE verifier only to the configured issuer. Restart after denial, a missing pending object or an ambiguous exchange. Never retry a code exchange.
3. Use profile lookup to check the current grant. Use JWT verification when the offline revocation window is acceptable. Verify the scope and apply application permissions separately. Neither flow grants application roles.
4. Keep tokens out of logs, cookies and URLs. Serialize refreshes per grant and save both new tokens atomically. Revoke the current grant and clear local state on logout. The issuer browser session is separate.

The OAuth client's JWT verifier checks discovery against the configured origin and exact JWKS path. It refuses redirects, limits each request to three seconds and caps responses at 64 KiB. It reuses public keys for one minute. A failed verification can trigger a reload, limited to one attempt per five seconds per client. During that interval a new key can be temporarily unrecognized. Publish overlapping keys before changing signers. An expired cache never authorizes requests during an outage.

Run `mise run verify-oauth` to exercise all four clients against disposable opaque and JWT registrations, then test discovery, redirects, bounded reloads and rollover. The manual [client flow](#client-flow) also describes the protocol for other languages.

## Protect a bearer route

The [Node.js](../clients/typescript/README.md#protect-a-bearer-route), [Go](../clients/go/README.md#protect-a-bearer-route), [ASP.NET Core](../clients/dotnet/README.md#protect-a-bearer-route) and [Axum](../clients/rust/README.md#protect-a-bearer-route) adapters use an offline verifier built from a trusted public key snapshot. Replace that snapshot when signing keys rotate. The OAuth client's automatic cache is separate. Require one Bearer credential per request. These routes never fall back to cookies. They return 401 and a Bearer challenge for invalid authentication. Check scopes and resource ownership in the application.

## Bind opaque grants to one resource

For a dedicated public client, set both `resource` (for example `https://tools.example.org/mcp`) and `resourceScopes` (for example `["mcp:list","mcp:read"]`). In Blood use `OAuthClient.resource` and `resource_scopes`. Use a simple path with unreserved segments and an exact URL. Each scope starts with `mcp:` followed by 1–64 unreserved characters. Omit both fields for the original profile and OpenID flows.

Supply the same single `resource` on authorization, code exchange and refresh. Request a nonempty subset of registered permissions. Approval must echo the preview audience. Refresh preserves the approved scope string. Registration changes invalidate online access under the changed configuration. These clients cannot request identity scopes, JWTs or subject fields. The profile and UserInfo endpoints reject their tokens.

An embedded API sharing the issuer database calls `oath.authenticate_resource(req, config, expected_uri)` on every request. Treat an absent grant as unauthorized and database failure as service unavailable. Check the returned scope words and enforce ownership using the grant's user ID. The issuer alone does not mount protected resource metadata or implement a tool server.
