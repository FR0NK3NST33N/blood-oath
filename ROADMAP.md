# Blood Oath roadmap

Build one authentication engine with two ways to use it. A Blood application can embed the library in its own process. A backend in another language can call a self-hosted Blood service over HTTP. Both paths should exercise the same credential, provider, recovery and session logic.

The [README](README.md) documents what works today. This plan describes intended work. Blood and its cryptography and TLS remain experimental. Keep deployments limited to test accounts.

## Design decisions

- Oath owns identities, credentials, sessions, linked accounts, recovery and authentication events. Applications own business data, membership and authorization. Check resource ownership on every operation using the authenticated user ID.
- Keep the core usable without an HTTP server. Build the embedded adapter around Blood's declared capabilities. Supply identity only after validating the request, and keep bearer secrets out of downstream identity objects.
- For the standalone service, start with a single public origin. Route `/api/auth/*` to Oath and application traffic to the consumer. The host-bound cookie stays on that origin. Backends should send only the session cookie over an authenticated private connection, validate the response, bound the timeout and fail closed. Keep lookups uncached initially so revocation takes effect on the next check.
- Keep clients thin. Document the HTTP contract and test it across implementations. Keep the OpenID provider opt-in with explicit client registration and operator-managed signing keys.
- Separate the core, HTTP adapter, storage, providers, server, clients and examples as consumers need them. Avoid a package split before the interfaces have proved useful.

## Workspace structure

The embedded library, HTTP handlers, providers, shared SQL queries and replay models live in [packages/oath](packages/oath). They share the public `oath` namespace. The [server](apps/server) and [playground](apps/playground) are runnable applications. The [Blood API](examples/blood-api) and [Node API](examples/node-api) demonstrate integration from a consumer’s perspective. The Node example imports the [TypeScript SDK](clients/typescript) through its package exports. Language clients share the [versioned contracts](contracts).

Use Blood’s `sql.Db` capability to select SQLite or PostgreSQL in the consuming application. Consider separate HTTP and provider packages as consumers need them, keeping credential internals private. Keep installation guides with each deliverable and expand distribution documentation as native binaries, containers and SDKs are released.

## Progress

