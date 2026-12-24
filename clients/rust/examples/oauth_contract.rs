use blood_oath::{OAuthClient, OAuthOptions};
use serde::Deserialize;
use std::io::BufRead;
#[derive(Deserialize)]
struct Reply {
    callback: String,
    invalid: Vec<String>,
}

#[tokio::main(flavor = "current_thread")]
async fn main() {
    let mut lines = std::io::stdin().lock().lines();
    let first = lines.next().unwrap().unwrap();
    let mut value: serde_json::Value = serde_json::from_str(&first).unwrap();
    if value.get("probe").is_some() {
        let mut client = None;
        for i in 0..7 {
            if i > 0 {
                value = serde_json::from_str(&lines.next().unwrap().unwrap()).unwrap()
            }
            let token = if i < 4 {
                client =
                    Some(OAuthClient::new(serde_json::from_value(value.clone()).unwrap()).unwrap());
                value["probe"].as_str().unwrap()
            } else {
                value.as_str().unwrap()
            };
            let result = client.as_ref().unwrap().verify(token).await;
            println!("{}", if result.is_ok() { "yes" } else { "no" });
        }
        return;
    }
    let options: OAuthOptions = serde_json::from_str(&first).unwrap();
    let subject = serde_json::from_str::<serde_json::Value>(&first).unwrap()["subject"].clone();
    let jwt = options.audience.is_some();
    let attributes = options.attributes;
    let client = OAuthClient::new(options).unwrap();
    let mut pending = client.authorize().unwrap();
    println!("{}", pending.url);
    let reply: Reply = serde_json::from_str(&lines.next().unwrap().unwrap()).unwrap();
    for invalid in reply.invalid {
        assert!(pending.exchange(&invalid).await.is_err())
    }
    let pair = pending.exchange(&reply.callback).await.unwrap();
    assert!(pending.exchange(&reply.callback).await.is_err());
    assert_eq!(
        client.profile(&pair.access_token).await.unwrap().sub,
        subject
    );
    if attributes {
        use blood_oath::Attribute;
        let live = client.profile(&pair.access_token).await.unwrap();
        let signed = client.verify(&pair.access_token).await.unwrap();
        for fields in [
            live.oath_attributes.unwrap(),
            signed.oath_attributes.unwrap(),
        ] {
            assert_eq!(fields.len(), 3);
            assert!(matches!(fields["employee.level"], Attribute::Integer(3)));
            assert!(matches!(
                fields["employee.active"],
                Attribute::Boolean(true)
            ));
            assert!(matches!(&fields["employee.team"],Attribute::Text(s) if s=="A"));
        }
    }
    if jwt {
        assert_eq!(
            client.verify(&pair.access_token).await.unwrap().sub,
            subject
        );
        assert!(client
            .verify(&format!("{}x", pair.access_token))
            .await
            .is_err());
    }
    let next = client.refresh(&pair.refresh_token).await.unwrap();
    assert!(next.refresh_token != pair.refresh_token);
    assert!(client.profile(&pair.access_token).await.is_err());
    assert_eq!(
        client.profile(&next.access_token).await.unwrap().sub,
        subject
    );
    client.revoke(&next.refresh_token).await.unwrap();
    assert!(client.profile(&next.access_token).await.is_err());
    assert!(client.refresh(&next.refresh_token).await.is_err());
    if jwt {
        assert_eq!(
            client.verify(&next.access_token).await.unwrap().sub,
            subject
        )
    }
}
