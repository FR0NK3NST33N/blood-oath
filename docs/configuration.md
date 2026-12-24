# Authentication policy

The [standalone server](../apps/server/README.md#configuration) reads JSON at startup. Add any of these optional keys at the top level of [the example file](../apps/server/oath.example.json). The values below are defaults. Durations are in seconds.

```json
{
  "appName": "Blood Oath",
  "session": { "expiresIn": 604800 },
  "password": { "minLength": 8, "allowRegistration": true },
  "email": { "verificationExpiresIn": 3600, "resetExpiresIn": 900 },
  "mfa": { "issuer": "", "challengeExpiresIn": 300, "recoveryCodeCount": 10, "maxAttempts": 5 }
}
```

In Blood, pass one policy to the application’s handlers. For example, to raise the minimum password length and shorten sessions for a private projects API, use the following configuration.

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

Mount with `oath.mount(mut b, config)?`. Use the same configuration when dispatching requests.

```blood
oath.handle(req, config.origin, config.rate_limits, config.policy)
oath.handle_with_providers(req, config.origin, config.providers, config.rate_limits, config.policy)
oath.handle_with_social(req, config.origin, config.rate_limits, config.policy)
oath.handle_email(req, config.origin, config.rate_limits, config.policy)
oath.handle_mfa(req, config.origin, key, config.policy)
```

Choose the handler for the route and available capabilities. See the [playground](../apps/playground/main.blood). Direct credential and enrollment functions also accept a trailing policy. Omitting it selects defaults. Startup and route mounting reject invalid values. The [HTTP rate limits](../README.md#http-rate-limits) are independent.

| Setting | Behavior |
| --- | --- |
| `appName` | Authenticator label when the issuer is empty. Labels must be nonblank, trimmed, at most 64 bytes, without colons or ASCII control characters. The effective issuer may occupy up to 48 URL-encoded bytes to fit the QR symbol. |
| `session.expiresIn` | 1–31,536,000. Applies to new sessions and their cookies, including OAuth, MFA and password changes. Existing sessions retain their original expiry and creation time. |
| `password.minLength` | 8–1,024 UTF-8 bytes for registration, changes and resets. Existing passwords still work. |
| `password.allowRegistration` | When false, password registration returns 403. Existing accounts and social sign-in remain available. |
| `email.verificationExpiresIn` | 1–86,400. Requires an embedded mailer. |
| `email.resetExpiresIn` | 1–3,600. Pass the same policy to `oath.request_password_reset(email, policy)` in the mail worker. The standalone server has no mail transport. |
| `mfa.issuer` | Overrides the app name for new authenticator enrollments. |
| `mfa.challengeExpiresIn` | 1–900. Applies to pending setups and sign-in challenges. Setup still requires a sign-in within the last five minutes. |
| `mfa.recoveryCodeCount` | 1–32 codes on confirmation. |
| `mfa.maxAttempts` | 1–10 failed proofs per account in five minutes, shared across challenges. |

MFA still requires an encryption key. Keep credentials and keys out of JSON. Changing policy leaves previously issued tokens and recovery codes intact.
