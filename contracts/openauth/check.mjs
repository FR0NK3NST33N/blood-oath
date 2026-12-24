// Use the published package as-is, including its default fetch, discovery and JWT validation.
const local = process.argv.includes("--local");
const { createClient } = await import(local ? "blood-oath/client" : "@openauthjs/openauth/client");
const { createSubjects } = await import(local ? "blood-oath/subject" : "@openauthjs/openauth/subject");
import * as v from "valibot";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { setTimeout as delay } from "node:timers/promises";

const { issuer, cookie, user, redirect, previous } = JSON.parse(readFileSync(0, "utf8"));
const clientID = "notes";
const client = createClient({ issuer, clientID });
const subjects = createSubjects({ user: v.strictObject({ userID: v.string(), team: v.string() }) });
const expected = {type: "user", properties: {userID: user, team: "alpha"}};

async function valid(token) {
  const result = await client.verify(subjects, token);
  assert.ok(!result.err);
  assert.equal(result.aud, clientID);
  assert.deepEqual(result.subject, expected);
}

async function post(path, fields, expected) {
  const response = await fetch(issuer + path, { method:"POST", body:new URLSearchParams(fields), redirect:"error" });
  assert.equal(response.status, expected, path);
}

async function grant() {
  const {url, challenge} = await client.authorize(redirect, "code", {pkce:true, provider:"password"});
  const res = await fetch(url, {redirect:"manual"});
  assert.equal(res.status, 303);
  const target = new URL(res.headers.get("location"), issuer);
  const query = new URLSearchParams(target.hash.slice(1)).get("oauth");
  assert.equal(query, new URL(url).search.slice(1));
  async function decide(decision, more = {}, status = 200) {
    const resp = await fetch(issuer + "/oauth/consent", {method:"POST", redirect:"error",
      headers:{"Content-Type":"application/json", Origin:issuer, Cookie:cookie},
      body:JSON.stringify({query, decision, user, ...more})});
    assert.equal(resp.status, status);
    return resp.json();
  }
  const {fields, audience, snapshot} = await decide("preview");
  assert.deepEqual(fields, ["employee.team"]);
  assert.equal(audience, clientID);
  assert.equal(snapshot, true);
  await decide("approve", {fields, audience}, 400);
  const callback = new URL((await decide("approve", {fields, audience, snapshot})).url);
  assert.equal(callback.origin + callback.pathname, redirect);
  assert.equal(callback.searchParams.get("state"), challenge.state);
  assert.equal(callback.searchParams.get("iss"), issuer);
  const code = callback.searchParams.get("code");
  await post("/oauth/token",{grant_type:"authorization_code",client_id:clientID,code,
    redirect_uri:redirect,code_verifier:challenge.verifier},400);
  assert.ok((await client.exchange(code, redirect, "z".repeat(64))).err);
  const pair = await client.exchange(code, redirect, challenge.verifier);
  assert.equal(pair.err, false);
  return pair.tokens;
}

if (previous) {
  await valid(previous);
  await valid((await grant()).access);
} else {
  if (local) {
    await assert.rejects(client.authorize(redirect,"token"));
    await assert.rejects(client.authorize(redirect,"code",{pkce:false}));
    assert.ok((await client.authorize(redirect,"code")).challenge.verifier);
  } else for (const [response, opts] of [["code",{}],["token",{}],["code",{pkce:true,provider:"missing"}]]) {
    const {url} = await client.authorize(redirect, response, opts);
    assert.equal((await fetch(url,{redirect:"manual"})).status,400);
  }
  const original = await grant();
  await valid(original.access);
  if (local) {
    const another = createClient({issuer,clientID:"other"});
    assert.ok((await another.verify(subjects, original.access)).err);
  }
  const wrong = createSubjects({user:v.object({userID:v.number()})});
  assert.ok((await client.verify(wrong, original.access)).err);
  assert.ok((await client.verify(subjects, original.access.replace(/\.([^.]+)\./,".e30."))).err);
  assert.equal((await fetch(issuer+"/oauth/profile",{headers:{Authorization:"Bearer "+original.access}})).status,401);
  for (const path of ["/token","/oauth/token"]) {
    await post(path,{grant_type:"refresh_token",client_id:"native",refresh_token:original.refresh},400);
  }
  const rotated = await client.refresh(original.refresh);
  assert.equal(rotated.err, false);
  await valid(rotated.tokens.access);
  assert.ok((await client.refresh(original.refresh)).err);
  assert.ok((await client.refresh(rotated.tokens.refresh)).err);
  const expiring = await grant();
  await delay((expiring.expiresIn + 1)*1000);
  const renewed = await client.verify(subjects, expiring.access, {refresh:expiring.refresh});
  assert.ok(!renewed.err);
  assert.deepEqual(renewed.subject,expected);
  assert.ok(renewed.tokens.refresh !== expiring.refresh);
  await post("/oauth/revoke",{client_id:clientID,token:renewed.tokens.refresh},200);
  assert.ok((await client.refresh(renewed.tokens.refresh)).err);
  // The Python driver transfers this short-lived test token privately to a fresh SDK instance.
  process.stdout.write((await grant()).access);
}
