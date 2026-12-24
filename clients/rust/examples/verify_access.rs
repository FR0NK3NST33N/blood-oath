// Shared integration test driver for contracts/access.
use blood_oath::{AccessRequirements, AccessVerifier};
use serde::Deserialize;

#[derive(Deserialize)]
struct Case {
    name: String,
    keys: String,
    token: String,
    subject: String,
}

#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct Suite {
    issuer: String,
    audience: String,
    client: String,
    invalid_keys: Vec<String>,
    cases: Vec<Case>,
}

#[tokio::main(flavor = "current_thread")]
async fn main() {
    let suite: Suite = serde_json::from_reader(std::io::stdin()).unwrap();
    let expected = AccessRequirements {
        issuer: suite.issuer,
        audience: suite.audience,
        client_id: suite.client,
    };
    use axum::{body::Body, http::Request, middleware, routing::get, Extension, Router};
    use tower::ServiceExt;
    let first = &suite.cases[0];
    let verifier = AccessVerifier::new(&first.keys, expected.clone()).unwrap();
    let api = Router::new()
        .route(
            "/",
            get(|Extension(c): Extension<blood_oath::AccessClaims>| async move { c.sub }),
        )
        .route_layer(middleware::from_fn_with_state(
            verifier,
            blood_oath::require_access,
        ));
    let bearer = format!("Bearer {}", first.token);
    for (i, values) in [
        vec![bearer.clone()],
        vec![],
        vec![bearer.clone(), bearer.clone()],
        vec![format!("Basic {}", first.token)],
        vec![format!("{bearer}x")],
    ]
    .into_iter()
    .enumerate()
    {
        let mut req = Request::builder().uri("/");
        for value in values {
            req = req.header("authorization", value)
        }
        let res = api
            .clone()
            .oneshot(req.body(Body::empty()).unwrap())
            .await
            .unwrap();
        assert_eq!(res.headers()["cache-control"], "no-store");
        if i == 0 {
            assert_eq!(res.status(), 200);
            assert_eq!(
                axum::body::to_bytes(res.into_body(), 128)
                    .await
                    .unwrap()
                    .as_ref(),
                first.subject.as_bytes()
            );
        } else {
            assert_eq!(res.status(), 401);
            assert_eq!(res.headers()["www-authenticate"], "Bearer");
        }
    }
    for keys in suite.invalid_keys {
        assert!(AccessVerifier::new(&keys, expected.clone()).is_err());
    }
    for test in suite.cases {
        let verifier = AccessVerifier::new(&test.keys, expected.clone()).unwrap();
        let result = verifier.verify(&test.token);
        let subject = result
            .map(|c| {
                assert_eq!(c.scope, "openid profile");
                c.sub
            })
            .unwrap_or_default();
        assert_eq!(subject, test.subject, "{}", test.name);
    }
}
