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
