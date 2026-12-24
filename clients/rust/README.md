# Blood Oath for Rust and Axum

Use Axum 0.8 and Tokio to require a session on selected routes. The client uses reqwest with rustls.

## Try the example

[Start Oath](../../apps/server/README.md#run-locally) with Docker or Blood. With Rust and Cargo installed, run the example in another terminal from the repository root.

```sh
OATH_ORIGIN=http://localhost:8787 OATH_ENDPOINT=http://127.0.0.1:8787 \
  cargo run --locked -p oath-example
```

The [example](../../examples/rust-api/src/main.rs) listens on loopback port 8080. In a third terminal, check that an anonymous request returns `401`.

```sh
curl -i http://localhost:8080/me
```

Try the [protected endpoint](../../contracts/v1/README.md#try-a-protected-endpoint) or run the [Rust tests](../../CONTRIBUTING.md#rust).

## Protect a route

Use the [example manifest](../../examples/rust-api/Cargo.toml) for local path dependencies. Apply the middleware only to protected routes.

```rust
use axum::{middleware, routing::get, Extension, Json, Router};
use blood_oath::{require_session, Client, Session, User};

async fn me(Extension(session): Extension<Session>) -> Json<User> {
    Json(session.user)
}

let client = Client::new("https://app.example.org", Some("http://127.0.0.1:8787"))?;
let app: Router = Router::new()
    .route("/me", get(me))
    .route_layer(middleware::from_fn_with_state(client, require_session));
```

## Optional authentication

For optional authentication, call `client.get_session(headers).await`. Anonymous requests return `Ok(None)`. Treat `Err(Unavailable)` as a service failure. Middleware returns 401 or 503 respectively. The default deadline is three seconds. Use `Client::with_timeout` to override it.

## Verify JWT access tokens offline

For a [JWT client](../../docs/issuer.md#choose-an-access-token-strategy), load the public JSON from the trusted issuer's `/oauth/jwks`. Keep the issuer, API audience and client ID in application configuration. Build one verifier at startup and replace it on [key rotation](../../docs/openid-provider.md#rotate-keys). The SDK makes no network requests during verification.

Pass the raw token from a single Bearer header. Reject missing or ambiguous credentials. This example checks the `profile` scope and returns a user ID for the configured issuer.

```rust
use blood_oath::{AccessRequirements, AccessVerifier, InvalidAccessConfig};

fn build(jwks: &str) -> Result<AccessVerifier, InvalidAccessConfig> {
    AccessVerifier::new(jwks, AccessRequirements {
        issuer: "https://auth.example.org".into(),
        audience: "https://api.example.org".into(),
        client_id: "notes".into(),
    })
}

fn subject(verifier: &AccessVerifier, token: &str) -> Option<String> {
    let claims = verifier.verify(token)?;
    claims.scope.split(' ').any(|word| word == "profile").then_some(claims.sub)
}
```

Reject failed verification. Enforce business permissions separately. These helpers accept Blood Oath RS256 access tokens only. Existing session middleware continues to check cookies online. For immediate revocation or current custom attributes, use a [live lookup](../../docs/issuer.md#read-the-profile). Offline tokens can remain valid for up to five minutes after sign-out.

Run `mise run verify-access` from the repository root for the shared issuer and offline SDK checks.

## OAuth client

Reuse an [OAuth client](../../docs/issuer.md#oauth-client-sdks) across requests. Clones share the key cache. Use `None` for an opaque client audience.

```rust
use blood_oath::{OAuthClient, OAuthOptions};

let client = OAuthClient::new(OAuthOptions {
    issuer: "https://auth.example.org".into(),
    client_id: "notes".into(),
    redirect_uri: "https://notes.example.org/cb".into(),
    audience: Some("https://api.example.org".into()),
    attributes: false,
})?;
let mut pending = client.authorize()?;
// Store pending in the initiating browser's server-side session and redirect to pending.url.
// Retrieve and remove it in the callback handler.
let pair = pending.exchange(callback_url).await?;
let profile = client.profile(&pair.access_token).await?;
let claims = client.verify(&pair.access_token).await?; // JWT only
let next = client.refresh(&pair.refresh_token).await?;
client.revoke(&next.refresh_token).await?;
```

Use `profile.sub` with the issuer for identity. Reject verification errors. Serialize refreshes and save both new tokens together.

## Protect a bearer route

Supply the offline verifier as Axum middleware state. The handler receives verified claims in a request extension. Missing, invalid or duplicate credentials return 401.

```rust
use axum::{Extension, Router, http::StatusCode, middleware, routing::get};
use blood_oath::{AccessClaims, require_access};

async fn me(Extension(claims): Extension<AccessClaims>) -> Result<String, StatusCode> {
    if !claims.scope.split(' ').any(|s| s == "profile") {
        return Err(StatusCode::FORBIDDEN);
    }
    Ok(claims.sub)
}

let api: Router = Router::new().route("/me", get(me))
    .route_layer(middleware::from_fn_with_state(verifier, require_access));
```
