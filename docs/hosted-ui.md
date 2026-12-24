# Hosted sign-in and account management

Enable `/auth` to give users sign-in and account settings while your application keeps `/`. The page is off by default. The binary includes all assets. Browsers need JavaScript and cookies.

## Try it locally

After [native setup](../README.md#install-blood-for-native-development), save this file in the repository root.

```json hosted.json
{
  "origin": "http://localhost:8787",
  "bind": "127.0.0.1",
  "port": 8787,
  "database": "hosted.db",
  "google": false,
  "github": false,
  "hostedUi": true,
  "appName": "North Wind",
  "uiTheme": "forest"
}
```

Build the CLI and start it with your configuration.

```sh Server
mkdir -p bin
blood build oathserver.main --release -o bin/oath
bin/oath serve --config hosted.json
```

Open [localhost:8787/auth](http://localhost:8787/auth). Choose **Create account**, then review your sessions, change your password or sign out. Use disposable accounts while Blood Oath is experimental.

## Customize the page

`appName` sets the brand and page title. Choose `ruby` (default), `forest` or `ocean` for `uiTheme`. The settings endpoint returns public presentation options and enabled methods. It excludes credentials, database settings and mail configuration.

Restart the server after editing the JSON file. For example, merge these fields into the configuration above to use the blue theme and hide password registration.

```json
{
  "hostedUi": true,
  "appName": "Harbor",
  "uiTheme": "ocean",
  "password": { "allowRegistration": false }
}
```

Existing users can still sign in. Configured social providers remain available. The logo, landscape, fonts and layout are built into the page. To replace them, edit [the bundled assets](../packages/oath/hosted_assets.blood) and rebuild, or leave `hostedUi` off and use the same-origin authentication API from your own page.

## Enable more methods

The page follows the [server configuration](../apps/server/README.md#configuration).

- `password.allowRegistration` controls the registration form. The server enforces the password policy.
- Configure mail for verification and password recovery. Links open `/auth#verify-email=TOKEN` or `/auth#reset-password=TOKEN`. The page removes the fragment from the address bar and asks for confirmation. Verify in the same browser that requested the email.
- Set the [authenticator key](../apps/server/README.md#authenticator-key) to enable authenticator setup, replacement and two-step sign-in. Save recovery codes when prompted.
- Enable `passkeys` for verified accounts on [supported browsers](passkeys.md).
- Configure OAuth providers to offer social sign-in and account linking. Keep the registered callback paths under `/api/auth/callback/`. Successful callbacks return to `/auth`, including the pending MFA or verification step where needed.

## Deployment

- Forward `/auth`, `/auth/*` and `/api/auth/*` on one HTTPS origin. Preserve the configured Host, content security policy and no-store headers.
- Link to `/auth` from your app. After sign-in, users see account settings. The [OAuth issuer](issuer.md) adds consent and redirects to registered callbacks.
- Check sessions and resource permissions on each protected request.

## Embed in Blood

Set `hosted_ui: true` and optionally `ui_theme: "forest"` on `oath.Config`. Set `policy.app_name` for the brand. Call `oath.mount` as usual and reserve IDs 1000–1044. After validating the request host and handling unmatched routes, dispatch the hosted routes before your normal auth handlers.

```blood
if oath.is_hosted_route(req.route_id) {
    return oath.handle_hosted(req, config)
}
```

For provider callbacks, pass the response through `oath.hosted_redirect(move response)` when the UI is enabled. Point your mailer at the fragment links above. The [standalone server](../apps/server/main.blood) demonstrates the dispatch order.

## Test the UI

With the CLI built and Playwright Chromium installed, run the browser check from the repository root.

```sh
node apps/server/hosted_smoke.cjs
```

The test uses a temporary database, local relay and virtual authenticator. It covers registration, email verification, password changes and recovery, passkeys, MFA, recovery codes and session revocation.
