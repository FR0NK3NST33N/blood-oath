# Sign in with Apple

Blood Oath supports Apple's web authorization code flow in the embedded library and standalone server. This integration has signed fixture coverage only. Use test accounts.

## Configure Apple

1. Create a [Services ID for web sign-in](https://developer.apple.com/help/account/capabilities/configure-sign-in-with-apple-for-the-web/) associated with your primary App ID.
2. Register your public HTTPS domain and exact return URL, such as `https://app.example.org/api/auth/callback/apple`. Localhost and IP addresses are ineligible.
3. Create a Sign in with Apple key. Keep the downloaded `.p8` outside the checkout and container.

## Generate the client secret

Use the Services ID as `APPLE_CLIENT_ID`. Set `APPLE_CLIENT_SECRET` to a signed developer JWT. Never pass the private key itself.

The optional [Node helper](../scripts/apple-client-secret.mjs) signs a 30-day ES256 JWT locally. In a private shell with tracing disabled, substitute your identifiers and key path.

```sh
export APPLE_CLIENT_ID=org.example.web
APPLE_CLIENT_SECRET=$(
  APPLE_TEAM_ID=TEAM123456 APPLE_KEY_ID=KEY1234567 \
  APPLE_KEY_FILE=/secure/AuthKey_KEY1234567.p8 \
  node scripts/apple-client-secret.mjs
) && export APPLE_CLIENT_SECRET
```

Provision only the client ID and generated secret to Oath. Rotate the secret before expiry and restart all instances. The server does not refresh it automatically. The helper requires Node.js, while the server runs independently.

## Enable the provider

1. In the [server configuration](../apps/server/oath.example.json), set `"apple": true` and set `origin` to your registered HTTPS origin.
2. Preserve the public Host at your proxy. Forward both POST and GET to `/api/auth/callback/apple`.
3. Allow cross-site form submissions only on that callback. Keep origin checks on actions that start a flow.

### Embedded Blood

For an embedded application, pass the provider to `oath.mount` and `oath.handle_with_providers`.

```blood
let providers = oath.Providers {
    apple: .Some(oath.AppleConfig { client_id: services_id, client_secret: developer_jwt }),
}
```

## Start sign-in

Send `{"provider":"apple"}` to `POST /api/auth/sign-in/social` from the public origin and navigate to the returned URL. Use `POST /api/auth/link-social` from an existing verified account for explicit linking. The callback returns to the app with the usual Oath session or MFA challenge.

## Callback and identity

Apple requires [form POST when requesting email](https://developer.apple.com/documentation/signinwithapplerestapi/request-an-authorization-to-the-sign-in-with-apple-server.). The browser may omit the session cookie on this POST. Oath places only state and the code or a denial marker in a Secure, HttpOnly, 60-second cookie and redirects to a GET on the same path. This allows the original Lax cookies to accompany the GET. The code stays out of the URL. Redact cookies and callback bodies from logs.

<details>
<summary>How Oath validates the callback</summary>

Oath checks single-use state and the initiating browser's verifier before [exchanging the code](https://developer.apple.com/documentation/signinwithapplerestapi/generate-and-validate-tokens). [Apple's metadata](https://appleid.apple.com/.well-known/openid-configuration) does not advertise PKCE. The signed nonce binds the ID token to the initiating challenge. Oath validates the RS256 signature against Apple's keys, issuer, audience, timestamps and nonce. It ignores any profile or token in the browser form.

</details>

### Account matching

Apple's signed subject identifies the account. A [verified email](https://developer.apple.com/documentation/signinwithapple/receiving-a-users-identity-token) can register a new account, including a private relay address. Oath uses the address's local part as the initial display name when no signed name is available. A missing or unverified address requires prior linking. Matching email never merges accounts. Configure Apple's private email relay separately if your application sends mail to relay addresses.

## Test the helper

Run the [Blood checks](../README.md#verification) and test the signing helper separately.

```sh
node --test scripts/apple-client-secret.test.mjs
```
