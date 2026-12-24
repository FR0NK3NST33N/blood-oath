Blood Oath handles sign-in and sessions. Embed it in a Blood app or serve a JSON API for another backend.

> **Experimental** — Blood’s cryptography and TLS are unaudited. Use disposable accounts only. Keep Oath out of production.

## Quick start

<div id="choose-an-integration">

- [**Embed in Blood** Create a session with in-memory SQLite.](../docs/embedded.md)
- [**Run the server** Test the JSON API with curl.](../apps/server/README.md#run-locally)
- [**Try the playground** Sign in with a simulated inbox.](../README.md#try-the-example-app)

</div>

<details>
<summary>Start the API with Docker</summary>

You’ll need Git, Docker Compose v2 and curl. For a remote machine, see [private server setup](../apps/server/README.md#run-on-a-private-test-server).

```sh
git clone https://github.com/FR0NK3NST33N/blood-oath.git
cd blood-oath
cp -n .env.example .env
docker compose up --build -d --wait
curl -i http://localhost:8787/readyz
```

HTTP 204 means the API is ready. [Create a session](../apps/server/README.md#test-a-session) or [connect your backend](../README.md#use-oath-from-another-backend). To stop the server, run `docker compose down`. Your SQLite data stays in the Docker volume.

</details>

## Sign-in methods

- [Email and password](../README.md#http) with optional [verification and recovery](../README.md#email-verification-and-recovery)
- [Passkeys](../docs/passkeys.md) or [two-step sign-in](../README.md#two-step-sign-in) with an authenticator app
- [Social sign-in](../README.md#social-sign-in) with Google, GitHub, Discord, linked Microsoft accounts or [Apple](../docs/apple.md)
- [OpenID Connect](../docs/oidc.md) for your own identity provider

## Compatibility

Use the [Oath clients](../README.md#use-oath-from-another-backend) for Node.js, Go, ASP.NET Core or Rust. Better Auth clients can’t read [Oath sessions](../contracts/v1/README.md).

[MIT license](../LICENSE) · [Security policy](../SECURITY.md) · [Server releases](../docs/releases.md)
