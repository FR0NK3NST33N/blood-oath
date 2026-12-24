# Passkeys

Add a passkey to a verified account to sign in with WebAuthn. Your authenticator keeps the private key, biometric data and device PIN. If you use two-step sign-in, you still need the second factor.

## Try the playground

After [native setup](../README.md#install-blood-for-native-development), start the simulation.

```sh
OATH_DEMO=1 blood run demo.main
```

1. Open [localhost:14317](http://localhost:14317). Sign in with a simulated provider or verify a password account in the inbox.
2. Within five minutes, open **Passkeys**, name the key and choose **Add passkey**.
3. Complete the browser prompt. Sign out and choose **Sign in with a passkey**.
4. If prompted, enter an authenticator or recovery code.

Use a disposable test credential. Restarting the simulated server discards its public key records. Your password manager can retain the corresponding credential until you delete it there. Remove it in both places after testing.

## Enable the API

- **Standalone server** — Set `"passkeys": true` in the top level of your server JSON. It defaults to false. `appName` is the relying party display name. Serve the app and auth routes on the same public HTTPS origin. Local development can use HTTP on localhost.
- **Embedded Blood** — Set `config.policy.passkeys = true` before `oath.mount(mut router, config)?`. Pass the same policy to `oath.handle` or `oath.handle_with_providers`. Run `oath.install()` for the additive schema change. Route IDs 1024–1029 belong to the passkey endpoints.
- **Recovery** — Keep the original password or social provider available. Passkeys do not count as the last removable social sign-in method. If you lose a device, sign in another way and remove its passkey. Password reset preserves passkeys and TOTP. Recovery codes replace the TOTP step only.

The RP ID is the hostname of the configured origin. The client data origin must match the full configured origin, including its port. Changing the hostname can make existing keys unavailable. Keep this setting identical on every instance. Use a secure browser context and a top-level page.

## Browser contract

All routes are under `/api/auth/passkeys`. Send JSON and the correct Origin for POST. Use same-origin cookies. The [playground](../apps/playground/index.html) includes complete browser calls. Binary fields use unpadded base64url.

| Route | Request and response |
| --- | --- |
| POST `/register/options` | Send `{}` from a fresh session. Receive `challenge`, `rpId`, `rpName`, `user` and `exclude`. |
| POST `/register/verify` | Send `id`, `label`, `clientDataJSON` and `attestationObject`. Success returns 204. |
| POST `/sign-in/options` | Send `{}`. Returns a challenge and RP details without an account lookup. |
| POST `/sign-in/verify` | Send `id`, `userHandle`, `clientDataJSON`, `authenticatorData` and `signature`. Expect a session with 200 or a pending MFA or email check with 202. |
| GET `/list` | Returns the current user's credential IDs, labels, creation times and last-use times in Unix seconds. Zero means unused. |
| POST `/remove` | Send `{"id":"…"}` from a fresh session. Returns 204, revokes other sessions and cancels pending MFA challenges. |

### Browser options

For registration, decode the returned `user.id` as base64url bytes for the WebAuthn user handle. Map each excluded ID to a public-key credential descriptor. Request ES256 (`alg: -7`), `residentKey: "required"`, `userVerification: "required"` and `attestation: "none"`. For sign-in, omit the allow list and require user verification. Pass the exact bytes of the returned client data through without reserializing JSON.

### Limits and retries

- Enrollment and removal require verified email and a session less than five minutes old.
- Each account can have 16 keys per relying party. Labels allow 64 UTF-8 bytes without colons or control characters.
- Challenges expire after three minutes. A Strict, Secure, HttpOnly cookie binds one operation to the browser. After a failed proof, start again.
- Oath stores the credential ID, public key, account, relying party, backup eligibility, signature counter, label and timestamps.

## Tested scope

<details>
<summary>Supported algorithms, counters and attestation</summary>

The [verifier](../packages/oath/webauthn.blood) checks ceremony type, challenge, exact origin, RP ID hash, user presence and verification, credential ID and handle, backup eligibility and ES256 signatures. Both counters may remain zero. Otherwise the counter must increase. A database transaction rechecks the credential and updates the counter before session or MFA challenge issuance. The server rejects cross-origin ceremonies, extension data, other key algorithms and attestation formats. It requires a canonical five-entry CTAP2 EC2 key and definite-length CBOR. No hardware provenance is asserted. See the [WebAuthn registration and assertion algorithms](https://www.w3.org/TR/webauthn-3/#sctn-rp-operations).

</details>

Run the [workspace checks](../README.md#verification) and the [SQLite and PostgreSQL smoke tests](storage.md#testing). The HTTP suites use Python 3 and the OpenSSL CLI to [generate a temporary test credential and sign challenges](../apps/server/passkey_smoke.py). PostgreSQL testing also requires Docker. Test target devices before relying on this experimental implementation. Use upstream request limits for anonymous option creation, which allocates a short-lived database record.
