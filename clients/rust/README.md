# Blood Oath for Rust and Axum

Use the [example manifest](../../examples/rust-api/Cargo.toml) for local path dependencies. The crate uses Axum 0.8, Tokio and reqwest with rustls. From the repository root, start `mise run serve` and run the example in a second terminal.

```sh
OATH_ORIGIN=http://localhost:8787 OATH_ENDPOINT=http://127.0.0.1:8787 \
  cargo run --locked -p oath-example
```

The [example](../../examples/rust-api/src/main.rs) listens on loopback port 8080. Apply the middleware only to protected routes.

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

For optional authentication, call `client.get_session(headers).await`. Anonymous requests return `Ok(None)`. Treat `Err(Unavailable)` as a service failure. Middleware returns 401 or 503 respectively. The default deadline is three seconds. Use `Client::with_timeout` to override it.

Run `mise run verify-rust` to test the crate and example against the [session contract](../../contracts/v1/README.md).
