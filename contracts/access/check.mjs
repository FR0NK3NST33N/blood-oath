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
