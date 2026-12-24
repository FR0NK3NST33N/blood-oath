# Standalone Blood Oath

Serve JSON at `/api/auth` with your own frontend or enable [hosted sign-in](../../docs/hosted-ui.md) at `/auth`. This service is experimental. Use disposable accounts while Blood’s cryptography and TLS remain unaudited.

## Run locally

Already running [Docker Compose](../../README.md#start-the-api-with-docker)? Skip to [test a session](#test-a-session).

After [native setup](../../README.md#install-blood-for-native-development), start a development server from the repository root.

```sh Server
blood run oathserver.main -- serve
```

The default server listens on IPv4 loopback at port `8787` and installs the schema in `./oath.db`. Use one process per SQLite file or [configure PostgreSQL](../../docs/storage.md). Press Ctrl-C or send SIGTERM to drain requests.

Run `./bin/oath migrate --status [--config FILE.json]` to check the database before startup. Follow the [backup and migration guide](../../docs/storage.md#schema-migrations) before upgrading an existing installation.

<details>
<summary>Build a reusable executable</summary>

```sh
mkdir -p bin
blood build oathserver.main --release -o bin/oath
./bin/oath --help
./bin/oath serve --config apps/server/oath.example.json
```

Omitting `--config` uses the [example settings](oath.example.json).

</details>

## Test a session

Use a separate cookie jar from the other localhost examples. Cookies on the same host can cross ports. Keep the following commands in a second shell. Expect `204` when the database is ready.

```sh
base=http://localhost:8787
jar=$(mktemp)
curl -i "$base/readyz"
```

Register a fresh address and save its cookie. The session lookup should return the user and expiry.

```sh Register and check
curl -fsS -c "$jar" -H "Origin: $base" -H 'Content-Type: application/json' \
  -d '{"name":"Ada","email":"ada@example.org","password":"example passphrase"}' \
  "$base/api/auth/sign-up/email"
curl -fsS -b "$jar" "$base/api/auth/get-session"
```

Sign out and send the old cookie again. The response should now be `null`.

```sh Revoke and check
curl -fsS -b "$jar" -H "Origin: $base" -X POST "$base/api/auth/sign-out"
curl -fsS -b "$jar" "$base/api/auth/get-session"
rm "$jar"
```

To reuse the account, change `sign-up/email` to `sign-in/email` and omit `name`. See [HTTP endpoints](../../README.md#http) for the full contract.

## Service accounts

Use `oath service create NAME`, `oath service issue ID` and `oath service disable ID` with the same database configuration as the server. See [identity subjects](../../docs/subjects.md) for a complete example and the `/api/auth/get-subject` contract.

For scoped machine access, see [API key provisioning, lookup and rotation](../../docs/api-keys.md).

## Configuration

Copy the [native example](oath.example.json), edit `oath.json`, then start the binary. Containers use [Compose settings](#docker-compose).

```sh
cp -n apps/server/oath.example.json oath.json
```

```sh Server
./bin/oath serve --config oath.json
```

Override individual [policy fields](../../docs/configuration.md) or `rateLimits`. Unknown keys fail startup.

### Listener and database

| Field | Meaning |
| --- | --- |
| `origin` | Exact public HTTPS origin, or HTTP on localhost. Omit trailing slash and default port. Auth requests must carry its Host including any non-default port. Send the exact Origin on account API POSTs. |
| `bind` | `127.0.0.1` for local use or `0.0.0.0` inside an isolated network. |
| `port` | Internal TCP port from 1 through 65535. |
| `databaseDriver` | Defaults to `sqlite`. For `postgres`, supply `OATH_DATABASE_URL` and omit `database`. See [the PostgreSQL example](oath.postgres.example.json). |
| `database` | Persistent SQLite file relative to the working directory or an absolute path. The parent directory must exist and allow the service to write the database and its sidecars. |

### Account features

| Field | Meaning |
| --- | --- |
| `openidProvider` | Defaults to false. Enable [OpenID Connect issuance](../../docs/openid-provider.md) with `oauthClients`, `hostedUi`, `OATH_OIDC_KEY_FILE` and OpenSSL. Proxy `/.well-known/openid-configuration` too. |
| `plugins.openAuth.enabled` | Enable [OpenAuth SDK compatibility](../../docs/openauth.md#keep-the-openauth-client) for explicitly registered clients. Defaults to false. |
| `oauthClients` | Empty by default. Register public clients for the [OAuth issuer](../../docs/issuer.md). Requires `hostedUi` and proxying `/oauth/*`. Optional [accessTokens](../../docs/issuer.md#choose-an-access-token-strategy) selects opaque or JWT per client. JWT requires `openidProvider` and an API audience. |
| `plugins` | [Select built-in plugins](../../docs/configuration.md#select-plugins). Omit to preserve service and API key access. Use `{}` to disable both. |
| `hostedUi` | Defaults to false. Serve sign-in and account management at `/auth`. Proxy `/auth` and `/auth/*` alongside `/api/auth/*`. |
| `appearance` | [Customize the hosted page](../../docs/hosted-ui.md#customize-the-page) with a layout, logo, colors, text and footer links. Defaults to a centered form with the keyhole logo. |
| `uiTheme` | Choose `ruby` (default), `forest` or `ocean`. The page uses `appName` for branding. |
| `passkeys` | Defaults to false. Enable [passkey enrollment and sign-in](../../docs/passkeys.md) for verified accounts. |
| `mail` | Optional. Set true to mount verification and recovery routes with an authenticated mail relay. Defaults to false. |
| `auditRetentionDays` | Optional [authentication event](../../docs/events.md) retention, 1–3650 days. Defaults to 30. |
| `secondaryStorage` | Optional [Redis rate counters](../../docs/storage.md#optional-redis-rate-limits). Set `OATH_REDIS_PASSWORD` separately. SQL is the default. |
| `rateLimits` | Optional [per-address HTTP limits](../../README.md#http-rate-limits). Omitted values inherit the defaults below. |

### Social providers

| Field | Credentials |
| --- | --- |
| `google` | Set true to read `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` from the server environment. |
| `apple` | Defaults to false. Set `APPLE_CLIENT_ID` and `APPLE_CLIENT_SECRET` and register an HTTPS domain for [Sign in with Apple](../../docs/apple.md). |
| `oidcIssuer` | Optional HTTPS issuer. Set `OIDC_CLIENT_ID` and `OIDC_CLIENT_SECRET` for [OpenID Connect](../../docs/oidc.md). |
| `microsoft` | Defaults to false. Enable with `MICROSOFT_CLIENT_ID` and `MICROSOFT_CLIENT_SECRET`. Requires [explicit linking](../../README.md#microsoft) before sign-in. |
| `discord` | Defaults to false. Enable with `DISCORD_CLIENT_ID` and `DISCORD_CLIENT_SECRET`. Requires verified Discord email. |
| `github` | Set true to read `GITHUB_CLIENT_ID` and `GITHUB_CLIENT_SECRET` from the server environment. |

Register `{origin}/api/auth/callback/{provider}` with the lowercase provider name. Set both credentials in the server environment. Successful callbacks return to `/auth` with hosted UI or `/` otherwise.

### Rate limit defaults

The `rateLimits` object accepts these settings.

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

### Handle email links

The [hosted page](../../docs/hosted-ui.md) handles both flows at `/auth`. For your own frontend, serve `/` on the configured origin.

1. Read `/#verify-email=TOKEN` or `/#reset-password=TOKEN` before loading third-party scripts.
2. Clear the fragment with `history.replaceState` and keep the token in memory.
3. Ask for confirmation or a new password, then POST to the [email endpoint](../../README.md#optional-email-routes).

Verification requires the original browser cookie. See [required verification](../../docs/configuration.md#require-email-verification) for the `202` response and follow-up sign-in.

### Delivery failures

- Verification waits for the relay. A failed send returns `500`.
- Reset requests return `204` before account lookup. Only password accounts receive mail. Request another link if a send fails.
- Relay calls can delay other requests. Use this implementation for low-volume testing.

<details>
<summary>Reset queue and expiry</summary>

The database stores normalized addresses and timestamps. Duplicate pending addresses coalesce. The server claims one job per second, drops jobs after five minutes and clears the queue on startup if mail is disabled. Interrupted deliveries can lose a claimed job.

</details>

The [server smoke test](../../CONTRIBUTING.md#standalone-server) exercises the full flow with a disposable local HTTP receiver, including sign-in after verification, reset replay rejection and session revocation.

## Authenticator key

Generate a 32-byte key once. Store the 64 hexadecimal characters in a secret manager and back them up separately from the database.

```sh
openssl rand -hex 32
```

Supply the same `OATH_MFA_KEY` at every launch. Compose forwards it from the environment. Use the [hosted UI](../../docs/hosted-ui.md) for enrollment or call the [MFA endpoints](../../README.md#two-step-sign-in).

Without a key, MFA routes are disabled on an unenrolled database. After enrollment the server checks the configured key against a stored factor on startup and refuses a missing or mismatched key. There is no automatic key rotation. Never run older server versions against an MFA-enabled database.

## Docker Compose

Follow the [Docker quick start](../../README.md#start-the-api-with-docker) to build the image. Compose reads `.env` from the project directory. These settings affect Compose only.

| Variable | Behavior |
| --- | --- |
| `OATH_DATA` | The [example environment](../../.env.example) selects the named volume `oath-data`. Without this setting, Compose mounts `./data` for compatibility. Both appear at `/data` in the container. |
| `OATH_CONFIG` | Defaults to `./apps/server/container.json`. To customize it, run `cp -n apps/server/container.json oath.json` and set `OATH_CONFIG=./oath.json` in `.env`. The file must exist before startup. |
| `OATH_HOST_PORT` | Defaults to 8787 on host loopback. For port 18787, set `OATH_HOST_PORT=18787` and change `origin` in your custom file to `http://localhost:18787`. Use that port for curl and your client. |

Keep `bind` at `0.0.0.0` and `port` at 8787 **inside the container**. The SQLite path must stay under `/data`. The container runs as UID and GID 10001. For a Linux bind mount, give that account write access to the directory. If you see `Connection` on first startup, check permissions and free space on the filesystem backing Docker or the host directory.

Recreate the service after changing settings. Compose forwards provider, mail, MFA and PostgreSQL variables. Enable the corresponding features in JSON and keep credentials out of Git.

```sh
docker compose up -d --force-recreate --wait
```

If startup fails, inspect the service and logs.

```sh
docker compose ps
docker compose logs auth
```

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

For hosted sign-in, apply the same proxy settings to `/auth` and `/auth/*`. The [issuer](../../docs/issuer.md) also needs `/oauth/*`.

Preserve the original Origin header, request path, query string and all Set-Cookie response headers. Keep callback codes, cookies, credentials and payloads out of logs. Apply rate limits and request size limits at the edge. Oath ignores forwarded host headers. Keep the plain HTTP listener private and use authenticated encryption for any cross-host hop.

### Validate a backend request

1. Call `GET /api/auth/get-session` over the private connection. Set the configured Host and forward only the `__Host-oath` cookie.
2. Set a deadline and disable redirects and caching.
3. Accept only a valid [session response](../../contracts/v1/README.md). Treat `null` as anonymous and lookup failures as unavailable.
4. Check ownership using the authenticated user ID.

## Operations and checks

- `GET /healthz` returns 204 while the server is responding. `GET /readyz` returns 204 when it can read the users table and 503 on failure. These probes accept an internal Host and return no account data.
- Expiry checks apply on access. Cleanup runs on startup and every minute. A failed periodic cleanup emits a warning and retries on the next tick.
- The [native checks](../../README.md#verification) include [configuration and route tests](server_tests.blood). The [smoke test](../../CONTRIBUTING.md#standalone-server) requires Python 3 and exercises the compiled CLI with a temporary database, process restarts, TOTP interoperability, recovery codes, key mismatch rejection, revocation and graceful shutdown.
- To test QR enrollment independently, install `resvg-py`, `Pillow` and `zxing-cpp` in a Python virtual environment. After [building the CLI](#run-locally), run `python apps/server/smoke.py --check-qr` from the repository root. This renders and scans all three QR sizes at the demo’s display width.
