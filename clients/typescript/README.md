# Blood Oath for Node.js

Check sessions from a Node.js 22+ backend using the TypeScript client. It has no runtime dependencies. The [sample API](../../examples/node-api/app.ts) keeps notes in memory. Oath handles accounts and cookies separately.

## Try the notes API

[Start Oath](../../apps/server/README.md#run-locally) with Docker or Blood. From the repository root in another terminal, start the example with Node.js and npm.

```sh
cd clients/typescript
npm ci --ignore-scripts
npm start
```

Use a new terminal for the requests below. The authentication API listens on localhost port 8787 and the Node example on 8788. Both bind to loopback. Use a dedicated cookie jar because cookies are shared across ports on the same host.

```sh
auth=http://localhost:8787
app=http://localhost:8788
jar=$(mktemp)
curl -fsS -c "$jar" -H "Origin: $auth" -H 'Content-Type: application/json' \
  -d '{"name":"Ada","email":"ada-notes@example.org","password":"example passphrase"}' \
  "$auth/api/auth/sign-up/email"
curl -fsS -b "$jar" "$app/api/me"
```

### Save a private note

In the same shell, add a note and check that the list includes it.

```sh
curl -fsS -b "$jar" -H "Origin: $app" -H 'Content-Type: application/json' \
  -d '{"text":"Review the bridge plans"}' "$app/api/notes"
curl -fsS -b "$jar" "$app/api/notes"
```

### Verify sign-out

Reuse the original cookie after signing out. Expect `401`.

```sh
curl -fsS -b "$jar" -X POST -H "Origin: $auth" "$auth/api/auth/sign-out"
curl -i -b "$jar" "$app/api/notes"
rm "$jar"
```

To repeat, send the email and password to `/api/auth/sign-in/email`. Restarting Node clears the notes. The account stays in Oath’s database.

## Use in another backend

Build the SDK from the repository root.

```sh
cd clients/typescript
npm ci --ignore-scripts
npm pack
```

In your ESM project, install the archive using the path to the file npm created.

```sh
npm install /path/to/blood-oath-0.1.0.tgz
```

### Validate each request

```ts
import { OathClient, OathUnavailable } from "blood-oath";
import type { IncomingMessage, ServerResponse } from "node:http";

const oath = new OathClient({
  origin: "https://app.example.org",
  endpoint: "http://127.0.0.1:8787",
  timeoutMs: 3000,
});

export async function me(req: IncomingMessage, res: ServerResponse) {
  res.setHeader("Cache-Control", "no-store");
  try {
    const session = await oath.getSession(req.headers.cookie);
    if (!session) return res.writeHead(401).end();
    res.writeHead(200, { "Content-Type": "application/json" });
    res.end(JSON.stringify(session.user));
  } catch (error) {
    if (error instanceof OathUnavailable) return res.writeHead(503).end();
    throw error;
  }
}
```

### Configure the connection

Set `origin` to the exact public Oath origin without a trailing slash. The sample reads `OATH_ORIGIN` and optionally `OATH_ENDPOINT`. The endpoint defaults to the public origin. It can instead point directly to Oath on loopback or via HTTPS. These values come from trusted deployment configuration. Never derive them from request headers. The client sends the configured public Host, forwards only the session cookie and does not follow redirects or cache session lookups.

Call `getSession` for each protected request. It returns a validated session or `null`. Upstream failures throw `OathUnavailable`. Check permissions in your application using `session.user.id`. Handle sign-up, sign-in, sign-out and OAuth through Oath's HTTP routes so the browser receives the HttpOnly cookie directly.

## Test

Run `npm test` in this directory after `npm ci` for the client tests. The [integration suite](../../CONTRIBUTING.md#nodejs) uses the compiled Oath CLI with an isolated temporary database. It leaves any running server and its users alone.

## Verify JWT access tokens offline

For a [JWT client](../../docs/issuer.md#choose-an-access-token-strategy), load the public JSON from the trusted issuer's `/oauth/jwks`. Keep the issuer, API audience and client ID in application configuration. Build one verifier at startup and replace it on [key rotation](../../docs/openid-provider.md#rotate-keys). The SDK makes no network requests during verification.

Pass the raw token from a single Bearer header. Reject missing or ambiguous credentials. This example checks the `profile` scope and returns a user ID for the configured issuer.

```ts
import { AccessVerifier } from "blood-oath";

const verifier = new AccessVerifier(jwksJson, {
  issuer: "https://auth.example.org",
  audience: "https://api.example.org",
  clientId: "notes",
});

function subject(token: string): string | null {
  const claims = verifier.verify(token);
  return claims?.scope.split(" ").includes("profile") ? claims.sub : null;
}
```

Reject failed verification. Enforce business permissions separately. These helpers accept Blood Oath RS256 access tokens only. Existing session middleware continues to check cookies online. For immediate revocation or current custom attributes, use a [live lookup](../../docs/issuer.md#read-the-profile). Offline tokens can remain valid for up to five minutes after sign-out.

Run `mise run verify-access` from the repository root for the shared issuer and offline SDK checks.

## OAuth client

Register a [public client](../../docs/issuer.md#enable-the-issuer) with an exact callback. For a JWT registration, supply the configured API audience. Omit `audience` for opaque access tokens.

```ts
import { createClient } from "blood-oath";

const client = createClient({
  issuer: "https://auth.example.org",
  clientId: "notes",
  redirectUri: "https://notes.example.org/cb",
  audience: "https://api.example.org",
});

const pending = client.authorize();
// Save pending in the initiating browser's server-side session. Redirect to pending.url.
// In the callback handler, remove pending from that session and use it once.
const tokens = await pending.exchange(callbackUrl);
const profile = await client.profile(tokens.access_token);
const claims = await client.verify(tokens.access_token); // JWT only
const next = await client.refresh(tokens.refresh_token);
await client.revoke(next.refresh_token);
```

Keep the pending object in memory. It contains a function and cannot be serialized. Construct the callback URL using the registered redirect URI and the original query string. The SDK checks the exact callback, state, issuer and authorization code. A pending request expires in ten minutes. Reject failures and start a new flow after an ambiguous exchange. Serialize refreshes and replace both credentials together.

This client requests OAuth `profile`. It uses fixed Blood Oath endpoints and pins discovery to the configured issuer and its `/oauth/jwks`. JWT verification shares a one-minute key cache per client. An invalid signature or key miss can trigger a bounded reload. Failed validation returns null and key retrieval failures throw. Use `profile` for a live grant check. Offline signatures can remain valid after revocation.

## Protect a bearer route

Pass the offline verifier to the Node HTTP wrapper. It accepts one Authorization header, ignores cookies and returns 401 for invalid credentials. Check permissions in the handler.

```ts
import { createServer } from "node:http";
import { requireAccess } from "blood-oath";

createServer(requireAccess(verifier, (_req, res, claims) => {
  if (!claims.scope.split(" ").includes("profile")) {
    res.writeHead(403).end();
    return;
  }
  res.setHeader("Content-Type", "application/json");
  res.end(JSON.stringify({ id: claims.sub }));
})).listen(8080, "127.0.0.1");
```

## Migrating from OpenAuth

For a server configured with the [OpenAuth adapter](../../docs/openauth.md), import
`createClient` from `blood-oath/client` and `createSubjects` from `blood-oath/subject`.
The [type-checked example](../../contracts/openauth/types.ts) shows schema inference.
Use authorization code with S256, bind state to the browser, and check `result.err`
before reading tokens or subjects. These optional imports require no OpenAuth runtime.
