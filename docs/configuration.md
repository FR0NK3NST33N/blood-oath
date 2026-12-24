# Authentication policy

Set only the fields you want to change. For example, to require 12-byte passwords and expire new sessions after eight hours, merge these fields into your server JSON.

```json
{
  "password": { "minLength": 12 },
  "session": { "expiresIn": 28800 }
}
```

## Select plugins

The standalone server and embedded router share a typed selection of built-in features. Start with user sessions only for the machine-access routes.

```json
{
  "origin": "http://localhost:8787",
  "bind": "127.0.0.1",
  "port": 8787,
  "database": "oath.db",
  "plugins": {}
}
```

| Selection | Enabled features |
| --- | --- |
| Omit `plugins` | Preserve existing service and API key integrations. |
| `"plugins": {}` | Neither machine route nor either administration command group is available. |
| `"plugins": {"services": true}` | Enable service sessions, `get-subject` and the `service` commands. |
| `"plugins": {"apiKeys": true}` | Also enable `get-api-key` and the `key` commands. API keys always include their service dependency. |
| `"plugins": {"admin": true}` | Install suspension and operator audit tables. The separate loopback console requires its own keys. The API server exposes no admin routes. |

Use [custom subject schemas](subjects.md#custom-subject-schemas) under `plugins.subjects` to add application fields and enable `get-identity`.

Restart after changing the file. Use the same configuration for administrative commands. Disabling a plugin retains records. Re-enabling it can make unexpired credentials usable again. Revoke unwanted keys or disable their service first. A selection controls mounted routes and the configured CLI. It cannot restrict trusted code or another process with direct database access.

On a fresh database, machine tables are installed only when needed. See [plugin migrations](storage.md#plugin-migrations).

Embedded apps set `plugins: oath.Plugins {}` or `plugins: oath.Plugins { api_keys: true }` on `oath.Config`. Call `oath.install(config.plugins)?` and dispatch only matched routes. Provide administrative capabilities only in trusted code. Existing mail, MFA, passkey, hosted page and issuer settings still control their own features. Plugins are compiled into the application.

Run `mise run verify-plugins` to check the lifecycle with disposable data.

## Server defaults

The [standalone server](../apps/server/README.md#configuration) reads JSON at startup. Add any of these optional keys at the top level of [the example file](../apps/server/oath.example.json). The values below are defaults. Durations are in seconds.

```json
{
  "appName": "Blood Oath",
  "session": { "expiresIn": 604800 },
  "password": { "minLength": 8, "allowRegistration": true, "requireEmailVerification": false },
  "email": { "verificationExpiresIn": 3600, "resetExpiresIn": 900 },
  "mfa": { "issuer": "", "challengeExpiresIn": 300, "recoveryCodeCount": 10, "maxAttempts": 5 }
}
```

## Embedded policy

Use the same limits in Blood and name the app Projects.

```blood
let config = oath.Config {
    origin: "https://app.example.org",
    policy: oath.Policy {
        app_name: "Projects",
        session: oath.SessionConfig { expires_in: 28800 },
        password: oath.PasswordConfig { min_length: 12 },
    },
}
```

Mount with `oath.mount(mut b, config)?`. Choose one handler per request and pass the same policy to it.

```blood
oath.handle(req, config.origin, config.rate_limits, config.policy)
oath.handle_with_providers(req, config.origin, config.providers, config.rate_limits, config.policy)
oath.handle_with_social(req, config.origin, config.rate_limits, config.policy)
oath.handle_email(req, config.origin, config.rate_limits, config.policy)
oath.handle_mfa(req, config.origin, key, config.policy)
```

See the [playground dispatch order](../apps/playground/main.blood). Direct credential and enrollment functions also accept a trailing policy. Omitting it selects defaults. Startup and route mounting reject invalid values. The [HTTP rate limits](../README.md#http-rate-limits) are independent.

## Allowed values

| Setting | Behavior |
| --- | --- |
| `appName` | Authenticator label when the issuer is empty. Labels must be nonblank, trimmed, at most 64 bytes, without colons or ASCII control characters. The effective issuer may occupy up to 48 URL-encoded bytes to fit the QR symbol. |
| `session.expiresIn` | 1–31,536,000. Applies to new sessions and their cookies, including OAuth, MFA and password changes. Existing sessions retain their original expiry and creation time. |
| `password.minLength` | 8–1,024 UTF-8 bytes for registration, changes and resets. Existing passwords still work. |
| `password.allowRegistration` | When false, password registration returns 403. Existing accounts and social sign-in remain available. |
| `password.requireEmailVerification` | Requires mail. Unverified password sign-ins return `202` when enabled. |
| `email.verificationExpiresIn` | 1–86,400. Requires mail delivery. |
| `email.resetExpiresIn` | 1–3,600. Pass the same policy to `oath.request_password_reset(email, policy)` in the mail worker. The standalone server passes this policy to its reset worker. |
| `mfa.issuer` | Overrides the app name for new authenticator enrollments. |
| `mfa.challengeExpiresIn` | 1–900. Applies to pending setups and sign-in challenges. Setup still requires a sign-in within the last five minutes. |
| `mfa.recoveryCodeCount` | 1–32 codes on confirmation. |
| `mfa.maxAttempts` | 1–10 failed proofs per account in five minutes, shared across challenges. |

MFA still requires an encryption key. Keep credentials and keys out of JSON. Changing policy leaves previously issued tokens and recovery codes intact.

## Require email verification

For the standalone server set `mail` and `password.requireEmailVerification` to true and [configure the relay](../apps/server/README.md#email-delivery). For embedded apps, use the following setup. Enable mail routes, supply an `oath.Mailer` layer, and use the same policy throughout the application.

```blood
let config = oath.Config {
    origin: "https://app.example.org",
    mail: true,
    policy: oath.Policy {
        password: oath.PasswordConfig { require_email_verification: true },
    },
}
```

1. A password registration or valid sign-in for an unverified account returns 202 with `{"verificationRequired":true}`. The HttpOnly cookie holds a temporary verification credential. Session lookup returns `null`. For an unverified social callback, handle the redirect to `/?verify=1`.
2. POST to `/api/auth/send-verification-email` with this cookie. Send the token privately through the mailer. POST the token to `/api/auth/verify-email` from the same browser.
3. Ask the user to sign in again. Confirmation consumes the pending credential and creates no session. Enrolled accounts still require MFA.

A new pending credential replaces the previous one. Pending credentials expire after `email.verificationExpiresIn`. Sign-out and password reset invalidate them. Existing sessions keep their original expiry when the policy changes. Revoke existing sessions separately if the change must apply immediately.

For direct Blood calls use `begin_sign_up` and `begin_sign_in`. Handle `.Verification(token)` by passing the private token to `request_verification` and `verify_email`. The login-only `sign_up` helper rejects a verification-required policy before creating an account.

### Try required verification

```sh
OATH_DEMO_REQUIRE_VERIFICATION=1 OATH_DEMO=1 blood run demo.main
```

The standalone server rejects required verification with `MailerRequired` if mail is disabled. By default both settings are false.
