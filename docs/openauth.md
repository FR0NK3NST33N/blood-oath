# Blood Oath and OpenAuth

Both projects can host sign-in and issue OAuth tokens. Choose based on how your application validates access.

- **Blood Oath** checks opaque credentials against the database on each lookup. Use it for [live session checks](../contracts/v1/README.md) or an embedded Blood service.
- **[OpenAuth](https://openauth.js.org/docs/)** encodes [application-defined subjects](https://openauth.js.org/docs/subject/) in signed JWTs that clients can verify locally.

## Integration options

| Capability | Blood Oath | OpenAuth |
| --- | --- | --- |
| Deployment | Embedded Blood library or standalone native service | [Embedded or standalone](https://github.com/anomalyco/openauth), including Node.js, Bun, Lambda and Workers |
| Hosted screens | [Optional account UI](hosted-ui.md) with three themes, recovery, MFA and passkeys | [Themeable components](https://openauth.js.org/docs/issuer/) for selection, password and code flows |
| Providers | Google, GitHub, Microsoft, Discord, Apple, generic OIDC and custom providers | [Broader built-in catalog](https://openauth.js.org/docs/issuer/), including Slack, Twitch and Spotify |
| Identity | Typed [user and service capabilities](subjects.md) in Blood | [Application-defined subject schemas](https://openauth.js.org/docs/subject/) |
| OAuth issuer | [Public clients](issuer.md), authorization code with required S256 PKCE and optional [OpenID Connect issuance](openid-provider.md) | [OAuth client and issuer](https://openauth.js.org/docs/client/) with code exchange and optional PKCE |
| Token validation | Opaque access tokens with online profile checks | [JWT access tokens](https://openauth.js.org/docs/subject/) verified by client code |
| Refresh replay | Immediate grant revocation on reuse, tied to browser session lifetime | [Configurable reuse and retention windows](https://openauth.js.org/docs/issuer/) |
| Storage | [SQLite and PostgreSQL](storage.md) | [Key-value adapters](https://openauth.js.org/docs/), including memory, DynamoDB and Cloudflare KV |
| Consumers | TypeScript, Go, .NET and Rust session clients. Independent OAuth client tested | [JavaScript client](https://openauth.js.org/docs/client/) and OAuth-compatible clients |

## Blood Oath limits

Blood Oath is experimental. Its [OIDC adapter](oidc.md) signs users in through an external issuer. The [OpenID provider](openid-provider.md) issues signed ID tokens for sign-in while access tokens still require online checks. See the [roadmap](../ROADMAP.md) for ongoing work.

For machine access and auditing, see [scoped API keys](api-keys.md) and [authentication events](events.md).
