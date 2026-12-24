# Hosted sign-in and account management

Blood Oath can serve a same-origin account page at `/auth`. It leaves the home page available to your application. The page is off by default. HTML, CSS, JavaScript and the landscape illustration ship in the binary. The page needs JavaScript and cookies and loads no third-party assets.

## Try it locally

Save this as `hosted.json` in the repository root.

```json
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

```sh
mise run build-server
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
- Set `OATH_MFA_KEY` to enable authenticator setup, replacement and two-step sign-in. Save recovery codes when prompted.
- Enable `passkeys` for verified accounts on [supported browsers](passkeys.md).
- Configure OAuth providers to offer social sign-in and account linking. Keep the registered callback paths under `/api/auth/callback/`. Successful callbacks return to `/auth`, including the pending MFA or verification step where needed.

## Deployment

Forward `/auth`, `/auth/*` and `/api/auth/*` to the same server on one public HTTPS origin, preserving the configured Host. Leave the page's content security policy and no-store headers intact. Your application can link directly to `/auth`. After sign-in the page shows account settings. The [optional OAuth issuer](issuer.md) adds a consent step and redirects only to registered callbacks. Your application still checks sessions and resource permissions on protected requests.

## Embed in Blood

Set `hosted_ui: true` and optionally `ui_theme: "forest"` on `oath.Config`. Set `policy.app_name` for the brand. Call `oath.mount` as usual and reserve IDs 1000–1044. After validating the request host and handling unmatched routes, dispatch the hosted routes before your normal auth handlers.

```blood
if oath.is_hosted_route(req.route_id) {
    return oath.handle_hosted(req, config)
}
```

For provider callbacks, pass the response through `oath.hosted_redirect(move response)` when the UI is enabled. Point your mailer at the fragment links above. The [standalone server](../apps/server/main.blood) demonstrates the dispatch order.

## Test the UI

After building the server, run `node apps/server/hosted_smoke.cjs` with Playwright and its Chromium browser installed. The check uses a temporary database, local mail relay and virtual authenticator. It exercises account creation, verification, password change and recovery, passkey enrollment, MFA enrollment, recovery-code sign-in and session revocation.
