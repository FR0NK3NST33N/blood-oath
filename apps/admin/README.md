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
