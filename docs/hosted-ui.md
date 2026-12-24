# Hosted sign-in and account management

Enable `/auth` to give users sign-in and account settings while your application keeps `/`. The page is off by default. The binary includes all default assets. Browsers need JavaScript and cookies.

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

The default is a centered form with a keyhole logo. `appName` sets the brand and page title. Choose `ruby` (default), `forest` or `ocean` for `uiTheme`. The optional `appearance` object controls presentation on sign-in, account and consent screens. Everything returned by `/auth/settings` is public. Keep credentials out of these fields.

For example, merge these fields into the configuration above. Restart the server and reload `/auth`.

```json
{
  "appName": "Harbor",
  "uiTheme": "ocean",
  "appearance": {
    "layout": "centered",
    "mode": "system",
    "font": "sans",
    "primaryColor": "#225687",
    "heading": "Sign in to Harbor",
    "intro": "Use your work account to continue.",
    "providerOrder": ["github", "google"],
    "showPoweredBy": false
  }
}
```

To restore the previous illustrated page, use `"appearance": { "layout": "split", "logo": "original" }`. For a solid side panel, also set `"illustration": "none"`. The centered layout skips the artwork entirely.

| Appearance field | Choices and defaults |
| --- | --- |
| `layout` | `centered` (default) or `split`. On narrow screens the split panel moves above the form. |
| `logo` | `keyhole` (default), `original`, `none` or a local image path. A failed image falls back to the keyhole. |
| `illustration` | `landscape` (default), `none` or a local image path for the split panel. |
| `favicon` | Optional local image path. |
| `mode` | `light` (default), `dark` or `system` to follow the device setting. |
| `font` | `serif` (default) or `sans` for headings and branding. |
| `primaryColor` | Optional six-digit hex value such as `#225687`. Primary buttons choose black or white text. Links retain the theme color. |
| `heading`, `intro` | Plain sign-in text up to 96 and 256 bytes respectively. The heading defaults to “Welcome back”. An empty intro uses the app name in the default sentence. |
| `providerOrder` | List provider IDs once each. Choices are `google`, `github`, `microsoft`, `apple`, `discord` and `oidc`. Disabled providers stay hidden. Other enabled providers follow in their usual order. |
| `privacy`, `terms`, `support` | Optional paths for footer links. |
| `showPoweredBy` | Show the Blood Oath footer credit by default. Set to `false` to hide it. |

Serve your own files and links through the app or reverse proxy on the same origin, for example `/assets/harbor.svg` or `/privacy`. The standalone server does not serve an arbitrary directory. Use a single leading slash and path segments containing letters, digits, hyphens, underscores, dots or tildes. External URLs, query strings, fragments and traversal segments are rejected.

For a completely custom interface, leave `hostedUi` off and use the same-origin authentication API. The OAuth issuer requires the hosted consent page.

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

Set `hosted_ui: true` and optionally `ui_theme: "forest"` on `oath.Config`. Set `policy.app_name` for the brand. Pass `appearance: oath.Appearance { layout: "split", mode: "system", show_powered_by: false }` for a split page with automatic color mode and no footer credit. Blood uses snake_case for the fields in the table above. Call `oath.mount` as usual and reserve IDs 1000–1049. After validating the request host and handling unmatched routes, dispatch the hosted routes before your normal auth handlers.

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

The test uses a temporary database, local relay and virtual authenticator. It covers centered and split layouts, custom assets, dark mode, provider order, registration, email verification, password changes and recovery, passkeys, MFA, recovery codes and session revocation.
