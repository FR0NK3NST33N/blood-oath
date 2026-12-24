import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { createServer, type Server } from "node:net";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { test } from "node:test";
import { setTimeout as sleep } from "node:timers/promises";
import { Ajv2020 } from "ajv/dist/2020.js";
import { OathClient } from "blood-oath";
import { createApp } from "./app.js";

async function listen(server: Server) {
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const address = server.address();
  assert(address && typeof address === "object");
  return address.port;
}

test("native Oath and Node enforce the v1 session contract across two users", { timeout: 20000 }, async t => {
  const root = resolve("../..");
  const schema = JSON.parse(await readFile(join(root, "contracts/v1/session.schema.json"), "utf8"));
  const valid = new Ajv2020().compile(schema);
  const cwd = await mkdtemp(join(tmpdir(), "oath-node-"));
  const reservation = createServer();
  const port = await listen(reservation);
  const origin = "http://localhost:" + port;
  await writeFile(join(cwd, "config.json"), JSON.stringify({
    origin, port, bind: "127.0.0.1", database: "test.db", google: false, github: false,
  }));
  await new Promise<void>(done => reservation.close(() => done()));
  const child = spawn(join(root, "bin/oath"), ["serve", "--config", "config.json"], { cwd, stdio: "inherit" });
  const exited = once(child, "exit");
  const app = createApp(new OathClient({ origin, endpoint: "http://127.0.0.1:" + port }));
  t.after(async () => {
    app.closeAllConnections();
    app.close();
    if (child.exitCode === null && !child.signalCode) child.kill("SIGKILL");
    await exited;
    await rm(cwd, { recursive: true, force: true });
  });

  for (let i = 0; i < 100; i++) {
    assert.equal(child.exitCode, null, "Oath failed at startup");
    const probe = await fetch(origin + "/readyz", { signal: AbortSignal.timeout(500) }).catch(() => null);
    if (probe?.status === 204) break;
    await sleep(50);
  }
  const backend = "http://localhost:" + await listen(app);
  async function auth(path: string, cookie = "", data?: object) {
    const response = await fetch(origin + "/api/auth/" + path, {
      headers: { origin, cookie, "content-type": "application/json" },
      ...(data ? { method: "POST", body: JSON.stringify(data) } : {}),
    });
    assert.equal(response.status, data && !path.endsWith("/email") ? 204 : 200, path);
    return response;
  }
  async function login(name: string, register: boolean) {
    const response = await auth(register ? "sign-up/email" : "sign-in/email", "", {
      ...(register ? { name } : {}), email: name + "@example.org", password: "sample password",
    });
    const cookie = response.headers.getSetCookie()[0]?.split(";")[0];
    assert(cookie?.startsWith("__Host-oath="));
    return cookie!;
  }
  async function lookup(cookie: string) {
    const response = await auth("get-session", cookie);
    assert.equal(response.headers.get("cache-control"), "no-store");
    const body = await response.json();
    assert(valid(body), JSON.stringify(valid.errors));
    return body;
  }
  async function api(path: string, cookie: string, status: number, text?: string, from = backend) {
    const response = await fetch(backend + "/api/" + path, {
      headers: { cookie, origin: from, "content-type": "application/json" },
      ...(text ? { method: "POST", body: JSON.stringify({ text }) } : {}),
    });
    assert.equal(response.status, status, path);
    return response.json();
  }

  assert.equal(await lookup(""), null);
  await api("notes", "", 401);
  const ada = await login("ada", true);
  const grace = await login("grace", true);
  const current = await lookup(ada);
  assert(current);
  assert.deepEqual(await api("me", ada, 200), (current as { user: unknown }).user);
  await api("notes", ada, 403, "forged", "https://other.example.org");
  await api("notes", ada, 201, "Ada's private note");
  assert.deepEqual(await api("notes", grace, 200), []);
  await auth("sign-out", ada, {});
  assert.equal(await lookup(ada), null);
  await api("notes", ada, 401);
  const second = await login("ada", false);
  const third = await login("ada", false);
  assert.deepEqual(await api("notes", second, 200), ["Ada's private note"]);
  await auth("revoke-sessions", third, {});
  await api("notes", second, 401);
  await api("notes", third, 401);
  await api("me", grace, 200);
  child.kill("SIGTERM");
  assert.equal((await exited)[0], 0);
  await api("me", grace, 503);
});

test("the backend returns 503 on a dropped connection and 401 without a cookie", async t => {
  const cookie = "__Host-oath=" + "a".repeat(64);
  const dropped = createServer(socket => socket.destroy());
  const upstream = await listen(dropped);
  t.after(() => { dropped.close(); });
  const app = createApp(new OathClient({ origin: "https://app.example.org", endpoint: "http://127.0.0.1:" + upstream }));
  const port = await listen(app);
  t.after(() => { app.closeAllConnections(); app.close(); });
  const url = "http://localhost:" + port + "/api/me";
  assert.equal((await fetch(url)).status, 401);
  const response = await fetch(url, { headers: { cookie } });
  assert.equal(response.status, 503);
  assert.equal(response.headers.get("cache-control"), "no-store");
  assert(!((await response.text()).includes(cookie)));
});
