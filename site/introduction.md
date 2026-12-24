Blood Oath handles sign-in and sessions for your app. Embed it in Blood or run a JSON API for your backend.

> **Experimental** — Blood’s cryptography and TLS are unaudited. Use disposable accounts on a private test system. Keep Oath out of production.

## Quick start

**Building a Blood app?** [Install the library](../docs/embedded.md) with `blood pkg add` and run your first session in memory. No separate server is required.

**Using another backend?** Start the JSON API on your machine or a development server with Git, Docker Compose v2 and curl.

```sh
git clone https://github.com/FR0NK3NST33N/blood-oath.git
cd blood-oath
cp -n .env.example .env
docker compose up --build -d --wait
curl -i http://localhost:8787/readyz
```

Expect HTTP 204. [Create your first session](../apps/server/README.md#test-a-session), then stop the service with `docker compose down`. SQLite data stays in the Docker volume. See [run from source](../README.md#run-locally) for native builds and [server setup](../apps/server/README.md#run-on-a-private-test-server) for remote access.

## Choose an integration

- **[Try the playground](../README.md#try-the-example-app)** for a browser UI with simulated providers and an inbox. This example requires [Blood](../README.md#install-blood-for-native-development).
- **[Embed in Blood](../README.md#embed-oath-in-a-blood-service)** to protect routes in your application and access the signed-in user inside request handlers.
- **[Connect a backend](../README.md#use-oath-from-another-backend)** to check sessions from Node.js, Go, ASP.NET Core or Rust.

## Sign-in methods

Start with [email and password](../README.md#http), add [social sign-in](../README.md#social-sign-in) with Google, GitHub, Discord, a linked Microsoft account, [Apple](../docs/apple.md) or an [OpenID Connect provider](../docs/oidc.md). Users can also register [passkeys](../docs/passkeys.md) or enroll an [authenticator app](../README.md#two-step-sign-in).

## Compatibility

Blood Oath takes inspiration from [Better Auth](https://better-auth.com/). It uses its own [session format](../contracts/v1/README.md) and requires a separate client.

[MIT license](../LICENSE) · [Security policy](../SECURITY.md) · [Server releases](../docs/releases.md)
