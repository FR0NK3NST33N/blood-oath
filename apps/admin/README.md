# Blood Oath operator demo

A separate Blood 0.0.20 process owns an in-memory SQLite database. It installs Oath tables and adds disposable account flags and public device handles. MFA status and device labels are fixtures. Session deletion and audit writes use the same transaction. Restart to reset everything. The playground, API, issuer and deployment images never mount these routes.

For private development only. Use a fresh random key each run. Never reuse an issuer key or forward this port. From the repository root in a private macOS terminal, run

```sh
export OATH_ADMIN_KEY="$(openssl rand -hex 32)"
printf %s "$OATH_ADMIN_KEY" | pbcopy
blood run oathadmin.main -- demo
```

Open http://127.0.0.1:14319/ and paste the key. Clear the clipboard after unlocking. On Linux substitute your local clipboard command for pbcopy. The process checks the exact host and requires a bearer key for data plus a matching origin for writes. The shell and static assets are public. The key never goes in a URL, log or database.

## Inspect a reported account from the terminal

For a lost device report, compare the account’s current device handles with the browser, revoke the matching session there and run the command again. The Blood client reads the same running process over loopback. For a shared shell environment, start the server in the background with `&` after `-- demo` above, then run

```sh
blood run oathadmin.main -- inspect acct_100
```

Stop the server and unset OATH_ADMIN_KEY when finished. Run `blood test --engine native apps/admin/operator_tests.blood` to exercise the access boundary and deletion semantics.

## Walkthrough

The [Leech demo](https://x.com/kuqd/status/2135886962959458417) inspired the use of area and red intensity. Blood renders a binary treemap from active session counts. A larger, brighter tile means more sessions, without implying risk. On larger selected tiles, each bright dot around the Blood Oath mark represents one active session. The account list includes signed-out users and replaces the map on small screens.

1. Select Mira Chen or search for `acct_100`. Check the MFA flag, session start and expiry times. Times use the browser’s local timezone.
2. Choose **Revoke** for S-1000. Check the account, device and handle in the confirmation. Cancel or confirm. Confirmation removes that session only.
3. Open **Audit log** to find `admin.session.revoked`. Select the row to inspect its account. Events identify the subject and action only. The console reads up to 100 events.
4. Use **Refresh** after changes in another tab. **Lock** clears the browser view and in-memory key. The key remains valid for the server process. Restart with a new key to rotate it.

Blood serves the HTML and CSS, renders the protected view and handles reads and mutations. A small local browser script handles selection, filtering, confirmation and authorized requests. The demo trusts the local machine. Do not use shared hosts, real identities or production data.

To repeat the desktop, mobile and CLI smoke test, make Playwright and its Chromium browser available to Node, stop any running demo and run

```sh
blood build oathadmin.main --release -o /tmp/oath-admin
node apps/admin/browser.cjs /tmp/oath-admin
```

## Next operator work, in order

1. **Access and accountability.** Define a supported Oath operator interface with separate reader and responder roles, short-lived operator authentication and step-up for writes. Audit actor, subject, public session handle, reason and outcome atomically. Require these controls before connecting a persistent store.
2. **Incident response.** Add paginated timelines and filters for sign-in failures, linked identities and MFA changes. Support reviewed recovery and bulk session revocation with a preview of affected devices. Add a Blood TUI that follows one account during a lost-device call, highlights new sessions and confirms revocation by handle through the same authorized operation.
3. **Provider health.** Group callback errors and latency by provider and show last success without tokens, callback payloads or secrets.
4. **API keys.** Show public prefixes, owners, scopes, expiry and last use. Add audited rotation and revocation with explicit confirmation. Never display stored key material.
