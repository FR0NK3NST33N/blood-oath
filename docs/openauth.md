# Blood Oath and OpenAuth

Both projects can host a sign-in experience and issue OAuth tokens. The largest design difference is how an application validates access. Blood Oath looks up an opaque credential against current database state. OpenAuth encodes application-defined subjects in JWT access tokens. See the [OpenAuth overview](https://openauth.js.org/docs/) and [subject reference](https://openauth.js.org/docs/subject/).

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

Blood Oath also includes [scoped machine credentials](api-keys.md), session revocation and an [authentication event stream](events.md). This comparison describes documented surfaces. It makes no claim that an unlisted feature is impossible to implement in either project.

For a Blood service or an application that needs live session checks, Blood Oath offers a direct integration. For applications that need portable signed tokens, flexible subject schemas or edge-native deployment, OpenAuth has the stronger fit today. Blood Oath remains experimental. It can consume external identities or act as an [OpenID provider](openid-provider.md). Signed ID tokens support sign-in while access tokens still require online checks.