The [embedded adapter](packages/oath/embedded.blood) and [private projects API](examples/blood-api/README.md) implement milestones 1 and 2. The [standalone server](apps/server/README.md) implements milestone 3. The [TypeScript client and notes API](clients/typescript/README.md) consume the [v1 session contract](contracts/v1/README.md) for milestone 4. Milestone 5 adds [TOTP, recovery codes and two-step sign-in](README.md#two-step-sign-in). Both deployment modes use the [shared policy](docs/configuration.md). Required email verification works with an embedded mailer or the [standalone mail relay](apps/server/README.md#email-delivery). Milestone 6 includes [HTTP rate limits](README.md#http-rate-limits), [transactional audit events and replayable hooks](docs/events.md), [parallel SQLite tests](packages/oath/concurrency_tests.blood), synchronized HTTP requests and [nine model-checking cases](README.md#verification). The automated checks run locally without live credentials.

Live OAuth clients, external mail delivery and independent security review remain open. Milestone 7 adds [PostgreSQL](docs/storage.md) alongside SQLite. Both run the same standalone HTTP suite. Two independent server processes also exercise PostgreSQL locking, rollback and event ordering. The native library tests still use SQLite. Milestone 8 adds [Go](clients/go/README.md), [ASP.NET Core](clients/dotnet/README.md) and [Rust](clients/rust/README.md) middleware with [shared contract tests](contracts/v1/check_client.py). Milestone 10 adds [WebAuthn passkeys](docs/passkeys.md) in both deployment modes. Milestone 12 adds [scoped API keys](docs/api-keys.md) for machine access.

## Milestones in order

1. **Embedded developer experience.** Provide trusted configuration, reusable route registration, session extraction and request-scoped authenticated identity. Exercise the API in the existing demo. Keep optional providers and mail delivery explicit.
2. **Blood projects API.** Build a small independent consumer. Register, sign in, create projects, list them and read one by ID. Prove that a second user cannot see the first user's data, even with a known project ID. Cover expiry, revocation, origin checks and failure handling.
3. **Standalone server.** Package the shared handlers behind `oath serve` with configuration, environment-based secrets, persistent storage, cleanup, health checks, reverse proxy guidance and container packaging. Keep simulated providers and the demo inbox out of this server.
4. **TypeScript client.** Publish a versioned session contract and a sample backend with protected routes. Exercise sign-in, sign-out, revocation, malformed responses, timeouts and an unavailable auth service.
5. **MFA.** Add TOTP enrollment and confirmation, single-use recovery codes, two-step sign-in and safe factor replacement. Test competing claims and ensure no full session exists before the challenge succeeds.
6. **Hardening.** Add rate limits, authentication event hooks, redacted audit records and concurrency tests. Validate real OAuth clients and mail delivery separately. Require security review of the runtime, crypto, TLS and application boundaries before production use.
7. **PostgreSQL.** Run the same authentication suite against SQLite and PostgreSQL. Check migration, uniqueness, locking and transaction behavior under concurrent operations.
8. **More consumers.** Build Go, .NET and Rust integrations around native middleware conventions and the shared contract. Evaluate passkeys and API keys as separate capabilities.

## Phase two

Keep the embedded library and opaque session service usable independently of the optional issuer. Treat OAuth clients that sign in through an external provider separately from applications that receive tokens from Oath. Use [OpenAuth](https://github.com/anomalyco/openauth) as a reference for subjects and protocol interoperability.

9. **Provider expansion.** Microsoft linking, Discord sign-in, [generic OpenID Connect](docs/oidc.md) and [Sign in with Apple](docs/apple.md) have simulated coverage. Document the identity key and email assurance for each. Require explicit linking when a provider cannot establish mailbox ownership.
10. **Passkeys.** Discoverable ES256 credentials support registration, sign-in, listing and removal. Keep an original sign-in method for recovery. Test physical authenticators alongside the software and virtual authenticator checks.
11. **Identity subjects.** [Typed user and service identities](docs/subjects.md) work through request capabilities and HTTP lookup. The host provisions short-lived service sessions and the application decides permissions.
12. **API keys.** Service accounts support scoped keys, atomic rotation, individual revocation, usage tracking and audit events.
13. **Hosted UI.** The optional [hosted account page](docs/hosted-ui.md) provides branded sign-in, registration, account management, recovery, passkeys and MFA at `/auth`.
14. **OAuth authorization server.** The [opt-in issuer](docs/issuer.md) supports registered public clients, exact redirects, consent, authorization code with S256 PKCE, opaque tokens, rotation and revocation. See the [OpenAuth comparison](docs/openauth.md).
15. **OpenID Connect.** The [OpenID provider](docs/openid-provider.md) supports discovery, RS256 ID tokens, JWKS rotation and UserInfo. Independent clients exercise the public code flow. Full conformance testing remains open.
16. **Distribution.** [Local release candidates](docs/releases.md#build-a-local-release-candidate) verify four SDK packages, native archives and a Docker image against a committed snapshot. Public distribution and verification of published packages remain open.
17. **Production readiness.** The [SQLite resilience suite](README.md#verification) checks upgrades, concurrent session reads, revocation, rollback and crash recovery. Independent runtime, cryptography, TLS and application reviews, live integrations, sustained load and failover testing remain open. Review security at every milestone, especially before enabling issuer functionality.

## Optional capabilities

[Plugin selection](docs/configuration.md#select-plugins) controls machine credentials and [custom subjects](docs/subjects.md#custom-subject-schemas) across embedded and server deployments. Each optional schema has its own migration history. Registered clients can request [consent for selected fields](docs/issuer.md#share-selected-subject-fields). Primary records remain in SQL. [Redis](docs/storage.md#optional-redis-rate-limits) can coordinate rate limits across processes. Defer DynamoDB until a concrete deployment needs it and the adapter can preserve the same transactional behavior.

## Verification throughout

Run the [workspace checks](README.md#verification) on each milestone. Exercise real consumers as well as library functions. Extend the replay models where concurrent state transitions matter, document their atomicity assumptions and test the database implementation separately. Keep live-provider testing opt-in.
