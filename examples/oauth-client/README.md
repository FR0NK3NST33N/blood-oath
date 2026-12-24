# Notes OAuth example

Run `mise run oauth-demo` from the repository root. Open the printed Notes URL, click **Sign in with Blood Oath**, register a disposable user and approve access. Rotate the tokens, then sign out of Notes. Stop with Ctrl-C. The launcher removes its temporary database and signing keys when it exits.

The [Node backend](app.mjs) uses the TypeScript OAuth client with a local [issuer](../../docs/issuer.md). It stores PKCE state and tokens in memory, gives the browser a random session handle and checks both the JWT and live profile. Sign-out revokes the application grant. The issuer's own browser session stays active. Run `mise run verify-oauth` for the noninteractive integration test.

Use local test data only. The demo uses HTTP on two localhost ports, which share a cookie host. Real deployments need separate trusted hosts, HTTPS, secure cookies, durable server-side sessions, coordinated refresh and protected keys. This example expires in-memory handles after ten minutes and asks for a fresh login if an access token expires.

With the CLI and TypeScript SDK built and Playwright Chromium available, run `python3 -B examples/oauth-client/run.py --browser` to exercise the forms, registration, consent, callback, refresh and logout in a browser. The demo uses a same-origin referrer policy so browsers can send the expected Origin header on local form submissions.
