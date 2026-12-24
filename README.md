<h1><img src="assets/blood-oath.svg" width="320" alt="Blood Oath"></h1>

Add email and password sign-in, social accounts, two-step verification and session management to your application. You can [embed Oath in Blood](#embed-oath-in-a-blood-service) or [run a JSON API](apps/server/README.md) for a backend in another language. Use the optional [hosted account page](docs/hosted-ui.md), [customize its branding and layout](docs/hosted-ui.md#customize-the-page), or supply your own UI. Your app decides what each user can access.

> **Experimental.** [Blood](https://github.com/anomalyco/blood) is pre-alpha. Its cryptography and TLS are unaudited. Use disposable accounts on a private development machine or test server. Keep Oath out of production.

[Better Auth](https://better-auth.com/) inspired the API. Oath uses its own [session format](contracts/v1/README.md) and clients. The [roadmap](ROADMAP.md) covers distribution and production readiness.

[Documentation](https://fr0nk3nst33n.github.io/blood-oath/) · [MIT license](LICENSE) · [Report a vulnerability privately](SECURITY.md) · [Contributing](CONTRIBUTING.md)

## Install the Blood library

Use [Blood 0.0.20](https://github.com/anomalyco/blood/releases/tag/v0.0.20) to add Oath directly to your own application. First [declare the database dependencies and permissions](docs/embedded.md#declare-dependencies-and-permissions) in your project. Then run this command from your app directory.

```sh
blood pkg add github:FR0NK3NST33N/blood-oath@90aa28dfc0daf53533cf87da987b9fa5e2158208 \
  --path packages/oath \
  --caps Clock,Fs,Net,Process,Random,Scheduler
```

This pins a tested Git revision. Commit `package.blood` and `package.lock`. The [library quick start](docs/embedded.md) walks through a fresh project, registration and session revocation using in-memory SQLite. You can skip cloning this repository and running a separate server.

## Run locally

Use [Docker Compose](#start-the-api-with-docker) for the API or [native Blood](#install-blood-for-native-development) for the playground, tests and server.

```sh Clone the repository
git clone https://github.com/FR0NK3NST33N/blood-oath.git
cd blood-oath
```

Run the commands below from this directory in a POSIX shell. For prebuilt binaries, see [server releases](docs/releases.md).

Try the [Blood admin console and CLI](apps/admin/README.md) with disposable data or opt into the admin plugin for audited account controls on a local SQLite development store. The operator runs separately on loopback.

### Start the API with Docker

You’ll need Docker Compose v2, Linux containers (x86-64 or arm64) and curl.

The example settings store accounts in a Docker volume. Skip the copy if you use `./data`.

```sh Fresh clone only
cp -n .env.example .env
```

```sh Start the API
docker compose up --build -d --wait &&
  curl -i http://localhost:8787/readyz
```

**HTTP 204** means the API is ready. [Create a test session](apps/server/README.md#test-a-session) or [connect your backend](#use-oath-from-another-backend).

<details>
<summary>Stop the server or troubleshoot startup</summary>

Stop the service without deleting the SQLite volume.

```sh
docker compose down
```

If startup fails, check the container status and logs.

```sh
docker compose ps -a
docker compose logs auth
```

If port 8787 is busy, [change the host port and origin](apps/server/README.md#docker-compose) together.

</details>

### Install Blood for native development

Download [Blood 0.0.20](https://github.com/anomalyco/blood/releases/tag/v0.0.20), extract the archive and add its directory to `PATH`. Keep the compiler and its supporting files together.

- **Linux x86-64 or arm64** requires glibc 2.27+ and Clang 16+. Check the [CPU requirements](https://github.com/anomalyco/blood/blob/v0.0.20/README.md#get-started).
- **Apple Silicon** requires macOS 15+ and Xcode Command Line Tools.

```sh Check the workspace
blood --version
blood pkg fetch
blood check
```

Expect `blood 0.0.20` and `ok: check`. The first fetch needs network access.

### Run a native app

Pick one command. Stop it with Ctrl-C. Only the standalone API keeps accounts after a restart.

```sh Browser playground
OATH_DEMO=1 blood run demo.main
```

Open [localhost:14317](http://localhost:14317) to [try simulated sign-in](#try-the-example-app).

```sh Standalone API on port 8787
blood run oathserver.main -- serve
```

[Test a session](apps/server/README.md#test-a-session) on port 8787. Accounts persist in `./oath.db`.

```sh Protected projects API
blood run projects.main
```

Follow the [projects walkthrough](examples/blood-api/README.md) on port 14318.

## Storage

SQLite is the default. The server applies [versioned migrations](docs/storage.md#schema-migrations) at startup. Before upgrading, [back up your database](docs/storage.md#backup-and-recovery) and check `oath migrate --status`. The [storage guide](docs/storage.md) covers PostgreSQL, embedded driver selection, transaction locking and the disposable PostgreSQL test suite.

## Standalone authentication server

Follow the [server guide](apps/server/README.md) to build a native executable, run a private test server, configure a reverse proxy and test a session. The server exposes JSON under `/api/auth`. Enable an [HTTP mail relay](apps/server/README.md#email-delivery) to send verification and password reset links.

## Use Oath from another backend

Use the [standalone API](apps/server/README.md#run-locally) to check an Oath session from your backend. Start Oath on port `8787`, then run one example in a second terminal. Each SDK ships as source in this repository.

| Backend | Integration | Example |
| --- | --- | --- |
| [Node.js](clients/typescript/README.md) | TypeScript client | Private notes on port 8788 |
| [Go](clients/go/README.md) | `net/http` middleware and request context | `GET /me` on port 8080 |
| [ASP.NET Core](clients/dotnet/README.md) | Authentication scheme and `[Authorize]` | `GET /me` on port 8080 |
| [Rust](clients/rust/README.md) | Axum middleware and `Extension<Session>` | `GET /me` on port 8080 |

All four SDKs handle [OAuth authorization, PKCE, token rotation and revocation](docs/issuer.md#oauth-client-sdks). They also [verify JWT access tokens offline](docs/issuer.md#verify-locally-in-another-sdk) using your trusted public keys. Run `mise run verify-clients` to test both modes.

Already using OpenAuth? [Keep the published SDK](docs/openauth.md#keep-the-openauth-client) with the opt-in compatibility adapter for S256 code flows.

For remote MCP tools, [run the Blood server and official SDK check](examples/mcp/README.md) or [compare authorization requirements and coverage](docs/mcp.md).

Run `mise run oauth-demo` for a disposable [OAuth example](examples/oauth-client/README.md) or see the [OpenAuth migration guide](docs/openauth.md#migrate-one-application). For APIs, use [JWT bearer middleware](docs/issuer.md#protect-a-bearer-route).

Follow the [protected endpoint walkthrough](contracts/v1/README.md#try-a-protected-endpoint) to check access before and after sign-out. For another language, implement the [v1 session contract](contracts/v1/README.md) using its [JSON Schema](contracts/v1/session.schema.json).

## Embed Oath in a Blood service

[Install Oath](docs/embedded.md) and add `http` as a direct dependency. To run a complete service first, try the [private projects API](examples/blood-api/README.md).

### Register routes

In an `http.App` layer, register the routes once with a trusted origin. Reserve route IDs 1000–1049 for Oath.

```blood
fn routes(mut b: http.RouterBuilder) fails { http.RouteConflict } {
    oath.mount(mut b, oath.Config { origin: "https://app.example.org" })?
    b.add(.Get, "/api/projects", 1)?
}
```

### Dispatch requests

Validate the Host header first. Inside `handle`, use the same configuration you passed to `mount`.

```blood
if http.unmatched_response(req) is .Some(reply) { return reply }
if oath.is_auth_route(req.route_id) {
    return oath.handle(req, config.origin, config.rate_limits, config.policy)
}
```

If you enable additional routes, dispatch them before the default handler.

| Feature | Handler |
| --- | --- |
| [Email](#optional-email-routes) | Check `is_mail_route` and call `handle_email` with a mailer in scope. |
| [Two-step sign-in](#two-step-sign-in) | Check `is_mfa_route` and call `handle_mfa` with the configured key. |
| [Social sign-in](#social-sign-in) | Replace `handle` with `handle_with_providers`. |

See the [playground router](apps/playground/main.blood) for a combined example.

### Protect an application route

Use `oath.session(req)` when sign-in is optional. For private routes, authenticate once and scope the principal to the request.

```blood
let result = try oath.authenticate(req)
if result is .Err(oath.Error.InvalidSession) {
    return http.Response.status_json(401)
}
let .Ok(principal) = result else { return http.Response.status_json(503) }
provide { oath.Authenticated(principal) } {
    // Call your handler here.
}
```

Handlers that need `oath.CurrentUser` can use `oath.CurrentUser.id()` to filter records by owner. Your application decides which records a user may access. See [the full handler](examples/blood-api/main.blood).

## Try the example app

Try sign-in without provider credentials. After [native setup](#install-blood-for-native-development), run this from the repository root.

```sh
OATH_DEMO=1 blood run demo.main
```

Open [http://localhost:14317](http://localhost:14317) in a browser that accepts Secure cookies on localhost. Use `localhost` exactly because the server checks the Host header.

**Keep simulation local.** Anyone with access can use the test identities and reset demo passwords. Restarting deletes the temporary database and authenticator key.

### Verify an account and reset its password

1. Create a disposable account. Select **Send verification email**.
2. Select **Verify email** in the simulated inbox. It shows the latest active message for this tab.
3. Sign out, select **Forgot password?** and enter the same address. Use the inbox to reset the password.

### Try another sign-in method

- **Social sign-in** — Choose Google, GitHub or Discord. The demo simulates provider responses and skips consent.
- **Link an account** — From a verified account, choose **Link** under **Sign-in methods**. Microsoft requires linking first. Sign out and use the provider to confirm the user ID stays the same. Choose **Unlink** to disconnect it.
- **[Passkeys](docs/passkeys.md)** — Add a device to a verified account, then sign out and choose **Sign in with a passkey**.
- **[Two-step sign-in](#two-step-sign-in)** — Within five minutes of signing in, choose **Set up authenticator**. Confirm a six-digit code and save all ten recovery codes. Wait for a new code before signing in again.

### End a session remotely

Sign in again in a private window. In the first window, open **Active sessions** and select **Sign out** beside the second session. Refresh the private window to confirm it has ended.

### Live OAuth

Stop the demo with Ctrl-C. Register a callback below and export that provider’s credentials in the server shell. Only configured providers appear. Live mode uses `apps/playground/oath.db` across restarts and has no simulated inbox.

```sh
OATH_DEMO=0 blood run demo.main
```

| Provider | Environment variables | Exact authorized callback |
| --- | --- | --- |
| [Google web application](https://developers.google.com/identity/protocols/oauth2/web-server) | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | `http://localhost:14317/api/auth/callback/google` |
| [GitHub OAuth app](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/creating-an-oauth-app) | `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` | `http://localhost:14317/api/auth/callback/github` |
| [Microsoft web app](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-auth-code-flow) | `MICROSOFT_CLIENT_ID`, `MICROSOFT_CLIENT_SECRET` | `http://localhost:14317/api/auth/callback/microsoft` |
| [Discord application](https://docs.discord.com/developers/topics/oauth2) | `DISCORD_CLIENT_ID`, `DISCORD_CLIENT_SECRET` | `http://localhost:14317/api/auth/callback/discord` |

Keep client secrets on the server. Use test accounts. An ordinary sign-in never links accounts by matching email. See the [Blood server](apps/playground/main.blood) and [single-page UI](apps/playground/index.html).

## OAuth authorization server

The optional [OpenID Connect provider](docs/openid-provider.md) adds discovery, signed ID tokens, public key rotation and UserInfo. [Choose per client](docs/issuer.md#choose-an-access-token-strategy) between opaque access tokens with live revocation and short-lived JWTs that APIs can verify locally.

Enable the [experimental OAuth issuer](docs/issuer.md) to let registered applications request a display name and account ID with authorization code and PKCE. See [how Blood Oath compares with OpenAuth](docs/openauth.md).

## User and service identities

[Identity subjects](docs/subjects.md) let a route accept a signed-in user or a service with a short-lived bearer token. The projects example exposes both through `GET /api/whoami` and keeps project ownership user-only.

[Custom subject schemas](docs/subjects.md#custom-subject-schemas) attach typed fields to users and services. OAuth clients can [request selected user fields](docs/issuer.md#share-selected-subject-fields) with consent.

[Scoped API keys](docs/api-keys.md) let machines access explicitly protected endpoints. The projects example requires `status:read` on `GET /api/machine/status`.

## Library API

Provide a clock, random source and `sql.Db`. The package uses Blood's `sql` and `http` packages. Add `sql.sqlite` or `sql.pg` to your application. The [storage guide](docs/storage.md) covers both drivers.

```blood
provide { std.sys.Host, sql.sqlite.Memory } {
    oath.install()?
    let login = oath.sign_up("Ada", "ada@example.org", "example passphrase")?
    if oath.get_session(login.token)? is .Some(session) {
        std.sys.Stdio.write_out("Hello, ${session.user.name}\n")?
    }
    oath.sign_out(login.token)?
}
```

Run `install()` at startup. It creates missing tables and indexes. Keep the database layer open while serving requests.

### Create and read sessions

- `sign_up(name, email, password)` and `sign_in(email, password)` return a `Login`. Treat `login.token` as a secret. Only `login.session` is intended for JSON.
- `get_session(token)` returns an optional session with a user and an absolute `expires_at` in Unix seconds. A missing, expired or revoked session returns `.None`.
- `change_password(token, current, replacement)` checks the current password, revokes every existing session and returns a fresh login in one transaction after hashing.
### Manage active sessions

- `list_sessions(token)` returns the caller's unexpired sessions, newest first. Each entry has a public `id`, a `current` flag, a `device` label, and Unix timestamps `created_at` and `expires_at`. Public IDs cannot authenticate requests.
- `revoke_session(token, id)` returns true when it removes another session belonging to the caller. It returns false for the current session, someone else's session or an inactive ID. Both functions require a live caller session.
- `sign_out(token)` is idempotent. `revoke_sessions(token)` requires an active session and signs that user out everywhere.
### Clean up expired records

Call `purge_expired()` periodically to reclaim storage. It also removes expired email tokens and OAuth attempts and returns the number of deleted sessions. Expiry is enforced even when cleanup has never run.

See [auth_tests.blood](packages/oath/auth_tests.blood) for complete examples including error handling.

## Email verification and recovery

Enable the [email routes](#optional-email-routes) and supply a mailer. By default, registration signs users in immediately. To wait for proof of ownership, [require verification](docs/configuration.md#require-email-verification).

### Verify an address

1. Call `request_verification(session_token)`. Send the returned `EmailToken` only to its `email` address.
2. Within one hour, call `verify_email(session_token, token)` from an active session for that account.
3. Check `email_verified(session.user)` before granting access. New social accounts inherit verified provider email.

### Reset a password

1. Queue the address and return the same public response for every account.
2. In the worker, call `request_password_reset(email)`. Skip delivery for `.None` (unknown address or social-only account).
3. Call `reset_password(token, replacement)` within 15 minutes. Success ends all sessions. Ask the user to sign in again.

### Protect delivery tokens

Only the newest token per purpose works. Password changes and resets cancel both kinds. Oath stores digests.

Keep secrets inside the delivery worker and the message. Use a trusted HTTPS origin, POST for confirmation and rate limits on requests and submissions. Exclude tokens from logs and API responses.

See [email tests](packages/oath/email_tests.blood) and [OWASP recovery guidance](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html).

## HTTP

With the [server running](apps/server/README.md#run-locally), check the current session. An anonymous request returns `200` with the JSON value `null`.

```sh
curl -i http://localhost:8787/api/auth/get-session
```

### Request rules

- Configure a fixed HTTPS origin without a trailing slash. HTTP is allowed on localhost for development. Never derive the origin from request headers.
- For the POST routes below, send that exact `Origin`. Use `Content-Type: application/json` for JSON bodies.
- Limit bodies before buffering. The handler accepts up to 8 KiB of JSON.

### Account and session endpoints

| Method and path under `/api/auth` | Input | Success |
| --- | --- | --- |
| POST `/sign-up/email` | `name`, `email`, `password` | 200, session and cookie, or 202 for required email verification |
| POST `/sign-in/email` | `email`, `password` | 200, session and cookie, or 202 for MFA or email verification |
| GET `/get-api-key` | API key bearer | 200, key ID, service ID, scopes and expiry or `null` |
| GET `/get-subject` | User cookie or service bearer | 200, kind, ID and name or `null` |
| GET `/get-session` | — | 200, session or `null` |
| GET `/list-sessions` | — | 200, array of active sessions |
| POST `/revoke-session` | `id` from the list | 204, keeps the current cookie |
| POST `/change-password` | `currentPassword`, `newPassword` | 200, session and replacement cookie |
| POST `/sign-out` | — | 204, clears cookie |
| POST `/revoke-sessions` | — | 204, clears cookie |

### Cookies and errors

The `__Host-oath` cookie uses Secure, HttpOnly, SameSite=Lax and Path=/. Responses use `Cache-Control: no-store`. Invalid credentials return 401. Duplicate registration returns 409, which reveals whether an email is registered. See [http_tests.blood](packages/oath/http_tests.blood) for wire-format examples.

Both session management endpoints return 401 for an invalid caller. Individual revocation returns 400 for a malformed ID and 404 when no other active session matches. Use `/sign-out` to end the current session.

### Device labels

Run `install()` on existing databases to add the optional device labels. HTTP sign-ins derive a display hint from the User-Agent without storing the raw header or IP address. The label can be inaccurate or spoofed. Direct API logins and older sessions display “Unknown device”. Revocation applies to one sign-in, even if another session uses the same device. See [session tests](packages/oath/sessions_tests.blood).

### Passkeys

Enable [WebAuthn passkeys](docs/passkeys.md) with `"passkeys": true` on the server or `oath.Policy { passkeys: true }` in Blood. In the playground, sign in with a verified account, open **Passkeys** and add a device. Sign out and choose **Sign in with a passkey**. Accounts with TOTP still require a second step.

### Two-step sign-in

Users can add an authenticator to their account. Try it in the [playground](#try-the-example-app) or configure a stable [authenticator key](apps/server/README.md#authenticator-key) for persistent storage.

Upgrade every process sharing the database before enabling MFA. Older binaries skip the new checks.

### Enroll an authenticator

1. Within five minutes of signing in, call `/mfa/setup`. Scan the QR code or enter the manual key.
2. Confirm a fresh six-digit code from the same session within five minutes.
3. Save the ten recovery codes immediately. They cannot be retrieved later. Confirmation invalidates other sessions, pending challenges and previous codes.

### MFA endpoints

All POST requests require the configured Origin and JSON. Keep codes as strings to preserve leading zeroes.

| Route under `/api/auth` | Input | Response |
| --- | --- | --- |
| GET `/mfa/status` | Session cookie | 200 with `enabled` |
| POST `/mfa/setup` | Session cookie and `{"code":""}` for first setup, or an existing proof for replacement | 200 with a Base32 `secret`, `otpauth` provisioning `uri` and `qr_svg` |
| POST `/mfa/confirm` | Same session and `{"code":"012345"}` from the new authenticator | 200 with ten single-use recovery strings in `codes` |
| POST `/mfa/verify` | Challenge cookie and `code` from the authenticator or a recovery code | 200 with a full session, a new session cookie and an expired challenge cookie |

### Finish a challenged sign-in

A valid password for an enrolled account returns `202`.

```text Output
{"mfaRequired":true}
```

OAuth returns to `/?mfa=1` or the hosted account page. Both flows set a five-minute HttpOnly `__Host-oath-mfa` cookie. Preserve every `Set-Cookie` header. Wait for `/mfa/verify` to return a session before granting access.

Invalid or expired proofs return `401`. After five failures in five minutes, wait for the window to expire and sign in again. These are [configurable defaults](docs/configuration.md).

### Replace a lost authenticator

Supply a fresh code from the old authenticator or an unused recovery code at setup. A recovery code is consumed immediately. The old authenticator remains active until confirmation. Password recovery preserves MFA. There is no administrative reset or disable route.

### Embed MFA in Blood

1. Pass a random 32-byte key encoded as 64 hexadecimal characters to `oath.mfa_key`. Set `config.mfa = .Some(key)` before mounting.
2. Call `oath.check_mfa_key(config.mfa)` after `install()` on startup.
3. Dispatch `oath.is_mfa_route(req.route_id)` to `oath.handle_mfa(req, config.origin, key, config.policy)` before other auth routes.

Render `setup.qr_svg()` locally, as in the [playground](apps/playground/index.html). The QR image, app link and manual key contain the same secret. Clear them after confirmation and keep them out of logs, caches and external QR services.

For direct sign-in, match the result of `begin_sign_in` or `social_sign_in`.

| Result | Next step |
| --- | --- |
| `.SignedIn(login)` | Use the session. |
| `.Challenge(token)` | Keep the token private and call `complete_mfa(key, token, code)`. |
| `.Verification(token)` | [Verify the address](docs/configuration.md#require-email-verification) first. |

The login-only helpers `sign_in` and `complete_social` return `MfaRequired` for enrolled users. See the [MFA tests](packages/oath/mfa_tests.blood) for `begin_enrollment`, `confirm_enrollment` and `mfa_enabled`.

<details>
<summary>Code verification and secret storage</summary>

Authenticator codes follow [RFC 6238](https://www.rfc-editor.org/rfc/rfc6238) with HMAC-SHA-1, six digits and 30-second steps. The verifier allows one adjacent step in either direction and rejects previously accepted or older steps. The database stores ChaCha20-Poly1305 encrypted seeds bound to the user ID, digests of random 128-bit recovery codes and digests of challenge tokens. Never log provisioning responses, recovery codes or cookies. The application still needs abuse controls and a protected deployment.

</details>

### Optional email routes

Route the following paths to `oath.handle_email(req, origin)` with a layer implementing `oath.Mailer`. Continue using the regular handler for other requests.

| Method and path under `/api/auth` | JSON body | Success |
| --- | --- | --- |
| POST `/send-verification-email` | `{}` | 204, requires a session or pending verification credential |
| POST `/verify-email` | `token` | 204, requires a matching session or pending verification credential |
| GET `/email-status` | — | 200, `{"verified":true}` or `{"verified":false}` for the current session |
| POST `/request-password-reset` | `email` | 204 after queuing, regardless of account existence |
| POST `/reset-password` | `token`, `newPassword` | 204, sign in again |

Implement both methods on `oath.Mailer`.

- `verification(message: oath.EmailToken)` sends a verification message.
- `queue_reset(email: str)` queues accepted addresses before account lookup. The worker calls `oath.request_password_reset(email, config.policy)`. See [password recovery](#reset-a-password).

Malformed addresses get `204` without queuing. Report delivery or queue failures with `oath.Error.Unavailable`. Missing sessions return `401`. Invalid, expired or consumed tokens return `400`.

The [simulation layer](apps/playground/inbox.blood) runs the worker inline and stores readable mail in temporary SQLite. The demo's separate `POST /demo/inbox` requires the configured origin and a random `X-Demo-Inbox` key held in session storage. Only the example uses this key. Live mode omits these routes until you supply a mailer. See [HTTP tests](packages/oath/email_http_tests.blood) for a second implementation.

## Social sign-in

Register the exact callback URL for each provider, then enable it in the [standalone server](apps/server/README.md#social-providers) or your Blood app. Keep secrets on the server. Use the [playground](#try-the-example-app) to try simulated providers.

### Start a browser sign-in

Send the provider name from your app’s origin and navigate to the returned URL. For GitHub, register `https://app.example.org/api/auth/callback/github` with your origin substituted.

```js
const response = await fetch("/api/auth/sign-in/social", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ provider: "github" }),
})
if (!response.ok) throw new Error("Unable to start GitHub sign-in")
const { url } = await response.json()
window.location.assign(url)
```

### Configure providers in Blood

Run `oath.install()` at startup. Set `config.providers` before calling `oath.mount` and dispatch auth requests with `oath.handle_with_providers`. Use a plain HTTP client without redirects, retries or automatic Authorization headers. Enable only the providers you need.

```blood
let config = oath.Config {
    origin: "https://app.example.org",
    providers: oath.Providers {
        github: .Some(oath.GitHubConfig {
            client_id: github_id,
            client_secret: github_secret,
        }),
    },
}
```

In your request handler, pass the same configuration to the provider dispatcher.

```blood
oath.handle_with_providers(
    req, config.origin, config.providers, config.rate_limits, config.policy
)
```

### Google

The [Google adapter](packages/oath/google.blood) requests `openid email profile` using the authorization code flow and PKCE. It queries [Google UserInfo](https://developers.google.com/identity/openid-connect/openid-connect) with the resulting access token, requires `email_verified` and uses the stable `sub` identifier. It ignores the ID token. Register the callback path `/api/auth/callback/google` and start with `{"provider":"google"}`.

### GitHub

Create a [GitHub OAuth app](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps) with the callback registered above. The adapter requests `read:user` and `user:email` and requires a [verified primary email](https://docs.github.com/en/rest/users/emails).

Returning users are identified by numeric GitHub ID. Another identity with the same email gets `409`. Oath discards provider tokens and preserves local profile details. Social-only accounts cannot sign in with a password.

<details>
<summary>How the GitHub callback works</summary>

The browser carries the PKCE verifier in a ten-minute `__Host-oath-oauth` HttpOnly cookie. Starting a second sign-in replaces that cookie. The GET callback binds the state to the verifier and the configured callback URL. It consumes the pending row before exchanging the code. A failed exchange requires starting again. For accounts without MFA, the successful response sets the normal session cookie, clears the verifier cookie and redirects to `/` or the hosted `/auth` page with `303`. Preserve both Set-Cookie headers. Avoid recording callback queries, cookies or provider request bodies in logs.

</details>

### Discord

The [Discord adapter](packages/oath/discord.blood) requests `identify email` and reads [the current user](https://docs.discord.com/developers/resources/user#get-current-user). It requires a nonempty email and an explicit `verified: true`. The Discord user ID identifies the account. Register `/api/auth/callback/discord` and send `{"provider":"discord"}` to the social sign-in or linking route.

### Microsoft

The [Microsoft adapter](packages/oath/microsoft.blood) uses the common v2.0 authority with the `openid` scope. It reads only the subject from [Microsoft UserInfo](https://learn.microsoft.com/en-us/entra/identity-platform/userinfo). Microsoft [does not guarantee the email claim](https://learn.microsoft.com/en-us/entra/identity-platform/id-token-claims-reference). Oath ignores it, along with any ID token.

Register `/api/auth/callback/microsoft` as a web redirect URI. First sign in to a verified Oath account and send `{"provider":"microsoft"}` to `POST /api/auth/link-social`. After linking, the same body works with `POST /api/auth/sign-in/social`. An unknown or unlinked Microsoft subject gets 401 at callback. Keep the same app registration because the subject is app-specific. This adapter does not enforce tenant membership.

### Sign in with Apple

The [Apple provider](docs/apple.md) requires an HTTPS domain and a developer-signed client secret. Use `{"provider":"apple"}` for sign-in or linking. Allow POST and GET on `/api/auth/callback/apple`. The adapter supports verified private relay addresses. Apple does not accept the localhost playground as a return URL.

### OpenID Connect

Configure one external issuer through [OpenID Connect discovery](docs/oidc.md). Register `/api/auth/callback/oidc` and use `{"provider":"oidc"}` for sign-in and explicit linking. An issuer without verified email requires linking first. Oath validates signed ID tokens and retains its own session model.

### Linking and unlinking

Run `install()` on existing databases to add the unique index on user and provider. Each user can link one identity per provider. Each provider subject belongs to one user. Linking allows different verified addresses and preserves the local email, name and password. It never merges users or transfers an existing link.

Both social handlers expose these routes under `/api/auth`. All require a session. POST requests require the configured origin and JSON.

| Route | Behavior |
| --- | --- |
| GET `/list-accounts` | Returns `password` and `verified` booleans and an `accounts` array of provider names as objects, e.g. `[{"provider":"github"}]`. |
| POST `/link-social` | Send `{"provider":"github"}` or another configured provider. Navigate to the returned URL. The existing callback completes the link and redirects to `/` without replacing the session. |
| POST `/unlink-account` | Send the provider as above. Returns 204 and revokes every other session. Missing links return 404. Removing the last sign-in method returns 409. |

**Before linking**, verify the local email. In live mode a new password user needs a mailer for this step. Google, GitHub and Discord also require verified provider email. Microsoft requires only an authenticated subject for linking.

The pending state binds the operation to the initiating session, callback and PKCE verifier. A session revoked during exchange cannot complete the link. An existing link conflict returns 409. Unlinking removes the local sign-in association only. It does not revoke the provider's consent grant.

<details>
<summary>Custom account linking in Blood</summary>

For a custom transport use `list_accounts(token)`, `begin_link(origin, token)`, `complete_link(origin, token, callback)` and `unlink_account(token, provider)`. Route states starting with `link.` to `complete_link`. The built-in multi-provider handler checks which remaining providers are configured. Direct and custom-provider integrations count all stored links, so keep their providers available. See [account tests](packages/oath/accounts_tests.blood).

</details>

### Other providers

Implement the [Provider service](packages/oath/oauth.blood) as a Blood layer. Bind one provider per handler scope. The layer owns its credentials and outbound requests.

1. Give the provider a stable `id`.
2. Build the `authorize` URL with the supplied state and S256 challenge.
3. Implement `fetch_user` to redeem the code with the verifier and return a verified identity. Set `linked_only: true` for subject-only identities that require prior linking.

See [ExampleProvider](packages/oath/oauth_tests.blood) for a test implementation and [Goth](https://github.com/markbates/goth/blob/master/provider.go) for the original provider interface.

For a custom transport, call `oath.begin_social(origin)`, keep the verifier bound to the initiating browser and navigate to the returned URL. Pass the returned state, browser verifier and authorization code to `oath.complete_social(origin, oath.Callback { state, verifier, code })`. For MFA support use `oath.social_sign_in` instead and handle the challenge result.

## Verification

After [native setup](#install-blood-for-native-development), run these checks from the repository root. The native suite uses temporary SQLite databases and simulated providers. See [contributor checks](CONTRIBUTING.md) for the server and SDK suites.

```sh
blood pkg fetch --frozen
blood check
blood lint packages/oath/*.blood apps/*/*.blood examples/blood-api/*.blood
blood test --engine native
blood test --engine native --release
blood test --engine native packages/oath/replay_tests.blood
```

### Concurrency checks

Run the [SQLite race tests](packages/oath/concurrency_tests.blood) on their own.

```sh
blood test --engine native --release packages/oath/concurrency_tests.blood
```

Pool tasks compete for the same SQLite writer. A file-backed MFA test reopens the database to check sessions, proof usage and audit events. A forced password change between lookup and issuance tests stale credentials.

The [server smoke suite](CONTRIBUTING.md#standalone-server) sends concurrent registration, rate limit, email, reset and MFA requests to one process. It checks which credentials remain usable. For PostgreSQL coverage, run the [PostgreSQL suite](docs/storage.md#testing).

### SQLite upgrades and recovery

[Build the CLI](CONTRIBUTING.md#standalone-server), then run `python3 -B apps/server/resilience.py` from a checkout with Python 3.12+ and Git history that includes `2fc3728`. The test builds that earlier server and creates disposable accounts in a temporary SQLite database. The current server opens the same file and checks that existing passwords and sessions still work and signed-out sessions stay invalid.

The test injects a failed session deletion and a missing user table, checks rollback and readiness, then restores access. Two server processes race to revoke one account’s sessions. Only one may succeed. The test also kills the sole server after acknowledged writes, restarts it and checks the sessions and database integrity.

For a larger local run, use `python3 -B apps/server/resilience.py --workers 24 --reads 12000`. Each phase checks 12,000 session responses over reusable loopback connections, first before revocation and then after. The reported throughput and p95 latency include the Python client. They cover session reads on this machine and exclude password hashing, TLS and network latency.

### Local release candidates

Run `python3 -B scripts/release.py` to package the committed server, Docker image and four SDKs. See [release checks and installation](docs/releases.md#build-a-local-release-candidate) for prerequisites and the Docker-free option.

### Replay models

Eight tests cover nine cases because email confirmation and reset use the same model with different actions. The replay suite explores all states in the finite [authentication models](packages/oath/replay_tests.blood) using Blood's [verify package](https://github.com/anomalyco/blood/tree/v0.0.20/pkg/verify). Each case checks its invariants and reachable state count.

| Case | States | Property |
| --- | ---: | --- |
| OAuth callback | 10 | Only a matching, unexpired state can be claimed and issue at most one session. |
| Email confirmation | 8 | Wrong owner, wrong purpose, expired and replaced tokens cannot be consumed. |
| Password reset | 32 | Two callers may pass the initial lookup. Only one can commit. |
| MFA proof | 6 | Two challenges sharing a code cannot both issue sessions. |
| Password rotation | 7 | An old password check cannot create a session or challenge after a change or reset. |
| OAuth grant and refresh | 8 | One code exchange and up to two refresh rotations. Replaying a spent code or refresh token revokes the modeled grant. |
| Subject field consent | 12 | One preview names field A. Changing the client list to B before approval or lookup cannot release B. Clearing the stored field prevents further disclosure. |
| API key lifecycle | 9 | Toggling the plugin preserves revocation. Neither a disabled owner nor a revoked key can authenticate. |
| Recovery transaction | 26 | Proof consumption, session issuance and audit records commit together. Rollback permits a retry. Revocation closes the challenges and any session they issued. |

<details>
<summary>Negative controls and model assumptions</summary>

Nine negative controls require the checker to find counterexamples when a model omits the password recheck, consumes a proof on rollback, records an aborted transaction, accepts a reused proof or retains a revoked session. The remaining four faults skip consent preview matching, ignore the grant binding, serve a cleared value or reset a revoked key on plugin activation. These changes exist only in the test models.

The models assume atomic database claims. The consent model switches between two field lists for one client and one pending preview. The key lifecycle model follows one issued key and its owner across configuration changes. The recovery model gives one writer exclusive access from reservation to commit or rollback. Exhaustive coverage applies to these bounded state machines. Database behavior is exercised separately by the native tests. Cryptography, network behavior and the full implementation remain outside the proof.

</details>

## Authentication events

See [authentication events](docs/events.md) for the redacted audit stream, `oath.EventSink` hooks, retention and cursor handling. Direct `sign_out` calls now require `std.sys.Clock` alongside `sql.Db` to timestamp the event.

## Configuration

[Select built-in plugins](docs/configuration.md#select-plugins) to control service and API key routes in either deployment mode.

See the [shared policy guide](docs/configuration.md) for app identity, session lifetime, password registration, email token lifetimes and MFA options. The documented route behavior assumes default settings.

## HTTP rate limits

The embedded and standalone HTTP handlers share database counters. By default each route has a separate 60-second window per normalized email address, starting on its first request. For authenticated requests the address comes from the session. Both successful and unsuccessful attempts count.

| Route under `/api/auth` | Default requests per window |
|---|---:|
| `sign-in/email` | 10 |
| `sign-up/email` | 5 |
| `change-password` | 5 |
| `request-password-reset` (mail enabled) | 3 |
| `send-verification-email` (mail enabled) | 3 |

### Handle a limited request

Excess requests return `429` with `RATE_LIMITED`. Wait the number of seconds in `Retry-After`. Retrying early leaves the deadline unchanged. Unknown reset addresses use the same allowance. Storage failures return `503`. MFA has its own [failed-code limit](#two-step-sign-in).

### Override the defaults

Override only the fields you need. For example, allow five sign-ins per two minutes and use the same two-minute window for the other routes with their default counts.

```blood
let config = oath.Config {
    origin: "https://app.example.org",
    rate_limits: oath.RateLimits { sign_in: 5, window_seconds: 120 },
}
```

Mount with `oath.mount(mut b, config)?`. Pass `config.rate_limits` before the optional policy to the [selected handler](docs/configuration.md#embedded-policy). Omitting limits selects defaults. See [server JSON](apps/server/README.md#rate-limit-defaults).

| Blood field | Accepted values |
| --- | --- |
| `enabled` | `false` bypasses HTTP counters locally. MFA limits still apply. |
| `window_seconds` | 1–86,400 |
| `sign_in`, `sign_up`, `change_password`, `password_reset`, `verification_email` | 1–2,147,483,647 each |

Mounting checks values even when disabled. Counts change immediately. Existing counters retain their expiry across restarts. A new window length applies at the next window.

### Counter storage

SQL is the default. Configure [Redis rate counters](docs/storage.md#optional-redis-rate-limits) to share a budget across processes while keeping credentials in SQL.

Run `oath.install()` at startup and `oath.purge_expired()` periodically to remove expired counters. The standalone server does both. The counter table stores a digest of the route and address, a count and an expiry. Direct library calls bypass these HTTP limits. Apply traffic limits at the edge too, since clients can rotate addresses or exhaust another user’s allowance.

## Defaults and limits

These defaults apply to new accounts and sessions. See [configuration](docs/configuration.md) for adjustable settings and [rate limits](#http-rate-limits) for request quotas.

| Input | Default behavior |
| --- | --- |
| Email | Restricted ASCII. Trim and lowercase the entire address. |
| Name | Trim whitespace and allow up to 128 bytes. |
| Password | Preserve the exact input. Require 8–1,024 UTF-8 bytes. |
| Session | Expire seven days after issuance. Activity does not extend the lifetime. |

### Stored credentials

- Passwords use Argon2id with a random 16-byte salt encoded as hex and a 32-byte output. The [OWASP baseline](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) uses 19 MiB, two passes and one lane. Changing these parameters requires a schema migration.
- Session tokens contain 32 random bytes. Oath stores only their SHA-256 digests.

Provide HTTPS, abuse controls and network-level rate limits in your application. See the [security policy](SECURITY.md) before deployment.
