<h1><img src="assets/blood-oath.svg" width="320" alt="Blood Oath"></h1>

Add email and password sign-in, social accounts, two-step verification and session management to your application. You can [embed Oath in Blood](#embed-oath-in-a-blood-service) or [run a JSON API](apps/server/README.md) for a backend in another language. Use the optional [hosted account page](docs/hosted-ui.md) or supply your own UI. Your app decides what each user can access.

> **Experimental.** [Blood](https://github.com/anomalyco/blood) is pre-alpha. Its cryptography and TLS are unaudited. Use disposable accounts on a private development machine or test server. Keep Oath out of production.

[Better Auth](https://better-auth.com/) inspired the API. Oath uses its own [session format](contracts/v1/README.md) and clients. The [roadmap](ROADMAP.md) covers distribution and production readiness.

[Documentation](https://fr0nk3nst33n.github.io/blood-oath/) · [MIT license](LICENSE) · [Report a vulnerability privately](SECURITY.md) · [Contributing](CONTRIBUTING.md)

## Install the Blood library

Use [Blood 0.0.20](https://github.com/anomalyco/blood/releases/tag/v0.0.20) to add Oath directly to your own application. First [declare the database dependencies and permissions](docs/embedded.md#declare-dependencies-and-permissions) in your project. Then run this command from your app directory.

```sh
blood pkg add github:FR0NK3NST33N/blood-oath@c0ba49630df481d065dd04ecfe743e43d4894e3f \
  --path packages/oath \
  --caps Clock,Fs,Net,Process,Random,Scheduler
```

This pins a tested Git revision. Commit `package.blood` and `package.lock`. The [library quick start](docs/embedded.md) walks through a fresh project, registration and session revocation using in-memory SQLite. You can skip cloning this repository and running a separate server.

## Run locally

To run the examples or work on Oath itself, choose **Docker Compose** for a persistent API without installing Blood, or **native Blood** for the browser playground and development tools. Both start from source. For prebuilt versions, check the [server release guide](docs/releases.md). Use a POSIX shell for the examples and run commands from the repository root unless indicated.

```sh
git clone https://github.com/FR0NK3NST33N/blood-oath.git
cd blood-oath
```

### Start the API with Docker

Use Docker with Compose v2 and Linux containers on x86-64 or arm64. On a fresh clone, copy the example settings to use a Docker-managed SQLite volume. If you already store data in `./data`, keep your existing settings and skip the copy.

```sh
cp -n .env.example .env
docker compose up --build -d --wait
curl -i http://localhost:8787/readyz
```

Expect HTTP 204 with an empty body. [Create a test account](apps/server/README.md#test-a-session) or [connect your backend](#use-oath-from-another-backend). The API has no home page. Stop it with `docker compose down`. Your database survives. See [Compose settings](apps/server/README.md#docker-compose) for ports and storage.

### Install Blood for native development

Install Git and [Blood 0.0.20](https://github.com/anomalyco/blood/releases/tag/v0.0.20). Extract the archive for your platform, keep its files together and add the directory containing `blood` to your `PATH`. Check the [compiler prerequisites](https://github.com/anomalyco/blood/blob/v0.0.20/README.md#get-started), including CPU requirements. On Linux x86-64 or arm64 you need glibc 2.27+ and Clang 16+. On Apple Silicon you need macOS 15+ and Xcode Command Line Tools.

```sh
blood --version
blood pkg fetch
blood check
```

The [workspace](workspace.blood) pins the compiler. The first fetch needs network access and records dependency provenance. SQLite runs in process. Choose one command to start a service.

| Goal | Command | Where to connect |
| --- | --- | --- |
| Try sign-in in a browser with simulated providers | `OATH_DEMO=1 blood run demo.main` | [localhost:14317](http://localhost:14317) |
| Run the persistent API with SQLite | `blood run oathserver.main -- serve` | [localhost:8787/readyz](http://localhost:8787/readyz) |
| Try a protected Blood route | `blood run projects.main` | [Projects walkthrough](examples/blood-api/README.md) |

Stop a native process with Ctrl-C. The playground and projects examples discard data on restart. The standalone API writes `oath.db` in the working directory. Only one listener can use port 8787 at a time.

## Storage

SQLite is the default. The [storage guide](docs/storage.md) covers PostgreSQL, embedded driver selection, transaction locking and the disposable PostgreSQL test suite.

## Standalone authentication server

Follow the [server guide](apps/server/README.md) to build a native executable, run a private test server, configure a reverse proxy and test a session. The server exposes JSON under `/api/auth`. Enable an [HTTP mail relay](apps/server/README.md#email-delivery) to send verification and password reset links.

## Use Oath from another backend

Start the [standalone API](apps/server/README.md#run-locally) with Docker or Blood. Choose the client for your backend. These SDKs ship as source in this repository. Each guide shows how to run an example and integrate the client into your project.

| Backend | Integration | Example |
| --- | --- | --- |
| [Node.js](clients/typescript/README.md) | TypeScript client | Private notes on port 8788 |
| [Go](clients/go/README.md) | `net/http` middleware and request context | `GET /me` on port 8080 |
| [ASP.NET Core](clients/dotnet/README.md) | Authentication scheme and `[Authorize]` | `GET /me` on port 8080 |
| [Rust](clients/rust/README.md) | Axum middleware and `Extension<Session>` | `GET /me` on port 8080 |

Follow the [protected endpoint walkthrough](contracts/v1/README.md#try-a-protected-endpoint) to check access before and after sign-out. For another language, implement the [v1 session contract](contracts/v1/README.md) using its [JSON Schema](contracts/v1/session.schema.json).

## Embed Oath in a Blood service

For your own app, [install Oath with `blood pkg add`](docs/embedded.md) and declare `http` as a direct dependency.

To try the included example instead, follow [native setup](#install-blood-for-native-development) and run `blood run projects.main` for a [protected projects API and curl walkthrough](examples/blood-api/README.md). The [application](examples/blood-api/main.blood) uses password authentication and temporary SQLite on localhost port 14318. The [demo](apps/playground/main.blood) adds OAuth and optional mail delivery.

In an `http.App` layer, register the routes once with a trusted origin. Reserve route IDs 1000–1044 for Oath.

```blood
fn routes(mut b: http.RouterBuilder) fails { http.RouteConflict } {
    oath.mount(mut b, oath.Config { origin: "https://app.example.org" })?
    b.add(.Get, "/api/projects", 1)?
}
```

Handle unmatched requests first. Use `oath.is_auth_route(req.route_id)` to dispatch matched Oath routes to `oath.handle(req, config.origin, config.rate_limits, config.policy)`. For configured providers use `oath.handle_with_providers(req, config.origin, config.providers, config.rate_limits, config.policy)`. Set `mail: true` only when you can dispatch `oath.is_mail_route(req.route_id)` to `oath.handle_email` with a mailer in scope.

Use `oath.session(req)` for optional login. For protected requests, `oath.authenticate(req)` returns a principal or fails with `InvalidSession` or `Unavailable`. Provide `oath.Authenticated(principal)` only for that request. Helpers requiring `oath.CurrentUser` can access the user ID and session without receiving a bearer secret. The application controls which layer it supplies and must enforce its own authorization rules.

## Try the example app

After [native setup](#install-blood-for-native-development), run `OATH_DEMO=1 blood run demo.main` from the repository root and open [http://localhost:14317](http://localhost:14317). Use the hostname `localhost` exactly. The server listens on IPv4 loopback and checks the Host header. Use a browser that supports Secure cookies on localhost, such as Chrome.

- **Simulation** uses temporary SQLite and fixed test identities. Select Google, GitHub or Discord to exercise the callback, provider adapter and session cookie without leaving localhost. The page skips the provider consent screen and the HTTP client returns fixture data. Anyone using this mode can sign in as the fixtures. Restarting clears all accounts.
- **Simulated inbox** works only in simulation. Create an account, select **Send verification email**, then **Verify email** in the inbox. Sign out, choose **Forgot password?**, and use the same address to try recovery. The inbox shows the latest active message for this tab. Anyone who can reach the demo can request a reset for any demo password account. Use disposable data only and never expose the demo to a network.
- **Linked accounts** appear under **Sign-in methods**. Verify a password account in the simulated inbox, then select **Link** beside a provider. Microsoft requires this step before the first sign-in. Sign out and sign in through that provider to check the user ID. Use **Unlink** to disconnect it. Start with a fresh simulation if another account already owns the fixture.
- **Two-step sign-in** is available in simulation. Within five minutes of signing in, open **Two-step sign-in**, select **Set up authenticator** and add the key to a test authenticator app. Confirm with its six-digit code, save all ten recovery codes, then sign out. Wait for a new code before signing in again. Restarting the demo discards both the database and the encryption key.
- **Active sessions** lists each sign-in separately. Sign in to the same account in a second browser or private window. Open **Active sessions** in the first browser and choose **Sign out** beside the other session. Refresh the second window to confirm it has been signed out.
- **Live OAuth** uses a separate persistent database at `apps/playground/oath.db`. Stop the demo first with Ctrl-C. Export the desired credential pairs in the server shell, then run `OATH_DEMO=0 blood run demo.main`. Only configured providers are enabled. Email registration, sign-in, session details and sign-out work in both modes.

| Provider | Environment variables | Exact authorized callback |
| --- | --- | --- |
| [Google web application](https://developers.google.com/identity/protocols/oauth2/web-server) | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | `http://localhost:14317/api/auth/callback/google` |
| [GitHub OAuth app](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/creating-an-oauth-app) | `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` | `http://localhost:14317/api/auth/callback/github` |
| [Microsoft web app](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-auth-code-flow) | `MICROSOFT_CLIENT_ID`, `MICROSOFT_CLIENT_SECRET` | `http://localhost:14317/api/auth/callback/microsoft` |
| [Discord application](https://docs.discord.com/developers/topics/oauth2) | `DISCORD_CLIENT_ID`, `DISCORD_CLIENT_SECRET` | `http://localhost:14317/api/auth/callback/discord` |

Keep client secrets on the server. Use test accounts. An ordinary sign-in never links accounts by matching email. See the [Blood server](apps/playground/main.blood) and [single-page UI](apps/playground/index.html).

## OAuth authorization server

The optional [OpenID Connect provider](docs/openid-provider.md) adds discovery, signed ID tokens, public key rotation and UserInfo.

Enable the [experimental OAuth issuer](docs/issuer.md) to let registered applications request a display name and account ID with authorization code and PKCE. See [how Blood Oath compares with OpenAuth](docs/openauth.md).

## User and service identities

[Identity subjects](docs/subjects.md) let a route accept a signed-in user or a service with a short-lived bearer token. The projects example exposes both through `GET /api/whoami` and keeps project ownership user-only.

[Scoped API keys](docs/api-keys.md) let machines access explicitly protected endpoints. The projects example requires `status:read` on `GET /api/machine/status`.

## Library API

Provide a clock, random source and `sql.Db`. The package uses Blood's `sql` and `http` packages. Add `sql.sqlite` or `sql.pg` to your application. The [storage guide](docs/storage.md) covers both drivers.

```blood
provide { std.sys.Host, sql.sqlite.Open("accounts.db", .{}) } {
    oath.install()?
    let login = oath.sign_up("Ada", "ada@example.org", "example passphrase")?
    if oath.get_session(login.token)? is .Some(session) {
        std.sys.Stdio.write_out("Hello, ${session.user.name}\n")?
    }
    oath.sign_out(login.token)?
}
```

Run `install()` at startup. It creates missing tables and indexes. Keep the database layer open while serving requests.

- `sign_up(name, email, password)` and `sign_in(email, password)` return a `Login`. Treat `login.token` as a secret. Only `login.session` is intended for JSON.
- `get_session(token)` returns an optional session with a user and an absolute `expires_at` in Unix seconds. A missing, expired or revoked session returns `.None`.
- `change_password(token, current, replacement)` checks the current password, revokes every existing session and returns a fresh login in one transaction after hashing.
- `list_sessions(token)` returns the caller's unexpired sessions, newest first. Each entry has a public `id`, a `current` flag, a `device` label, and Unix timestamps `created_at` and `expires_at`. Public IDs cannot authenticate requests.
- `revoke_session(token, id)` returns true when it removes another session belonging to the caller. It returns false for the current session, someone else's session or an inactive ID. Both functions require a live caller session.
- `sign_out(token)` is idempotent. `revoke_sessions(token)` requires an active session and signs that user out everywhere.
- Call `purge_expired()` periodically to reclaim storage. It also removes expired email tokens and OAuth attempts and returns the number of deleted sessions. Expiry is enforced even when cleanup has never run.

See [auth_tests.blood](packages/oath/auth_tests.blood) for complete examples including error handling.

## Email verification and recovery

The host application supplies a mailer and mounts the routes below. To gate new sessions on verification, follow the [required verification guide](docs/configuration.md#require-email-verification). Keep each returned `EmailToken` inside the delivery worker. Send the secret only to its returned `email` address. Never log it or include it in a requester's API response.

- Call `request_verification(session_token)` and mail the token. Within one hour, call `verify_email(session_token, token)` with an active session for the same account. Check `email_verified(session.user)` before granting access that requires ownership. By default, registration signs the user in immediately.
- New social accounts inherit the provider's verified email. Existing databases gain the new tables on `install()`. Older accounts can verify through the mail flow.
- Queue `request_password_reset(email)` behind a uniform public response. Unknown addresses and social-only accounts return `.None` to the worker. Mail the token when present. Call `reset_password(token, replacement)` within 15 minutes. Success revokes every session and requires a fresh sign-in.
- Only the latest token for each purpose works. The database stores digests. Password changes and resets cancel both types of pending token.

Rate-limit requests and submissions. Build links from a trusted HTTPS origin, keep secrets out of access logs and use POST for confirmation. See [email_tests.blood](packages/oath/email_tests.blood) and the [OWASP recovery guidance](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html).

## HTTP

Pass the incoming `http.Request` to `oath.handle(req, config.origin, config.rate_limits, config.policy)` with the same services in scope. Configure a canonical HTTPS origin without a trailing slash. HTTP is allowed only for localhost development. Never derive it from request headers. Every POST requires an exact matching Origin. Send JSON with `Content-Type: application/json` for requests with credentials. The handler accepts up to 8 KiB of JSON. Limit request sizes before buffering in the server too.

| Method and path under `/api/auth` | JSON fields | Success |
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

The `__Host-oath` cookie uses Secure, HttpOnly, SameSite=Lax and Path=/. Responses use `Cache-Control: no-store`. Invalid credentials return 401. Duplicate registration returns 409, which reveals whether an email is registered. See [http_tests.blood](packages/oath/http_tests.blood) for wire-format examples.

Both session management endpoints return 401 for an invalid caller. Individual revocation returns 400 for a malformed ID and 404 when no other active session matches. Use `/sign-out` to end the current session.

Run `install()` on existing databases to add the optional device labels. HTTP sign-ins derive a display hint from the User-Agent without storing the raw header or IP address. The label can be inaccurate or spoofed. Direct API logins and older sessions display “Unknown device”. Revocation applies to one sign-in, even if another session uses the same device. See [session tests](packages/oath/sessions_tests.blood).

### Passkeys

Enable [WebAuthn passkeys](docs/passkeys.md) with `"passkeys": true` on the server or `oath.Policy { passkeys: true }` in Blood. In the playground, sign in with a verified account, open **Passkeys** and add a device. Sign out and choose **Sign in with a passkey**. Accounts with TOTP still require a second step.

### Two-step sign-in

MFA is opt-in per account. The demo generates a temporary encryption key. For persistent use, configure a stable [server key](apps/server/README.md#authenticator-key). Upgrade every process sharing the database before enabling MFA. Older binaries do not check the new tables.

For embedded use, pass a random 32-byte key encoded as 64 hexadecimal characters to `oath.mfa_key`. Set `config.mfa = .Some(key)` before mounting. Call `oath.check_mfa_key(config.mfa)` after `install()` on startup. Dispatch `oath.is_mfa_route(req.route_id)` requests to `oath.handle_mfa(req, config.origin, key)` before dispatching other auth routes.

All POST requests require the configured Origin and JSON. Keep codes as strings to preserve leading zeroes.

| Route under `/api/auth` | Input | Response |
| --- | --- | --- |
| GET `/mfa/status` | Session cookie | 200 with `enabled` |
| POST `/mfa/setup` | Session cookie and `{"code":""}` for first setup, or an existing proof for replacement | 200 with a Base32 `secret`, `otpauth` provisioning `uri` and `qr_svg` |
| POST `/mfa/confirm` | Same session and `{"code":"012345"}` from the new authenticator | 200 with ten single-use recovery strings in `codes` |
| POST `/mfa/verify` | Challenge cookie and `code` from the authenticator or a recovery code | 200 with a full session, a new session cookie and an expired challenge cookie |

Start setup within five minutes of signing in. The pending setup lasts five minutes and is tied to that session. An existing authenticator stays active until confirmation. A replacement requires a fresh old-factor code or another unused recovery code at setup. A supplied recovery code is consumed immediately. Confirmation invalidates other sessions, pending challenges and previous recovery codes. Save the new codes before leaving the page. They cannot be retrieved later. There is no administrative reset or disable route.

For enrolled users, a valid password returns 202 with `{"mfaRequired":true}`. OAuth redirects to `/?mfa=1`. Both issue only a five-minute HttpOnly `__Host-oath-mfa` challenge cookie. Preserve all Set-Cookie headers. Complete verification before treating sign-in as successful. Invalid or expired proofs return 401. After five failed attempts in a five-minute window, wait until the window expires and sign in again. Password recovery preserves the factor.

The demo displays the QR code first, with an app link and a manual setup key for people who can’t scan. Blood callers can generate the same SVG with `setup.qr_svg()` on the enrollment returned by `begin_enrollment`. Render the SVG locally as an image, as in [the demo](apps/playground/index.html). All three representations contain the same secret. Keep them out of logs, caches and external QR services, and clear them after confirmation. The server still needs `OATH_MFA_KEY` to protect stored secrets.

For direct use, `begin_sign_in` and `social_sign_in` return `.SignedIn(login)`, `.Challenge(token)` or, with required email verification, `.Verification(token)`. Keep the challenge private and call `complete_mfa(key, token, code)`. The older `sign_in` and `complete_social` functions fail with `MfaRequired` for enrolled users. Enrollment uses `begin_enrollment`, `confirm_enrollment` and `mfa_enabled`. See [MFA tests](packages/oath/mfa_tests.blood).

Authenticator codes follow [RFC 6238](https://www.rfc-editor.org/rfc/rfc6238) with HMAC-SHA-1, six digits and 30-second steps. The verifier allows one adjacent step in either direction and rejects previously accepted or older steps. The database stores ChaCha20-Poly1305 encrypted seeds bound to the user ID, digests of random 128-bit recovery codes and digests of challenge tokens. Never log provisioning responses, recovery codes or cookies. The application still needs abuse controls and a protected deployment.

### Optional email routes

Route the following paths to `oath.handle_email(req, origin)` with a layer implementing `oath.Mailer`. Continue using the regular handler for other requests.

| Method and path under `/api/auth` | JSON body | Success |
| --- | --- | --- |
| POST `/send-verification-email` | `{}` | 204, requires a session or pending verification credential |
| POST `/verify-email` | `token` | 204, requires a matching session or pending verification credential |
| GET `/email-status` | — | 200, `{"verified":true}` or `{"verified":false}` for the current session |
| POST `/request-password-reset` | `email` | 204 after queuing, regardless of account existence |
| POST `/reset-password` | `token`, `newPassword` | 204, sign in again |

Implement `verification(message: oath.EmailToken)` to send the verification message. Implement `queue_reset(email: str)` to enqueue each accepted address before looking up the account. Malformed addresses receive 204 without queuing. Have the worker call `oath.request_password_reset(email, config.policy)` as described above. Report delivery or queue failures with `oath.Error.Unavailable`. Missing sessions return 401. Invalid, expired or consumed tokens return 400.

The [simulation layer](apps/playground/inbox.blood) runs the worker inline and stores readable mail in temporary SQLite. The demo's separate `POST /demo/inbox` requires the configured origin and a random `X-Demo-Inbox` key held in session storage. Only the example uses this key. Live mode omits these routes until you supply a mailer. See [HTTP tests](packages/oath/email_http_tests.blood) for a second implementation.

## Social sign-in

Use `oath.handle_with_providers(req, origin, providers)` to mount the built-in adapters alongside the email routes. Each configuration is optional. The request body selects `apple`, `google`, `github`, `discord`, `microsoft` or `oidc` and the callback path selects the same adapter.

```blood
let providers = oath.Providers {
    google: .Some(oath.GoogleConfig { client_id: google_id, client_secret: google_secret }),
    github: .Some(oath.GitHubConfig { client_id: github_id, client_secret: github_secret }),
    discord: .Some(oath.DiscordConfig { client_id: discord_id, client_secret: discord_secret }),
    microsoft: .Some(oath.MicrosoftConfig { client_id: microsoft_id, client_secret: microsoft_secret }),
}
oath.handle_with_providers(req, "https://app.example.org", providers)
```

### Google

The [Google adapter](packages/oath/google.blood) requests `openid email profile` using the authorization code flow and PKCE. It queries [Google UserInfo](https://developers.google.com/identity/openid-connect/openid-connect) with the resulting access token, requires `email_verified` and uses the stable `sub` identifier. It ignores the ID token. Register the callback path `/api/auth/callback/google` and start with `{"provider":"google"}`.

### GitHub

Register a [GitHub OAuth app](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/authorizing-oauth-apps) with the exact callback URL `https://app.example.org/api/auth/callback/github`, replacing the origin with yours. Run `oath.install()` again for an existing database. It adds the account and pending authorization tables.

Use the following handler in the application with a live HTTP client, a clock, secure randomness and a database. Load the client ID and secret from server-side configuration. Use a plain client without redirect, retry or default authorization middleware for the exchange.

```blood
priv fn auth_route(req: http.Request, config: oath.GitHubConfig) -> http.Response
    needs { sql.Db, std.sys.Clock, std.sys.Random, http.Client } {
    provide { oath.GitHub(config) } {
        oath.handle_with_social(req, "https://app.example.org")
    }
}
```

The social handler also serves the email and session routes. To start from the same origin, send a JSON POST and navigate to the returned URL.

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

The browser carries the PKCE verifier in a ten-minute `__Host-oath-oauth` HttpOnly cookie. Starting a second sign-in replaces that cookie. The GET callback binds the state to the verifier and the configured callback URL. It consumes the pending row before exchanging the code. A failed exchange requires starting again. For accounts without MFA, the successful response sets the normal session cookie, clears the verifier cookie and redirects to `/` with 303. Preserve both Set-Cookie headers. Avoid recording callback queries, cookies or provider request bodies in logs.

The GitHub adapter requests `read:user` and `user:email`. It requires a [verified primary email](https://docs.github.com/en/rest/users/emails) and identifies returning users by provider ID and stable numeric GitHub ID. Provider tokens are never persisted. A different identity with the same email gets 409. Social-only accounts cannot use password login. Provider profile changes do not overwrite local account details.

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

The local email must be verified before linking. In live mode a new password user needs a mailer for this step. Google, GitHub and Discord also require verified provider email. Microsoft requires only an authenticated subject for linking. The pending state binds the operation to the initiating session, callback and PKCE verifier. A session revoked during exchange cannot complete the link. An existing link conflict returns 409. Unlinking removes the local sign-in association only. It does not revoke the provider's consent grant.

For a custom transport use `list_accounts(token)`, `begin_link(origin, token)`, `complete_link(origin, token, callback)` and `unlink_account(token, provider)`. Route states starting with `link.` to `complete_link`. The built-in multi-provider handler checks which remaining providers are configured. Direct and custom-provider integrations count all stored links, so keep their providers available. See [account tests](packages/oath/accounts_tests.blood).

### Other providers

The [Provider service](packages/oath/oauth.blood) borrows the provider boundary from [Goth](https://github.com/markbates/goth/blob/master/provider.go). Implement a Blood layer with a stable `id`, an `authorize` URL builder using the supplied state and S256 challenge, and `fetch_user` to redeem the code using the verifier and return a verified identity. For subject-only identities, set `linked_only: true` to require prior explicit linking and prevent registration. The layer owns its credentials and outbound requests. Bind one provider per handler scope. [ExampleProvider](packages/oath/oauth_tests.blood) shows a layer used only in tests.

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

Run `blood test --engine native --release packages/oath/concurrency_tests.blood` for [native SQLite races](packages/oath/concurrency_tests.blood). The [server smoke suite](CONTRIBUTING.md#standalone-server) adds synchronized HTTP requests. Blood pool tasks compete for the same SQLite writer. A file-backed MFA test reopens the database to check the committed sessions, proof usage and audit events. Other tests use isolated in-memory databases. A forced password change between credential lookup and issuance checks the stale-snapshot path deterministically.

The HTTP checks release multiple clients together against one server with a temporary database. They cover duplicate registration, rate limits, verification, password reset, two challenges sharing one recovery proof and two proofs sharing one challenge. They check the winning password and that losing MFA requests preserve unused credentials. Concurrent clients can still be serialized by the server. The separate SQLite upgrade suite below exercises two server processes.

### SQLite upgrades and recovery

Run `mise run resilience` from a checkout with Python 3.12+ and Git history that includes `2fc3728`. The test builds that earlier server and creates disposable accounts in a temporary SQLite database. The current server opens the same file and checks that existing passwords and sessions still work and signed-out sessions stay invalid.

The test injects a failed session deletion and a missing user table, checks rollback and readiness, then restores access. Two server processes race to revoke one account’s sessions. Only one may succeed. The test also kills the sole server after acknowledged writes, restarts it and checks the sessions and database integrity.

For a larger local run, use `mise run resilience -- --workers 24 --reads 12000`. Each phase checks 12,000 session responses over reusable loopback connections, first before revocation and then after. The reported throughput and p95 latency include the Python client. They cover session reads on this machine and exclude password hashing, TLS and network latency.

### Local release candidates

Run `mise run release` to package the committed server, Docker image and four SDKs. See [release checks and installation](docs/releases.md#build-a-local-release-candidate) for prerequisites and the Docker-free option.

### Replay models

The replay test explores all states in the finite [authentication models](packages/oath/replay_tests.blood) using Blood's [verify package](https://github.com/anomalyco/blood/tree/v0.0.20/pkg/verify). Each case checks its invariants and reachable state count.

| Case | States | Property |
| --- | ---: | --- |
| OAuth callback | 10 | Only a matching, unexpired state can be claimed and issue at most one session. |
| Email confirmation | 8 | Wrong owner, wrong purpose, expired and replaced tokens cannot be consumed. |
| Password reset | 32 | Two callers may pass the initial lookup. Only one can commit. |
| MFA proof | 6 | Two challenges sharing a code cannot both issue sessions. |
| Password rotation | 7 | An old password check cannot create a session or challenge after a change or reset. |
| Recovery transaction | 26 | Proof consumption, session issuance and audit records commit together. Rollback permits a retry. Revocation closes the challenges and any session they issued. |

Five negative controls require the checker to find counterexamples when a model omits the password recheck, consumes a proof on rollback, records an aborted transaction, accepts a reused proof or retains a revoked session. These changes exist only in the test models.

The models assume atomic database claims. The recovery model gives one writer exclusive access from reservation to commit or rollback. Exhaustive coverage applies to these bounded state machines. Database behavior is exercised separately by the native tests. Cryptography, network behavior and the full implementation remain outside the proof.

## Authentication events

See [authentication events](docs/events.md) for the redacted audit stream, `oath.EventSink` hooks, retention and cursor handling. Direct `sign_out` calls now require `std.sys.Clock` alongside `sql.Db` to timestamp the event.

## Configuration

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

Override only the fields you need. For example, allow five sign-ins per two minutes and use the same two-minute window for the other routes with their default counts.

```blood
let config = oath.Config {
    origin: "https://app.example.org",
    rate_limits: oath.RateLimits { sign_in: 5, window_seconds: 120 },
}
```

Pass the same config to `oath.mount(mut b, config)?` and its `config.rate_limits` before the optional policy argument to `handle`, `handle_with_providers`, `handle_with_social` or `handle_email`. Omitting that argument selects defaults. See the [embedded example](apps/playground/main.blood) and [standalone JSON settings](apps/server/README.md#configuration).

The Blood fields are `enabled`, `window_seconds`, `sign_in`, `sign_up`, `change_password`, `password_reset` and `verification_email`. The window accepts 1–86,400 seconds and each count accepts 1–2,147,483,647. Mounting rejects invalid values even when disabled. For local development, `enabled: false` bypasses these counters and leaves MFA checks in place. Existing counters keep their original expiry across restarts. New counts apply immediately, and new window lengths take effect on the next window.

Excess requests receive HTTP 429 with `RATE_LIMITED` and a `Retry-After` header in seconds. Retries leave the deadline unchanged. Reset requests for unknown addresses use the same allowance. A counter storage failure returns 503. MFA has its own [failed-code limit](#two-step-sign-in).

Run `oath.install()` at startup and `oath.purge_expired()` periodically to remove expired counters. The standalone server does both. The counter table stores a digest of the route and address, a count and an expiry. Direct library calls bypass these HTTP limits. Apply traffic limits at the edge too, since clients can rotate addresses or exhaust another user’s allowance.

## Defaults and limits

- Email addresses use a restricted ASCII format. The whole address is trimmed and lowercased. Names are trimmed and limited to 128 bytes. Passwords are preserved exactly and must be 8–1024 UTF-8 bytes.
- Password hashes use Argon2id with a random 16-byte salt encoded as hex and a 32-byte output. The parameters follow the [OWASP baseline](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html) of 19 MiB, two passes and one lane. The schema assumes these parameters. Changing them requires a migration.
- Sessions use 32 random bytes, store only a SHA-256 digest of the token, and expire after seven days without sliding renewal.
- The application must provide HTTPS, abuse controls and network-level rate limits. Plugins are outside this release.
