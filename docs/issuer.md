# OAuth authorization server

Let registered public clients request a user’s ID and display name through [hosted sign-in](hosted-ui.md) and explicit consent. This experimental flow uses the `profile` scope and opaque tokens.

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

For embedded use, set `oath.Config.hosted_ui` and `oauth_clients` with `oath.OAuthClient { id, name, redirect_uri }`. Call `oath.install()` and `oath.mount`, reserve route IDs 1000–1045 and dispatch `oath.is_issuer_route(req.route_id)` to `oath.handle_issuer(req, config)` after checking the Host. Follow the [hosted UI integration](hosted-ui.md#embed-in-blood) for sign-in and provider callbacks.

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

Only digests are stored. Spent refresh digests remain for replay detection until the grant is deleted. Revoking a grant leaves the user's browser session intact. Signing out or revoking the session removes its grants. Profile lookups check the database every time, so there is no local token-verification window after commit. In-flight requests can still complete.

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
