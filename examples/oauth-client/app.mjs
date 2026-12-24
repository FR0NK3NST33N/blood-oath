// Local single-process example. Browser cookies hold only random session handles.
import { createServer } from "node:http";
import { randomBytes } from "node:crypto";
import { createClient } from "../../clients/typescript/dist/src/index.js";

const [issuer, origin] = process.argv.slice(2);
const redirectUri = origin + "/cb";
const client = createClient({ issuer, clientId: "notes", redirectUri, audience: origin });
const sessions = new Map();
const lifetime = 600_000;
setInterval(() => {
  for (const [id, entry] of sessions) if (entry.until <= Date.now()) sessions.delete(id);
}, 60_000).unref();

function store(res, entry) {
  const id = randomBytes(32).toString("hex");
  sessions.set(id, { ...entry, until: Date.now() + lifetime });
  res.setHeader("Set-Cookie", "notes_demo=" + id + "; Path=/; HttpOnly; SameSite=Lax; Max-Age=600");
}

const app = createServer(async (req, res) => {
  res.setHeader("Cache-Control", "no-store");
  res.setHeader("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'; base-uri 'none'");
  res.setHeader("Referrer-Policy", "same-origin");
  res.setHeader("Content-Type", "text/html; charset=utf-8");
  const stop = (status, text) => res.writeHead(status).end(text);
  const redirect = location => res.writeHead(303, { Location: location }).end();
  if (req.headers.host !== new URL(origin).host) return stop(403, "Invalid host");
  const values = (req.headers.cookie ?? "").split(";").map(s => s.trim()).filter(s => s.startsWith("notes_demo="));
  if (values.length > 1) return stop(400, "Ambiguous cookie");
  const id = values[0]?.slice("notes_demo=".length);
  const entry = sessions.get(id);
  if (entry && entry.until <= Date.now()) { sessions.delete(id); return redirect("/"); }
  try {
    if (req.method === "GET" && req.url.startsWith("/cb?")) {
      if (!entry?.pending) return stop(400, "No pending login");
      sessions.delete(id);
      const pair = await entry.pending.exchange(origin + req.url);
      store(res, { pair });
      return redirect("/");
    }
    if (req.method === "GET" && req.url === "/") {
      if (!entry?.pair) return stop(200, '<h1>Notes</h1><form method="post" action="/login"><button>Sign in with Blood Oath</button></form>');
      const { access_token } = entry.pair;
      const claims = await client.verify(access_token);
      const profile = await client.profile(access_token);
      if (!claims || claims.sub !== profile.sub || !claims.scope.split(" ").includes("profile")) throw Error();
      const name = profile.name.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
      return stop(200, '<h1>Hello, ' + name + '</h1><p>Verified locally and checked online.</p>' +
        '<form method="post" action="/refresh"><button>Rotate tokens</button></form>' +
        '<form method="post" action="/logout"><button>Sign out of Notes</button></form>');
    }
    if (req.method !== "POST" || req.headers.origin !== origin) return stop(403, "Invalid request");
    if (req.url === "/login" && !entry?.pair) {
      const pending = client.authorize();
      sessions.delete(id);
      store(res, { pending });
      return redirect(pending.url);
    }
    if (!entry?.pair || !["/refresh", "/logout"].includes(req.url)) return stop(401, "Sign in first");
    // Remove before awaiting the issuer so two requests cannot spend the same refresh token.
    sessions.delete(id);
    if (req.url === "/refresh") store(res, { pair: await client.refresh(entry.pair.refresh_token) });
    else {
      res.setHeader("Set-Cookie", "notes_demo=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0");
      await client.revoke(entry.pair.refresh_token);
    }
    return redirect("/");
  } catch {
    sessions.delete(id);
    return stop(401, 'Authentication failed. <a href="/">Start again</a>');
  }
});
app.listen(Number(new URL(origin).port), "127.0.0.1", () => console.log(origin));
