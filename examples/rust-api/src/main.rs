use axum::{middleware, routing::get, Extension, Json, Router};
use blood_oath::{require_session, Client, Session, User};
use std::env;

async fn me(Extension(session): Extension<Session>) -> Json<User> {
    Json(session.user)
}

#[tokio::main]
async fn main() {
    let origin = env::var("OATH_ORIGIN").expect("set OATH_ORIGIN");
    let endpoint = env::var("OATH_ENDPOINT").ok();
    let client = Client::new(&origin, endpoint.as_deref()).expect("invalid Oath configuration");
    let app = Router::new()
        .route("/me", get(me))
        .route_layer(middleware::from_fn_with_state(client, require_session));
    let port = env::var("PORT")
        .unwrap_or_else(|_| "8080".into())
        .parse::<u16>()
        .expect("invalid port");
    let listener = tokio::net::TcpListener::bind(("127.0.0.1", port))
        .await
        .unwrap();
    axum::serve(listener, app).await.unwrap();
}
