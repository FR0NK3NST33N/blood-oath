import assert from "node:assert/strict";
import { once } from "node:events";
import { createServer, type RequestListener, type Server } from "node:http";
import { test, type TestContext } from "node:test";
import { OathClient, OathUnavailable } from "../src/index.js";
import { createApp } from "../sample/app.js";

const origin = "https://app.example.org";
const cookie = "__Host-oath=" + "a".repeat(64);
const user = { id: "b".repeat(32), name: "Ada", email: "ada@example.org" };
const session = { user, expires_at: Math.floor(Date.now() / 1000) + 600 };

async function listen(t: TestContext, server: Server) {
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  t.after(() => { server.closeAllConnections(); server.close(); });
  const addr = server.address();
  assert(addr && typeof addr === "object");
  return addr.port;
}

async function fixture(t: TestContext, handler: RequestListener, timeoutMs = 1000) {
  const port = await listen(t, createServer(handler));
  return new OathClient({ origin, endpoint: "http://127.0.0.1:" + port, timeoutMs });
}

test("rejects unsafe configuration", () => {
  for (const value of ["http://example.org", "https://user@site.test", origin + "/", origin + "/path", "file:///tmp"]) {
    assert.throws(() => new OathClient({ origin: value }));
  }
  assert.throws(() => new OathClient({ origin, endpoint: "http://remote.test" }));
  assert.throws(() => new OathClient({ origin, timeoutMs: 0 }));
});

test("missing, malformed and ambiguous cookies stay anonymous without an upstream request", async t => {
  let calls = 0;
  const client = await fixture(t, (_, res) => { calls++; res.end(); });
  for (const input of [null, undefined, "", "x" + cookie, cookie + "a", cookie + "; " + cookie,
    "__Host-oath=bad; " + cookie, "__Host-oath-oauth=" + "a".repeat(64), cookie + "\r\nX-Fake: yes"]) {
    assert.equal(await client.getSession(input), null);
  }
  assert.equal(calls, 0);
});

test("isolates cookies, strips extra fields and observes revocation without caching", async t => {
  let calls = 0;
  const client = await fixture(t, (req, res) => {
    assert.equal(req.method, "GET");
    assert.equal(req.url, "/api/auth/get-session");
    assert.equal(req.headers.cookie, cookie);
    assert.equal(req.headers.host, "app.example.org");
    assert.equal(req.headers["cache-control"], "no-store");
    res.setHeader("Content-Type", "application/json; charset=utf-8");
    res.end(JSON.stringify(calls++ ? null : { ...session, token: "secret", user: { ...user, admin: true } }));
  });
  assert.deepEqual(await client.getSession("theme=dark; " + cookie + "; analytics=abc"), session);
  assert.equal(await client.getSession(cookie), null);
  assert.equal(calls, 2);
});

test("rejects malformed, oversized and non-JSON responses without leaking upstream details", async t => {
  const replies = [
    "{", "[]", "true", "{}", " ".repeat(16385) + "null", Buffer.from([0xff]),
    ...[{ user }, { ...session, expires_at: "123" }, { ...session, expires_at: 2.5 },
      { ...session, user: { ...user, id: "x" } }, { ...session, user: { ...user, email: "invalid" } },
      { ...session, user: { ...user, name: " " } }].map(value => JSON.stringify(value)),
  ];
  const client = await fixture(t, (_, res) => {
    if (replies.length) res.setHeader("Content-Type", "application/json");
    res.end(replies.shift() ?? JSON.stringify(session));
  });
  const count = replies.length + 1;
  for (let i = 0; i < count; i++) await assert.rejects(client.getSession(cookie), OathUnavailable);
});

test("expired sessions are anonymous", async t => {
  const client = await fixture(t, (_, res) => {
    res.writeHead(200, { "Content-Type": "application/json" });
    res.end(JSON.stringify({ user, expires_at: 1 }));
  });
  assert.equal(await client.getSession(cookie), null);
});

test("redirects and upstream errors fail closed", async t => {
  let calls = 0;
  const client = await fixture(t, (_, res) => {
    res.writeHead(calls++ === 0 ? 302 : 500, { Location: "/unexpected", "Content-Type": "application/json" });
    res.end(JSON.stringify(session));
  });
  await assert.rejects(client.getSession(cookie), OathUnavailable);
  await assert.rejects(client.getSession(cookie), OathUnavailable);
  assert.equal(calls, 2);
});

test("deadline covers both headers and stalled bodies", { timeout: 3000 }, async t => {
  for (const partial of [false, true]) {
    const client = await fixture(t, (_, res) => {
      if (partial) {
        res.writeHead(200, { "Content-Type": "application/json" });
        res.write("{");
      }
    }, 100);
    await assert.rejects(client.getSession(cookie), OathUnavailable);
  }
});

test("the backend returns 503 on a dropped connection and 401 without a cookie", async t => {
  const client = await fixture(t, req => req.socket.destroy());
  const port = await listen(t, createApp(client));
  const url = "http://localhost:" + port + "/api/me";
  assert.equal((await fetch(url)).status, 401);
  const response = await fetch(url, { headers: { cookie } });
  assert.equal(response.status, 503);
  assert.equal(response.headers.get("cache-control"), "no-store");
  assert(!((await response.text()).includes(cookie)));
});
