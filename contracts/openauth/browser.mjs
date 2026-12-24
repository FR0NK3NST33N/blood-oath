// Optional test with Playwright and the unmodified OpenAuth package.
import { createClient } from "@openauthjs/openauth/client";
import { createSubjects } from "@openauthjs/openauth/subject";
import * as v from "valibot";
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
const { chromium } = createRequire(import.meta.url)("playwright");
const { issuer, redirect, user } = JSON.parse(readFileSync(0, "utf8"));
const client = createClient({issuer, clientID:"notes"});
const { url, challenge } = await client.authorize(redirect, "code", {pkce:true, provider:"github"});
const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  page.setDefaultTimeout(6000);
  await page.route(redirect + "**", route => route.fulfill({status:200, body:"Callback"}));
  await page.goto(url);
  await page.getByRole("button",{name:"Continue with GitHub"}).waitFor();
  const choices = await page.getByRole("button",{name:/Continue with/}).allTextContents();
  assert.deepEqual(choices, ["Continue with GitHub","Continue with Google"]);
  await page.locator('input[name="email"]').fill("ada@example.org");
  await page.locator('input[name="password"]').fill("sample password");
  await page.getByRole("button",{name:"Sign in",exact:true}).click();
  await page.getByText("employee.team",{exact:true}).waitFor();
  await page.getByRole("button",{name:"Allow access",exact:true}).click();
  await page.waitForURL(redirect+"?**");
  const params = new URL(page.url()).searchParams;
  assert.equal(params.get("state"),challenge.state);
  assert.equal(params.get("iss"),issuer);
  const result = await client.exchange(params.get("code"),redirect,challenge.verifier);
  assert.equal(result.err,false);
  const checked = await client.verify(createSubjects({user:v.strictObject({userID:v.string(),team:v.string()})}),result.tokens.access);
  assert.equal(checked.aud,"notes");
  assert.equal(checked.subject.properties.userID,user);
  console.log("OpenAuth provider hint, hosted login, consent and callback passed");
} finally {
  await browser.close();
}
