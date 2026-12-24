import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { AccessVerifier } from "../../clients/typescript/dist/src/index.js";

const { issuer, audience, client, cases, invalidKeys } = JSON.parse(readFileSync(0, "utf8"));
const requirements = { issuer, audience, clientId: client };
for (const keys of invalidKeys) assert.throws(() => new AccessVerifier(keys, requirements));
for (const { name, keys, token, subject } of cases) {
  const verifier = new AccessVerifier(keys, requirements);
  const claims = verifier.verify(token);
  assert.equal(claims?.sub ?? "", subject, name);
  if (claims) assert.equal(claims.scope, "openid profile");
}

// Exercise Node's real duplicate-header handling.
const { createServer, request } = await import("node:http");
const { once } = await import("node:events");
const { requireAccess } = await import("../../clients/typescript/dist/src/index.js");
const { keys, token, subject } = cases[0];
const server = createServer(requireAccess(new AccessVerifier(keys, requirements),
  (_, res, claims) => res.end(claims.sub)));
server.listen(0, "127.0.0.1");
await once(server, "listening");
try {
  const bearer = "Bearer " + token;
  for (const value of [[bearer], [], [bearer, bearer], ["Basic " + token], [bearer + "x"]]) {
    const ok = value.length === 1 && value[0] === bearer;
    const req = request({host:"127.0.0.1",port:server.address().port,
      headers:["Host","localhost",...value.flatMap(v => ["Authorization",v])]});
    req.end();
    const [res] = await once(req, "response");
    assert.equal(res.statusCode, ok ? 200 : 401);
    assert.equal(res.headers["cache-control"], "no-store");
    let body = "";
    for await (const chunk of res) body += chunk;
    if (ok) assert.equal(body, subject);
    else assert.equal(res.headers["www-authenticate"], "Bearer");
  }
} finally { server.close(); }
