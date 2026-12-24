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

## Moving from OpenAuth

Blood Oath is not a drop-in replacement for the OpenAuth SDK. Register the application as a public client, use authorization code with S256 PKCE and update its issuer and callback settings. Choose online [profile](issuer.md) or [UserInfo](openid-provider.md) checks, or update local verification for Oath’s audience, client ID, token type and claims. Signed OIDC ID tokens identify a login and cannot be used as API access tokens. Plan for fresh sign-ins and map subject properties explicitly. The two projects do not share database records, token formats or plugin APIs.

Applications that previously consumed custom JWT properties can [request selected fields](issuer.md#share-selected-subject-fields) and validate the nested `oath_attributes` object on a live lookup or explicitly enable [signed snapshots](issuer.md#signed-subject-snapshots). Keep `iss` and `sub` as the stable identity.

### Migrate one application

Run `mise run oauth-demo` to start the [Notes example](../examples/oauth-client/README.md) with a disposable Blood Oath issuer. The [backend](../examples/oauth-client/app.mjs) demonstrates both live and local checks. Use a separate test registration before moving an application.

1. Register an exact callback and choose opaque tokens or a JWT audience. Keep existing OpenAuth credentials and Oath credentials separate. Use a distinct callback during a staged rollout.
2. Replace authorization with [the SDK flow](issuer.md#oauth-client-sdks). Bind the pending request to the initiating browser. Exchange the full callback once. Reauthenticate users with Blood Oath.
3. Map each existing account to a new issuer and subject using a trusted migration record or proof of both identities. A matching email alone is insufficient. Provision any required [subject schema](subjects.md#custom-subject-schemas) and fail closed on missing fields.
4. Replace API verification with a live grant lookup or [bearer middleware](issuer.md#protect-a-bearer-route). Keep the expected issuer, audience, client and permissions specific to each route. Never retry a rejected token against a different issuer.
5. Serialize refreshes, test logout and key rotation, then retire the old integration once existing sessions have drained. For rollback, restore the old sign-in entry point and require a new login. Tokens cannot be converted between issuers.

## Blood Oath limits

Blood Oath is experimental. Its [OIDC adapter](oidc.md) signs users in through an external issuer. The [OpenID provider](openid-provider.md) issues signed ID tokens for sign-in and can sign short-lived API access tokens. See the [roadmap](../ROADMAP.md) for ongoing work.

For machine access and auditing, see [scoped API keys](api-keys.md) and [authentication events](events.md).
