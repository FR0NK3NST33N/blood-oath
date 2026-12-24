# Issue OpenID Connect ID tokens

A registered public client can sign a user in through Blood Oath using authorization code, S256 PKCE and hosted consent. This experimental provider is disabled by default. To sign users in through another issuer, use the [external OIDC adapter](oidc.md).

## Start a local provider

[Build the server CLI](../CONTRIBUTING.md#standalone-server). The standalone signer requires `/usr/bin/openssl` on macOS or Linux. The provisioning script uses Node.js. Keep key material outside the repository and web root.

```sh
umask 077
keys="$(mktemp -d)"
node apps/server/oidc-keygen.mjs "$keys/first.pem"
export OATH_OIDC_KEY_FILE="$keys/first.pem"
```

The helper generates a 3072-bit RSA private key and the public file `first.pem.jwks.json`. It refuses to overwrite existing files. Use protected persistent storage for a deployment. Mount both files read-only when using the container, with permissions for its runtime user.

Save this example as `oath.json` and replace the callback with your registered client's exact URI.

```json
{
  "origin": "http://localhost:8787",
  "bind": "127.0.0.1",
  "port": 8787,
  "database": "oath.db",
  "google": false,
  "github": false,
  "hostedUi": true,
  "openidProvider": true,
  "oauthClients": [
    { "id": "notes", "name": "Notes", "redirectUri": "https://notes.example.org/callback" }
  ]
}
```

```sh
bin/oath serve --config oath.json
```

Use HTTPS outside localhost. Forward `/.well-known/openid-configuration` in addition to the [OAuth routes](issuer.md#enable-the-issuer). Check that the public origin matches the issuer exactly. Do not log tokens, cookies or callback queries.

## Integrate a client

| Endpoint | Purpose |
| --- | --- |
| `GET /.well-known/openid-configuration` | Discovery metadata for the configured origin |
| `GET /oauth/jwks` | Active and retained RSA public keys |
| `GET /oauth/authorize` | Authorization code with state, S256 PKCE and explicit consent |
| `POST /oauth/token` | Code exchange and refresh with form-encoded fields and client authentication method `none` |
| `GET` or `POST /oauth/userinfo` | Send the access token in the Bearer header with no body or query |
| `POST /oauth/revoke` | Revoke the underlying grant |

Follow the [OAuth client flow](issuer.md#client-flow) with `scope=openid` for the subject ID alone or `scope=openid profile` to add the display name at UserInfo. Send a fresh unpredictable nonce, keep it with the verifier and state, and verify it on return. The callback includes `iss`. Silent requests with `prompt=none` return `interaction_required`. Oath does not support forced reauthentication, `max_age`, email scope, dynamic registration or confidential clients.

At code exchange the client receives a signed `id_token` alongside an [opaque or JWT access token](issuer.md#choose-an-access-token-strategy) and an opaque refresh token. Use an OIDC library to validate the signature, allowed algorithm, issuer, audience, timestamps, nonce and access-token hash. Match UserInfo's `sub` to the ID token and use the issuer and subject together as the account identifier. A refresh returns a new access and refresh pair without a new ID token. The OAuth-only `profile` scope continues to use `/oauth/profile` and receives no ID token.

ID tokens are sign-in assertions. Never send one as an API bearer credential. A locally validated ID token can remain acceptable until its expiry, up to five minutes from issue plus any clock tolerance allowed by the client. Grant revocation and sign-out affect the next online UserInfo check. Applications manage the lifetime of their own sessions separately.

## Rotate keys

```sh
node apps/server/oidc-keygen.mjs "$keys/second.pem" "$keys/first.pem.jwks.json"
export OATH_OIDC_KEY_FILE="$keys/second.pem"
```

Restart with the new path. The first public key signs through its matching private PEM. The remaining keys verify earlier tokens. Supply up to seven earlier JWKS files to the helper. It retains only the first public key from each input. Include every key still in its overlap window.

For a rolling deployment, publish both public keys on all instances before switching signing keys. Put each instance's active key first. Allow client key caches to refresh. After the last old signer stops, retain its public key for at least the longest outstanding token lifetime plus clock tolerance. Then remove it from the public set and restart. The helper never needs the old private key. Compromise requires a separate incident response and consideration of cached keys and existing client sessions.

Oath checks the first key against a test signature at startup and checks each signature before committing a grant exchange. Missing keys, invalid signatures and signing errors fail closed. The standalone server starts a bounded OpenSSL process per signature (two for a JWT access token plus an ID token) inside the database write transaction. Measure contention before using this design under load.

## Embed and verify

Provide `oath.IdTokenSigner` in trusted host code. Its `sign(input)` returns an unpadded base64url RS256 signature of the supplied signing input. Set `config.openid` to `.Some(oath.openid_keys(public_jwks_json)?)` with that provider active. Enable hosted UI, register clients, reserve route IDs 1000–1045, and call `oath.handle_openid(req, config)` for issuer routes. Keep the signer in scope. The [standalone signer](../apps/server/signing.blood) is one implementation.

Run the [SQLite and PostgreSQL checks](storage.md#testing) with Node.js and OpenSSL available. For the independent browser flow, install Playwright Chromium and `oauth4webapi` 3, then run the browser check from the repository root.

```sh
node apps/server/hosted_smoke.cjs --openid
```

These are interoperability checks for the supported subset. The OpenID Foundation certification suite has not been run.

## Custom UserInfo claims

[Configure a client field list](issuer.md#share-selected-subject-fields) and request `openid profile oath:attributes` to read the consented fields in UserInfo. Discovery advertises the extension when at least one client has a field list. Individual clients still need their own list. Match `sub` before using the values. Use a fresh UserInfo request to see provisioning changes.
