# Blood Oath and OpenAuth

Both projects can host sign-in and issue OAuth tokens. Choose based on how your application validates access.

- **Blood Oath** defaults to online validation and supports [per-client JWT access tokens](issuer.md#choose-an-access-token-strategy). Use it for [live session checks](../contracts/v1/README.md) or an embedded Blood service.
- **[OpenAuth](https://openauth.js.org/docs/)** encodes [application-defined subjects](https://openauth.js.org/docs/subject/) in signed JWTs that clients can verify locally.

## Integration options

| Capability | Blood Oath | OpenAuth |
| --- | --- | --- |
| Deployment | Embedded Blood library or standalone native service | [Embedded or standalone](https://github.com/anomalyco/openauth), including Node.js, Bun, Lambda and Workers |
| Hosted screens | [Optional account UI](hosted-ui.md) with three themes, recovery, MFA and passkeys | [Themeable components](https://openauth.js.org/docs/issuer/) for selection, password and code flows |
| Providers | Google, GitHub, Microsoft, Discord, Apple, generic OIDC and custom providers | [Broader built-in catalog](https://openauth.js.org/docs/issuer/), including Slack, Twitch and Spotify |
| Identity | [Custom subject fields](subjects.md#custom-subject-schemas), typed user and service capabilities | [Application-defined subject schemas](https://openauth.js.org/docs/subject/) |
| OAuth issuer | [Public clients](issuer.md), authorization code with required S256 PKCE and optional [OpenID Connect issuance](openid-provider.md) | [OAuth client and issuer](https://openauth.js.org/docs/client/) with code exchange and optional PKCE |
| Token validation | Opaque by default, optional RS256 JWTs with [offline verification](issuer.md#verify-locally-in-another-sdk) in Blood and all four SDKs | [JWT access tokens](https://openauth.js.org/docs/subject/) verified by client code |
| Refresh replay | Replay revokes the grant online. Offline JWTs remain valid until expiry | [Configurable reuse and retention windows](https://openauth.js.org/docs/issuer/) |
| Storage | [SQLite and PostgreSQL](storage.md), optional [Redis rate counters](storage.md#optional-redis-rate-limits) | [Key-value adapters](https://openauth.js.org/docs/), including memory, DynamoDB and Cloudflare KV |
| Consumers | TypeScript, Go, .NET and Rust [OAuth clients](issuer.md#oauth-client-sdks), session middleware and JWT verifiers | [JavaScript client](https://openauth.js.org/docs/client/) and OAuth-compatible clients |

## Keep the OpenAuth client

Blood Oath has an optional server adapter for **`@openauthjs/openauth@0.4.3`**. An existing server-side JavaScript app using authorization code with S256 PKCE can keep the published client and its subject validators. The adapter runs in Blood and adds no Node dependency to the server. It does not run OpenAuth issuer code.

### Register the application

[Create the signing key and configure the provider](openid-provider.md#start-a-local-provider). Add the following settings to your server configuration. Replace the callback with your application's exact URI.

```json
{
  "hostedUi": true,
  "openidProvider": true,
  "plugins": { "openAuth": { "enabled": true } },
  "oauthClients": [
    {
      "id": "notes",
      "name": "Notes",
      "redirectUri": "https://notes.example.org/cb",
      "compatibility": "openauth",
      "accessTokens": { "strategy": "jwt", "audience": "notes", "lifetime": "5m" },
      "subjectType": "user",
      "subjectIdField": "userID"
    }
  ]
}
```

Merge `openAuth` into your existing plugin selection. Explicit selections leave omitted machine plugins disabled. Embedded applications set `Plugins.open_auth.enabled`, register the client, supply [signing keys](openid-provider.md#embed-and-verify), and dispatch issuer routes to `handle_openid`. Reserve IDs 1000–1049.

Proxy these additional routes to Blood Oath on the configured issuer origin alongside the [hosted routes](issuer.md#configure-the-proxy). They are absent until enabled. Use a dedicated issuer origin if the root paths are already in use.

| Endpoint | Behavior |
| --- | --- |
| `GET /authorize` | Registered OpenAuth clients, code + S256 PKCE, state and exact redirect |
| `POST /token` | Form-encoded exchange or rotating refresh |
| `GET /.well-known/oauth-authorization-server` | Compatibility endpoints and public key URL |
| `GET /.well-known/jwks.json` | Active and overlapping public keys |

### Use the published SDK

```ts
import { createClient } from "@openauthjs/openauth/client";
import { createSubjects } from "@openauthjs/openauth/subject";
import * as v from "valibot";

const client = createClient({ issuer: "https://auth.example.org", clientID: "notes" });
const subjects = createSubjects({ user: v.object({ userID: v.string() }) });
const redirect = "https://notes.example.org/cb";
const { url, challenge } = await client.authorize(redirect, "code", { pkce: true });
```

Save the challenge in the initiating browser's server-side session. Send only `url` to the browser. In the callback, consume the challenge once, require the exact callback URI, reject errors and duplicate parameters, and compare `state` and `iss` with the stored state and expected issuer. Then exchange and validate.

```ts
const result = await client.exchange(code, redirect, challenge.verifier);
if (result.err) throw result.err;
const verified = await client.verify(subjects, result.tokens.access);
if (verified.err || verified.aud !== "notes") throw new Error("Invalid access");
const id = verified.subject.properties.userID;
```

**Always check the audience.** This SDK version validates the issuer and subject schema but returns the audience for the application to check. Each compatibility registration requires its own client ID as audience. Native resource-server JWTs use a different type and audience. Keep the two verification paths separate.

### Map subject properties

The defaults produce `type: "user"`, `mode: "access"`, `sub: "user:<Oath user ID>"` and `properties: { userID: "<Oath user ID>" }`. Change `subjectType` and `subjectIdField` to match your schema. The ID always comes from the authenticated Oath user.

For additional scalar properties, configure and provision [trusted user attributes](subjects.md#custom-subject-schemas). Add `"subjectFields": ["employee.team"], "jwtAttributes": true` to the client. The SDK sends no scope, so the hosted page previews the configured list and requests consent for the snapshot. The token exposes `properties.team`. Duplicate property names and collisions with the ID field are rejected. Missing values are omitted. Keep mandatory checks in your application's subject validator. The issuer does not execute arbitrary JavaScript schemas.

### Compatibility limits

- Version 0.4.3 needs `{ pkce: true }` on `authorize`. Requests without S256, implicit tokens, custom scopes and unregistered providers are rejected. A supported social provider hint puts that choice first. It does not enforce a login method or silently redirect the browser.
- Access tokens are signed snapshots lasting at most five minutes. Refresh without a client ID resolves the original registration from the digest of the submitted token. Reuse revokes the family. Serialize refresh and persist both replacements together, including `verified.tokens` after automatic refresh.
- Use `/oauth/revoke` with the registered `client_id` and current token to revoke online. Offline verification can still succeed until expiry. The native profile, UserInfo and bearer middleware do not accept compatibility JWTs.
- The published SDK caches its public keys for the life of the client. [Publish overlapping keys](openid-provider.md#rotate-keys) and recreate long-lived clients before switching signers. The test uses a fresh SDK instance to verify old and new tokens during rollover.
- Tested with the server-side SDK. Browser-only cross-origin exchange, issuer plugin imports, custom provider code, old sessions, password hashes and storage formats are outside this adapter.

Run `mise run verify-openauth` for the [unmodified SDK tests](../contracts/openauth/check.mjs). With Playwright and Chromium installed, run `python3 -B contracts/openauth/check.py --browser` for the provider hint and hosted consent flow. That test signs in by password using disposable data. It does not contact Google or GitHub.

## Moving from OpenAuth

To switch to native Blood Oath endpoints instead, register the application as a public client, use authorization code with S256 PKCE and update its issuer and callback settings. Choose online [profile](issuer.md) or [UserInfo](openid-provider.md) checks, or update local verification for Oath’s audience, client ID, token type and claims. Signed OIDC ID tokens identify a login and cannot be used as API access tokens. Plan for fresh sign-ins and map subject properties explicitly. The two projects do not share database records, token formats or plugin APIs.

Applications that previously consumed custom JWT properties can [request selected fields](issuer.md#share-selected-subject-fields) and validate the nested `oath_attributes` object on a live lookup or explicitly enable [signed snapshots](issuer.md#signed-subject-snapshots). Keep `iss` and `sub` as the stable identity.

### Switch the client imports

For a Node.js backend using this adapter, you can also switch the two imports while keeping your Standard Schema validators.

```ts
import { createClient } from "blood-oath/client";
import { createSubjects } from "blood-oath/subject";
```

The [typed example](../contracts/openauth/types.ts) uses Valibot. The compatibility client supports code authorization, exchange, refresh and verification. It always uses S256, checks the configured audience and caches keys for up to a minute. Keep checking callback state and storing rotated tokens as described above. Handle failures via `result.err` instead of relying on OpenAuth error classes. This subset targets the Blood Oath adapter only. The native `blood-oath` imports remain available for other registrations.

### Migrate one application

Run `mise run oauth-demo` to start the [Notes example](../examples/oauth-client/README.md) with a disposable Blood Oath issuer. The [backend](../examples/oauth-client/app.mjs) demonstrates both live and local checks. Use a separate test registration before moving an application.

1. Register an exact callback and choose opaque tokens or a JWT audience. Keep existing OpenAuth credentials and Oath credentials separate. Use a distinct callback during a staged rollout.
2. Replace authorization with [the SDK flow](issuer.md#oauth-client-sdks). Bind the pending request to the initiating browser. Exchange the full callback once. Reauthenticate users with Blood Oath.
3. Map each existing account to a new issuer and subject using a trusted migration record or proof of both identities. A matching email alone is insufficient. Provision any required [subject schema](subjects.md#custom-subject-schemas) and fail closed on missing fields.
4. Replace API verification with a live grant lookup or [bearer middleware](issuer.md#protect-a-bearer-route). Keep the expected issuer, audience, client and permissions specific to each route. Never retry a rejected token against a different issuer.
5. Serialize refreshes, test logout and key rotation, then retire the old integration once existing sessions have drained. For rollback, restore the old sign-in entry point and require a new login. Tokens cannot be converted between issuers.

### Prepare user attributes offline

For one source issuer and one destination deployment, export the trusted user subjects you want to migrate into `subjects.json`. This helper expects the default `user` and `userID` shape. It accepts stable IDs made of ASCII letters, digits, dots, underscores, tildes and hyphens.

```json
[{"type":"user","properties":{"userID":"legacy-42","team":"alpha"}}]
```

Independently approve each link to an existing Oath account and save `links.json`. Keep both files private. The tool trusts these links and cannot prove account ownership.

```json
[{"userID":"legacy-42","oathUserId":"0123456789abcdef0123456789abcdef"}]
```

From the repository root, select an existing [user schema](subjects.md#custom-subject-schemas) and list the fields to copy. Only select nonsecret attributes the user may see.

```sh
python3 scripts/map-openauth.py subjects.json links.json review employee team
```

The helper requires a one-to-one match across both files and a fresh output directory. It writes one JSON file per Oath ID with only the selected properties. Review the files against your configured schema. Back up current attributes before applying each approved file because `subject set` replaces the entire record.

```sh
user_id=0123456789abcdef0123456789abcdef
bin/oath subject set user "$user_id" "review/$user_id.json" --config oath.json
```

The CLI validates the schema at write time. Each update commits separately. Use the approved links to update application records separately, retaining issuer context. Passwords, sessions and provider accounts stay with their original issuer.

## Blood Oath limits

Blood Oath is experimental. Its [OIDC adapter](oidc.md) signs users in through an external issuer. The [OpenID provider](openid-provider.md) issues signed ID tokens for sign-in and can sign short-lived API access tokens. See the [roadmap](../ROADMAP.md) for ongoing work.

For machine access and auditing, see [scoped API keys](api-keys.md) and [authentication events](events.md).
