# Standalone Blood Oath

This experimental HTTP service uses the same library as the [embedded example](../../examples/blood-api/README.md). It serves JSON under `/api/auth`. Use your own frontend or enable the [hosted account page](../../docs/hosted-ui.md). The binary includes no demo identities, simulated inbox or application tables. Use disposable accounts while Blood's cryptography and TLS remain unaudited.

## Run locally

Start with [installation](../../README.md#run-locally). If you started Docker Compose, skip to [test a session](#test-a-session). For a native development server, run `blood run oathserver.main -- serve` from the repository root. To build a reusable executable instead, run

```sh
mkdir -p bin
blood build oathserver.main --release -o bin/oath
./bin/oath --help
./bin/oath serve --config apps/server/oath.example.json
```

Without `--config`, `oath serve` uses the same settings as [the example](oath.example.json). The server binds IPv4 loopback on port 8787, opens `./oath.db`, installs the schema and enables password authentication. Run one instance per SQLite file. For PostgreSQL, see the [storage guide](../../docs/storage.md). Stop with Ctrl-C or SIGTERM to drain requests.

## Test a session

Use a separate cookie jar from the other localhost examples. Cookies on the same host can cross ports. In a second shell, try the following with a fresh test address.

```sh
base=http://localhost:8787
jar=$(mktemp)
curl -i "$base/readyz"
curl -fsS -c "$jar" -H "Origin: $base" -H 'Content-Type: application/json' \
  -d '{"name":"Ada","email":"ada@example.org","password":"example passphrase"}' \
  "$base/api/auth/sign-up/email"
curl -fsS -b "$jar" "$base/api/auth/get-session"
curl -fsS -b "$jar" -H "Origin: $base" -X POST "$base/api/auth/sign-out"
curl -fsS -b "$jar" "$base/api/auth/get-session"
rm "$jar"
```

Expect 204 from the readiness check. Registration creates the account and sets a cookie. The first session lookup returns the user and expiry. The second returns JSON `null` even when sent the old cookie. To repeat with the same account, replace `sign-up/email` with `sign-in/email` and omit `name` from the request. See the [route reference](../../README.md#http) for session and account management. Enable [email delivery](#email-delivery) to verify password accounts before provider linking or to support password recovery.

## Service accounts

Use `oath service create NAME`, `oath service issue ID` and `oath service disable ID` with the same database configuration as the server. See [identity subjects](../../docs/subjects.md) for a complete example and the `/api/auth/get-subject` contract.

For scoped machine access, see [API key provisioning, lookup and rotation](../../docs/api-keys.md).

## Configuration

For a native build, run `cp -n apps/server/oath.example.json oath.json`, edit the copy and start `./bin/oath serve --config oath.json`. For a container, start from [container.json](container.json) and use the [Compose settings](#docker-compose). Supply the listener, origin, provider flags and database settings for your chosen driver. The optional [authentication policy fields](../../docs/configuration.md) and `rateLimits` support partial overrides. Unknown keys are rejected.

| Field | Meaning |
| --- | --- |
| `origin` | Exact public HTTPS origin, or HTTP on localhost. Omit trailing slash and default port. Auth requests must carry its Host including any non-default port. POST requests must also carry the exact Origin. |
| `bind` | `127.0.0.1` for local use or `0.0.0.0` inside an isolated network. |
| `port` | Internal TCP port from 1 through 65535. |
| `databaseDriver` | Defaults to `sqlite`. For `postgres`, supply `OATH_DATABASE_URL` and omit `database`. See [the PostgreSQL example](oath.postgres.example.json). |
| `database` | Persistent SQLite file relative to the working directory or an absolute path. The parent directory must exist and allow the service to write the database and its sidecars. |
| `google` | Set true to read `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` from the server environment. |
| `openidProvider` | Defaults to false. Enable [OpenID Connect issuance](../../docs/openid-provider.md) with `oauthClients`, `hostedUi`, `OATH_OIDC_KEY_FILE` and OpenSSL. Proxy `/.well-known/openid-configuration` too. |
| `oauthClients` | Empty by default. Register public clients for the [OAuth issuer](../../docs/issuer.md). Requires `hostedUi` and proxying `/oauth/*`. |
| `hostedUi` | Defaults to false. Serve sign-in and account management at `/auth`. Proxy `/auth` and `/auth/*` alongside `/api/auth/*`. |
| `uiTheme` | Choose `ruby` (default), `forest` or `ocean`. The page uses `appName` for branding. |
| `passkeys` | Defaults to false. Enable [passkey enrollment and sign-in](../../docs/passkeys.md) for verified accounts. |
| `apple` | Defaults to false. Set `APPLE_CLIENT_ID` and `APPLE_CLIENT_SECRET` and register an HTTPS domain for [Sign in with Apple](../../docs/apple.md). |
| `oidcIssuer` | Optional HTTPS issuer. Set `OIDC_CLIENT_ID` and `OIDC_CLIENT_SECRET` for [OpenID Connect](../../docs/oidc.md). |
| `microsoft` | Defaults to false. Enable with `MICROSOFT_CLIENT_ID` and `MICROSOFT_CLIENT_SECRET`. Requires [explicit linking](../../README.md#microsoft) before sign-in. |
| `discord` | Defaults to false. Enable with `DISCORD_CLIENT_ID` and `DISCORD_CLIENT_SECRET`. Requires verified Discord email. |
| `github` | Set true to read `GITHUB_CLIENT_ID` and `GITHUB_CLIENT_SECRET` from the server environment. |
| `mail` | Optional. Set true to mount verification and recovery routes with an authenticated mail relay. Defaults to false. |
| `auditRetentionDays` | Optional [authentication event](../../docs/events.md) retention, 1–3650 days. Defaults to 30. |
| `rateLimits` | Optional [per-address HTTP limits](../../README.md#http-rate-limits). Omitted values inherit the defaults below. |

```json
{
  "enabled": true,
  "windowSeconds": 60,
  "signIn": 10,
  "signUp": 5,
  "changePassword": 5,
  "passwordReset": 3,
  "verificationEmail": 3
}
```

For example, add `"rateLimits": {"signIn": 5, "windowSeconds": 120}` at the top level of the configuration file and restart the server. The window applies to all routes. The two mail settings take effect only in applications with mail routes mounted. To bypass HTTP limits locally, set `"rateLimits": {"enabled": false}`. MFA still checks codes and limits failed attempts.

Enabled providers require both values at startup. Register the public origin plus `/api/auth/callback/{provider}`, using the lowercase provider name (`apple`, `google`, `github`, `discord`, `microsoft` or `oidc`). A successful OAuth callback returns to `/auth` when the hosted UI is enabled and to `/` otherwise. Keep credentials out of the JSON file and the image.

## Email delivery

Add these fields to the top level of your server JSON to require verified email for new password sessions. Omit the password override if you want optional verification and password recovery.

```json
{
  "mail": true,
  "password": { "requireEmailVerification": true },
  "email": { "verificationExpiresIn": 3600, "resetExpiresIn": 900 }
}
```

Set the following environment variables before launching the binary or Compose. The relay can read every verification and reset secret. Use a trusted service and keep request bodies out of logs.

| Variable | Value |
| --- | --- |
| `OATH_MAIL_URL` | Public HTTPS endpoint without userinfo, query or fragment. For local testing with a localhost HTTP origin, an HTTP relay at literal `127.0.0.1` is also accepted. |
| `OATH_MAIL_TOKEN` | Bearer token for the relay. |
| `OATH_MAIL_FROM` | Sender email address authorized by your relay. |

Oath sends a JSON POST with `Authorization: Bearer …` and four string fields, `from`, `to`, `subject` and `text`. Configure an HTTP mail provider that accepts this format, or adapt your delivery service. A 2xx response means accepted for delivery. Redirects and other responses fail. The transport has a three-second deadline and a 16 KiB response limit. No external requests are made by the test suite for mail.

**Frontend integration.** The hosted page handles verification and reset links at `/auth`. When hosted UI is disabled, the message contains a link to the configured origin with a fragment of `/#verify-email=TOKEN` or `/#reset-password=TOKEN`. Serve your frontend at the root. Read the fragment before loading third-party scripts, clear it with `history.replaceState`, and keep the token in memory. Ask for confirmation or a new password before POSTing to the [corresponding route](../../README.md#email-verification-and-recovery). Verification requires the original browser cookie. See [required verification](../../docs/configuration.md#require-email-verification) for the 202 response and follow-up sign-in.

**Delivery behavior.** Verification sends synchronously. A relay failure returns 500. Reset requests return 204 after queuing a valid address, before account lookup. The database queue temporarily contains normalized addresses and timestamps, never tokens. Duplicate pending addresses coalesce. The server claims one job per second, discards jobs aged five minutes or more and clears queued jobs when started with mail disabled. Only password accounts receive reset messages. A failed or interrupted delivery can lose a claimed job. Request a fresh link to retry. Relay calls run on the server loop and can delay other requests. This implementation is intended for low-volume testing.

The [server smoke test](../../CONTRIBUTING.md#standalone-server) exercises the full flow with a disposable local HTTP receiver, including sign-in after verification, reset replay rejection and session revocation.

## Authenticator key

Set `OATH_MFA_KEY` to a cryptographically random 32-byte value encoded as 64 hexadecimal characters. Generate it once, for example with `openssl rand -hex 32`, and keep it in a secret manager separate from SQLite. Supply the same value at each launch. Compose passes through the variable when set. The key stays out of the JSON file. The standalone server has no enrollment UI. Use the [MFA HTTP endpoints](../../README.md#two-step-sign-in) from your application.

Without a key, MFA routes are disabled on an unenrolled database. After enrollment the server checks the configured key against a stored factor on startup and refuses a missing or mismatched key. Back up the key separately. There is no automatic key rotation. Never run older server versions against an MFA-enabled database.

## Docker Compose

Follow the [Docker quick start](../../README.md#start-the-api-with-docker) to build the image. Compose reads `.env` from the project directory. These settings affect Compose only.

| Variable | Behavior |
| --- | --- |
| `OATH_DATA` | The [example environment](../../.env.example) selects the named volume `oath-data`. Without this setting, Compose mounts `./data` for compatibility. Both appear at `/data` in the container. |
| `OATH_CONFIG` | Defaults to `./apps/server/container.json`. To customize it, run `cp -n apps/server/container.json oath.json` and set `OATH_CONFIG=./oath.json` in `.env`. The file must exist before startup. |
| `OATH_HOST_PORT` | Defaults to 8787 on host loopback. For port 18787, set `OATH_HOST_PORT=18787` and change `origin` in your custom file to `http://localhost:18787`. Use that port for curl and your client. |

Keep `bind` at `0.0.0.0` and `port` at 8787 **inside the container**. The SQLite path must stay under `/data`. The container runs as UID and GID 10001. For a Linux bind mount, give that account write access to the directory. If you see `Connection` on first startup, check permissions and free space on the filesystem backing Docker or the host directory.

Run `docker compose up -d --force-recreate --wait` after changing settings. Check `docker compose ps` and `docker compose logs auth` if startup fails. Compose forwards the provider, mail, MFA and PostgreSQL variables listed in this guide. Enable matching features in the JSON configuration. Keep credentials out of Git.

Use `docker compose down` to stop. Adding `-v` deletes the named volume. Changing the project name or storage mount can select a different database. It does not migrate accounts.

## Run on a private test server

Run the [Docker quick start](../../README.md#start-the-api-with-docker) or the native build on the server. Keep the default loopback listener and run the readiness check there. To try the session example from your laptop, open an SSH tunnel in a separate terminal. Replace the destination with your SSH user and host.

```sh
ssh -N -L 127.0.0.1:8787:127.0.0.1:8787 user@dev.example.org
```

Leave the tunnel open and use `http://localhost:8787` in the [session walkthrough](#test-a-session) on your laptop. Use the literal hostname `localhost` so the Host and Origin checks match. Close the tunnel with Ctrl-C. For a private application with its own HTTPS hostname, configure the proxy below instead. Never expose the simulated playground to the network.

## Proxy and backend integration

Place the frontend, application API and auth routes behind one public origin. For example, within the TLS virtual host for `app.example.org`, set the configured origin to `https://app.example.org` and use this [NGINX proxy configuration](https://nginx.org/en/docs/http/ngx_http_proxy_module.html).

```nginx
location ^~ /api/auth/ {
    proxy_pass http://127.0.0.1:8787;
    proxy_set_header Host app.example.org;
    proxy_cache off;
    access_log off;
}
```

Preserve the original Origin header, request path, query string and all Set-Cookie response headers. Keep callback codes, cookies, credentials and payloads out of logs. Apply rate limits and request size limits at the edge. Oath ignores forwarded host headers. Keep the plain HTTP listener private and use authenticated encryption for any cross-host hop.

An application backend can check `GET /api/auth/get-session` over that private connection. Set the configured Host, pass only the incoming `__Host-oath` cookie, disable redirects and caching, and bound the request time. Accept only a valid 200 session payload. Treat `null` as anonymous and transport, status or decoding failures as unavailable. Use the authenticated user ID to enforce application-specific ownership.

## Operations and checks

- `GET /healthz` returns 204 while the server is responding. `GET /readyz` returns 204 when it can read the users table and 503 on failure. These probes accept an internal Host and return no account data.
- Expiry checks apply on access. Cleanup runs on startup and every minute. A failed periodic cleanup emits a warning and retries on the next tick.
- The [native checks](../../README.md#verification) include [configuration and route tests](server_tests.blood). The [smoke test](../../CONTRIBUTING.md#standalone-server) requires Python 3 and exercises the compiled CLI with a temporary database, process restarts, TOTP interoperability, recovery codes, key mismatch rejection, revocation and graceful shutdown.
- To test QR enrollment independently, install `resvg-py`, `Pillow` and `zxing-cpp` in a Python virtual environment. After [building the CLI](#run-locally), run `python apps/server/smoke.py --check-qr` from the repository root. This renders and scans all three QR sizes at the demo’s display width.
