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

fn main() {
    let suite: Suite = serde_json::from_reader(std::io::stdin()).unwrap();
    let expected = AccessRequirements {
        issuer: suite.issuer,
        audience: suite.audience,
        client_id: suite.client,
    };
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
