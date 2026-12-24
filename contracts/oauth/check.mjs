import assert from "node:assert/strict";
import { createInterface } from "node:readline";
import { createClient } from "../../clients/typescript/dist/src/index.js";

const lines = createInterface({ input: process.stdin })[Symbol.asyncIterator]();
const read = async () => JSON.parse((await lines.next()).value);
const first = await read();
if (first.probe) {
  let verifier;
  for (let i=0; i<7; i++) {
    const value = i ? await read() : first;
    if (value.probe) verifier = createClient(value);
    const result = await verifier.verify(value.probe ?? value).catch(() => null);
    console.log(result ? "yes" : "no");
  }
  process.exit(0);
}
const { issuer, clientId, redirectUri, audience, subject } = first;
const client = createClient({ issuer, clientId, redirectUri, audience, attributes:first.attributes });
const pending = client.authorize();
console.log(pending.url);
const { callback, invalid } = await read();
for (const url of invalid) await assert.rejects(pending.exchange(url));
const pair = await pending.exchange(callback);
await assert.rejects(pending.exchange(callback));
assert.equal((await client.profile(pair.access_token)).sub, subject);
if (audience) {
  const results = await Promise.all(Array.from({length: 8}, () => client.verify(pair.access_token)));
  for (const claims of results) assert.equal(claims?.sub, subject);
  if (first.attributes) {
    const fields = {"employee.team":"A", "employee.level":3, "employee.active":true};
    assert.deepEqual(results[0].oath_attributes, fields);
    assert.deepEqual((await client.profile(pair.access_token)).oath_attributes, fields);
  }
  assert.equal(await client.verify(pair.access_token + "x"), null);
}
const fresh = await client.refresh(pair.refresh_token);
assert.notEqual(fresh.refresh_token, pair.refresh_token);
await assert.rejects(client.profile(pair.access_token));
assert.equal((await client.profile(fresh.access_token)).sub, subject);
await client.revoke(fresh.refresh_token);
await assert.rejects(client.profile(fresh.access_token));
await assert.rejects(client.refresh(fresh.refresh_token));
if (audience) assert.equal((await client.verify(fresh.access_token))?.sub, subject);
