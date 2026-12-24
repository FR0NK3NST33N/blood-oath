# Blood Oath for Node.js

A server-side TypeScript client for the Blood Oath v1 session contract. Requires Node.js 22 or newer and uses no runtime dependencies. The [sample backend](../../examples/node-api/app.ts) uses only Node at runtime. Run Oath separately to handle credentials, cookies and sessions. Use test accounts while Blood Oath is experimental.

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
curl -fsS -b "$jar" -H "Origin: $app" -H 'Content-Type: application/json' \
  -d '{"text":"Review the bridge plans"}' "$app/api/notes"
curl -fsS -b "$jar" "$app/api/notes"
curl -fsS -b "$jar" -X POST -H "Origin: $auth" "$auth/api/auth/sign-out"
curl -i -b "$jar" "$app/api/notes"
rm "$jar"
```

The final request returns 401 even with the original cookie. To repeat with the same account, post the email and password to `/api/auth/sign-in/email` instead of registering again. Notes live only in the Node process and disappear at restart. Oath stores the account in SQLite. The sample does not store passwords or query Oath's database.

## Use in another backend

Build a local package with `npm ci && npm pack` in the client directory. Install the resulting tarball in a separate ESM project using `npm install /path/to/blood-oath-0.1.0.tgz`. No registry publication is required.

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

Set `origin` to the exact public Oath origin without a trailing slash. The sample reads `OATH_ORIGIN` and optionally `OATH_ENDPOINT`. The endpoint defaults to the public origin. It can instead point directly to Oath on loopback or via HTTPS. These values come from trusted deployment configuration. Never derive them from request headers. The client sends the configured public Host, forwards only the session cookie and does not follow redirects or cache session lookups.

Call `getSession` for each protected request. It returns a validated session or `null`. Upstream failures throw `OathUnavailable`. Check permissions in your application using `session.user.id`. Handle sign-up, sign-in, sign-out and OAuth through Oath's HTTP routes so the browser receives the HttpOnly cookie directly.

## Test

Run `npm test` in this directory after `npm ci` for the client tests. The [integration suite](../../CONTRIBUTING.md#nodejs) uses the compiled Oath CLI with an isolated temporary database. It leaves any running server and its users alone.
