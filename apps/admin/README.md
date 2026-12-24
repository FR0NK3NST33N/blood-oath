# Blood Oath admin plugin and console

Admin is off by default. The plugin adds account controls and audit metadata. A separate Blood 0.0.20 process serves the UI and operator API on 127.0.0.1:14319. Enabling the plugin never exposes admin routes on the authentication server.

## Disposable demo

The demo starts with owner access to in-memory SQLite. MFA status and device labels are fixtures. Session deletion and audit writes use the same transaction. Restart to reset everything. The playground, API, issuer and deployment images never mount these routes.

For private development only. Use a fresh random key each run. Never reuse an issuer key or forward this port. From the repository root in a private macOS terminal, run

```sh
export OATH_ADMIN_KEY="$(openssl rand -hex 32)"
printf %s "$OATH_ADMIN_KEY" | pbcopy
blood run oathadmin.main -- demo
```

Open http://127.0.0.1:14319/ and paste the key. Clear the clipboard after unlocking. On Linux substitute your local clipboard command for pbcopy. The process checks the exact host and requires a bearer key for data plus a matching origin for writes. The shell and static assets are public. The key never goes in a URL, log or database.

## Persistent SQLite on a private development machine

Use disposable accounts. Blood is experimental. The operator reads every account and active session, so use a small development store. PostgreSQL is outside the scope of this console.

1. In the [server settings](../server/oath.example.json), add `"admin": true` inside `plugins`. Keep other selected plugins. If you previously omitted `plugins`, use `"plugins": {"admin": true, "services": true, "apiKeys": true}` to preserve machine routes. Save as `oath.json` in the repo root. Use the same working directory and configuration for both processes.
2. Run `blood run oathserver.main -- migrate --config oath.json`, then `blood run oathserver.main -- serve --config oath.json`. The operator checks the existing migration history and never installs tables or seeds accounts in persistent mode.
3. In a separate terminal, configure only the roles you need. Use distinct random 32-byte keys in lowercase hex, managed outside the repository. This example enables read-only access.

```sh
export OATH_ADMIN_READER_KEY="$(openssl rand -hex 32)"
printf %s "$OATH_ADMIN_READER_KEY" | pbcopy
blood run oathadmin.main -- serve oath.json
```

Open the same loopback URL as the demo. To run without HTML, CSS or JS, use `blood run oathadmin.main -- api oath.json`. Stop the operator process to close access. Changing the configuration or keys requires restarting the processes. Removing the plugin preserves audit history and existing suspensions.

| Server environment variable | Permissions |
| --- | --- |
| `OATH_ADMIN_READER_KEY` | Read accounts, sessions, MFA enrollment status and recent audit events |
| `OATH_ADMIN_RESPONDER_KEY` | Reader access plus revoke one session, suspend and restore |
| `OATH_ADMIN_OWNER_KEY` | Responder access plus permanently delete a suspended account by typing its exact ID |
| `OATH_ADMIN_APPROVAL_KEY` | Required alongside either write role for every persistent mutation. Cannot authenticate on its own |

Use a fresh random key per role and a different approval key. Enter the approval key in the confirmation dialog. These static keys do not implement MFA or identify individual people sharing a role. Audit actors are fingerprints of the role key. Rotate by restarting with fresh credentials.

Suspension removes active sessions, dependent grants, outstanding verification and MFA challenges and mail proofs. It blocks new sign-ins. Restoration permits fresh authentication. Independently verified signed tokens can remain valid until expiry. Deletion removes the local account, credentials and linked identity records. External provider accounts are unaffected and the email can register again. Committed changes and their audit metadata share a transaction. Rejected requests do not create events. Audit retention follows the API server’s event retention.

### Embedded and HTTP interfaces

Embedded Blood hosts select `oath.Plugins { admin: true }`, install the selection and authenticate operators themselves. Call `oath.admin_snapshot(plugins)?` for an authorized reader or `oath.admin_change(plugins, role, actor, change)?` for a verified writer. Derive role and public actor ID in trusted code.

Both listener modes accept `GET /snapshot` with bearer authorization. Send `POST /change` with the same authorization, `Origin: http://127.0.0.1:14319`, JSON content type and `X-Oath-Approval`. The body contains `action` (revoke, suspend, restore or delete), `user_id` and `reason` (incident, policy or user_request). Use the full public `session_id` for revocation and set `confirmation` to the account ID for deletion. A committed change returns 204. Refresh on 409 to check the current state.

## Inspect a reported account from the terminal

For a lost device report, compare the account’s current device handles with the browser, revoke the matching session there and run the command again. The Blood client reads the same running process over loopback. For a shared shell environment, start the server in the background with `&` after `-- demo` above, then run

```sh
blood run oathadmin.main -- inspect acct_100
```

For persistent inspection, supply the reader key as OATH_ADMIN_KEY and replace acct_100 with the actual ID. Stop the server and unset OATH_ADMIN_KEY when finished. Run `blood test --engine native apps/admin/operator_tests.blood` to exercise the access boundary and deletion semantics.

## Walkthrough

The [Leech demo](https://x.com/kuqd/status/2135886962959458417) inspired the use of area and red intensity. Blood renders a binary treemap from active session counts. A larger, brighter tile means more sessions, without implying risk. On larger selected tiles, each bright dot around the Blood Oath mark represents one active session. Above 24 signed-in accounts, use the directory. The account list includes signed-out users and replaces the map on small screens.

1. Select Mira Chen or search for `acct_100`. Check the MFA flag, session start and expiry times. Times use the browser’s local timezone.
2. Choose **Revoke** for a device. Choose an audit reason. Check the account, device and handle in the confirmation. Cancel or confirm. Confirmation removes that session only.
3. Open **Audit log** to find `admin.session.revoked`. Select the row to inspect its account. Operator events include the actor fingerprint, role, reason and public session ID when applicable. The console reads up to 100 events.
4. Use **Refresh** after changes in another tab. **Lock** clears the browser view and in-memory key. The key remains valid for the server process. Restart with a new key to rotate it.

Blood serves the HTML and CSS, renders the protected view and handles reads and mutations. A small local browser script handles selection, filtering, confirmation and authorized requests. The demo trusts the local machine. Do not use shared hosts, real identities or production data.

To repeat the desktop, mobile and CLI smoke test, make Playwright and its Chromium browser available to Node, stop any running demo and run

```sh
blood build oathadmin.main --release -o /tmp/oath-admin
node apps/admin/browser.cjs /tmp/oath-admin
blood build oathserver.main --release -o /tmp/oath-server
python3 -B apps/admin/persistent.py /tmp/oath-server /tmp/oath-admin
```

## Next operator work, in order

1. **Access and accountability.** Add named operators, short-lived credentials, MFA, and separate reporting for denied attempts.
2. **Incident response.** Add paginated timelines and filters for sign-in failures, linked identities and MFA changes. Support reviewed recovery and bulk session revocation with a preview of affected devices. Add a Blood TUI that follows one account during a lost-device call, highlights new sessions and confirms revocation by handle through the same authorized operation.
3. **Provider health.** Group callback errors and latency by provider and show last success without tokens, callback payloads or secrets.
4. **API keys.** Show public prefixes, owners, scopes, expiry and last use. Add audited rotation and revocation with explicit confirmation. Never display stored key material.
