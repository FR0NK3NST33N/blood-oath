# Sign in with OpenID Connect

Blood Oath can sign users in through one configured external issuer. It issues the usual database-backed Oath session after a successful callback and any required MFA. Applications keep using the [session contract](../contracts/v1/README.md).

## Standalone server

Register a confidential web application with the provider. Enable the authorization code flow with S256 PKCE and register the exact callback URL, for example `https://app.example.org/api/auth/callback/oidc`.

Start from the [SQLite example](../apps/server/oath.example.json) or [PostgreSQL example](../apps/server/oath.postgres.example.json). Set the public origin and add the issuer URL to the top level. A complete localhost configuration for a hypothetical realm follows.

```json oath.json
{
  "origin": "http://localhost:8787",
  "bind": "127.0.0.1",
  "port": 8787,
  "database": "oath.db",
  "google": false,
  "github": false,
  "oidcIssuer": "https://login.example.org/realms/demo"
}
```

1. Replace the example issuer with yours and register `http://localhost:8787/api/auth/callback/oidc` for local testing.
2. Set `OIDC_CLIENT_ID` and `OIDC_CLIENT_SECRET` in the server environment. Keep the secret out of JSON, browser code and logs.
3. [Build the CLI](../apps/server/README.md#run-locally) and start the server.

```sh
./bin/oath serve --config oath.json
```

Missing credentials, unreachable metadata or unsupported endpoints prevent startup. Omit `oidcIssuer` to disable discovery.

## Start sign-in

From the public origin, send JSON `{"provider":"oidc"}` to `POST /api/auth/sign-in/social`, then navigate the browser to the returned `url`. To link a verified local account, use `POST /api/auth/link-social` instead. See [linking and unlinking](../README.md#linking-and-unlinking).

## Live playground

Register `http://localhost:14317/api/auth/callback/oidc`. Set `OIDC_ISSUER`, `OIDC_CLIENT_ID` and `OIDC_CLIENT_SECRET` in the server environment and complete [native setup](../README.md#install-blood-for-native-development). From the repository root, start live mode.

```sh
OATH_DEMO=0 blood run demo.main
```

The playground shows **Continue with OpenID Connect** when discovery succeeds. The simulated playground never contacts your issuer.

## Embedded Blood

Discover the issuer once with a trusted, single-hop HTTPS client in scope. Pass the resulting configuration to the mounted providers. Use the multi-provider handler so callback issuer checks and last-method protection run.

```blood
let oidc = oath.discover_oidc(issuer, client_id, secret)?
let config = oath.Config {
    origin: "https://app.example.org",
    providers: oath.Providers { oidc: .Some(oidc) },
}
```

Use the same issuer and client registration across all instances. A change can make previously linked accounts inaccessible. Provide another sign-in method before migrating. The standalone HTTP transport rejects private IP addresses by default. Embedded callers control transport policy and must avoid following redirects or taking issuer URLs from requests.

## Supported provider profile

### Discovery and callbacks

- [Discovery](https://openid.net/specs/openid-connect-discovery-1_0.html) uses the issuer path followed by `/.well-known/openid-configuration`. The advertised issuer must match exactly, including any trailing slash. Authorization, token, JWKS and optional UserInfo endpoints must share the issuer's HTTPS origin and have no query or fragment.
- The client requests `openid email profile` with a query callback. It prefers `client_secret_basic` and supports `client_secret_post`. Single-use state and the browser's verifier bind the callback. A nonce binds the ID token to the PKCE challenge, issuer and client. The HTTP handler checks the [response issuer](https://www.rfc-editor.org/rfc/rfc9207.html) when present and requires it when advertised.

### Tokens and identity

- [ID token validation](https://openid.net/specs/openid-connect-core-1_0.html#IDTokenValidation) supports signed RS256 tokens up to 32 KiB with a unique matching RSA key ID. The client fetches the configured JWKS per exchange. It checks issuer, a single audience, authorized party when supplied, expiry, issue time, optional not-before, subject and nonce. Issue time may be up to 60 seconds ahead or 660 seconds old. Keep clocks synchronized.
- When the ID token omits email and discovery advertises UserInfo, Oath requests the profile with the bearer access token and requires an exact subject match. It checks the access token hash when supplied. Provider tokens are not stored.
- A new account requires a verified email. Otherwise the subject must first be linked from a verified Oath account. Only the issuer and subject identify a returning account. Matching email never merges accounts.

The [tests](../packages/oath/oidc_tests.blood) use simulated HTTP responses and a signed test token. Live provider interoperability, encrypted ID tokens, multiple issuers and additional signing algorithms are outside this tested profile. Blood's TLS and cryptography remain experimental.
