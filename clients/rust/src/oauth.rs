use super::{hex, origin, AccessClaims, AccessRequirements, AccessVerifier};
use base64::{engine::general_purpose::URL_SAFE_NO_PAD as B64, Engine};
use reqwest::{redirect::Policy, Url};
use ring::{
    digest::{digest, SHA256},
    rand::{SecureRandom, SystemRandom},
};
use serde::Deserialize;
use std::{
    sync::Arc,
    time::{Duration, Instant},
};
use tokio::sync::Mutex;

#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct OAuthOptions {
    pub issuer: String,
    pub client_id: String,
    pub redirect_uri: String,
    pub audience: Option<String>,
    #[serde(default)]
    pub attributes: bool,
}
#[derive(Deserialize)]
pub struct Tokens {
    pub access_token: String,
    pub refresh_token: String,
    pub token_type: String,
    pub expires_in: u64,
    pub scope: String,
}
#[derive(Deserialize)]
pub struct Profile {
    #[serde(default, deserialize_with = "super::access::decode_fields")]
    pub oath_attributes: Option<super::Attributes>,
    pub iss: String,
    pub client_id: String,
    pub sub: String,
    pub name: String,
}
#[derive(Deserialize)]
struct Discovery {
    issuer: String,
    jwks_uri: String,
}
#[derive(Debug)]
pub struct OAuthError;

#[derive(Default)]
struct Cache {
    keys: Option<(Instant, Arc<AccessVerifier>)>,
    retry: Option<Instant>,
}

#[derive(Clone)]
pub struct OAuthClient {
    options: Arc<OAuthOptions>,
    http: reqwest::Client,
    cache: Arc<Mutex<Cache>>,
}
pub struct Authorization {
    pub url: String,
    client: OAuthClient,
    state: String,
    verifier: String,
    created: Instant,
    used: bool,
}

fn secret() -> Result<String, OAuthError> {
    let mut data = [0u8; 32];
    SystemRandom::new()
        .fill(&mut data)
        .map_err(|_| OAuthError)?;
    Ok(B64.encode(data))
}

fn refresh_token(value: &str) -> bool {
    value.strip_prefix("oath_rt_").is_some_and(|v| hex(v, 64))
}

impl Authorization {
    pub async fn exchange(&mut self, callback: &str) -> Result<Tokens, OAuthError> {
        let o = &self.client.options;
        if self.used
            || self.created.elapsed() >= Duration::from_secs(600)
            || callback.contains('#')
            || !callback.starts_with(&format!("{}?", o.redirect_uri))
        {
            return Err(OAuthError);
        }
        let url = Url::parse(callback).map_err(|_| OAuthError)?;
        let mut query = std::collections::HashMap::new();
        for (k, v) in url.query_pairs() {
            if query.insert(k, v).is_some() {
                return Err(OAuthError);
            }
        }
        let code = query.get("code").ok_or(OAuthError)?;
        if query.len() != 3
            || query.get("state").map(|v| v.as_ref()) != Some(self.state.as_str())
            || query.get("iss").map(|v| v.as_ref()) != Some(o.issuer.as_str())
            || !hex(code, 64)
        {
            return Err(OAuthError);
        }
        self.used = true;
        self.client
            .tokens(&[
                ("grant_type", "authorization_code"),
                ("code", code),
                ("code_verifier", &self.verifier),
                ("redirect_uri", &o.redirect_uri),
            ])
            .await
    }
}

impl OAuthClient {
    fn scope(&self) -> &'static str {
        if self.options.attributes {
            "profile oath:attributes"
        } else {
            "profile"
        }
    }
    pub fn new(o: OAuthOptions) -> Result<Self, OAuthError> {
        let redirect = Url::parse(&o.redirect_uri).map_err(|_| OAuthError)?;
        if origin(&o.issuer, false).is_none()
            || o.audience
                .as_ref()
                .is_some_and(|a| origin(a, false).is_none())
            || origin(&redirect.origin().ascii_serialization(), false).is_none()
            || !redirect.username().is_empty()
            || redirect.password().is_some()
            || redirect.as_str() != o.redirect_uri
            || redirect.query().is_some()
            || redirect.fragment().is_some()
            || o.client_id.is_empty()
            || o.client_id.len() > 128
            || !o
                .client_id
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || b"._~-".contains(&b))
        {
            return Err(OAuthError);
        }
        let http = reqwest::Client::builder()
            .no_proxy()
            .redirect(Policy::none())
            .timeout(Duration::from_secs(3))
            .build()
            .map_err(|_| OAuthError)?;
        Ok(Self {
            options: Arc::new(o),
            http,
            cache: Default::default(),
        })
    }

    pub fn authorize(&self) -> Result<Authorization, OAuthError> {
        let state = secret()?;
        let verifier = secret()?;
        let challenge = B64.encode(digest(&SHA256, verifier.as_bytes()));
        let o = &self.options;
        let mut url =
            Url::parse(&format!("{}/oauth/authorize", o.issuer)).map_err(|_| OAuthError)?;
        url.query_pairs_mut().extend_pairs([
            ("client_id", o.client_id.as_str()),
            ("redirect_uri", &o.redirect_uri),
            ("state", &state),
            ("response_type", "code"),
            ("scope", self.scope()),
            ("code_challenge_method", "S256"),
            ("code_challenge", &challenge),
        ]);
        Ok(Authorization {
            url: url.into(),
            client: self.clone(),
            state,
            verifier,
            created: Instant::now(),
            used: false,
        })
    }

    async fn request(
        &self,
        path: &str,
        form: &[(&str, &str)],
        token: Option<&str>,
    ) -> Result<Vec<u8>, OAuthError> {
        let url = format!("{}{path}", self.options.issuer);
        let mut req = if form.is_empty() {
            self.http.get(url)
        } else {
            let mut fields = form.to_vec();
            fields.push(("client_id", &self.options.client_id));
            self.http.post(url).form(&fields)
        };
        if let Some(t) = token {
            req = req.bearer_auth(t)
        }
        let mut res = req
            .header("cache-control", "no-store")
            .send()
            .await
            .map_err(|_| OAuthError)?;
        if res.status() != 200 {
            return Err(OAuthError);
        }
        if path == "/oauth/revoke" {
            return Ok(vec![]);
        }
        if res
            .headers()
            .get("content-type")
            .and_then(|v| v.to_str().ok())
            .and_then(|v| v.split(';').next())
            != Some("application/json")
        {
            return Err(OAuthError);
        }
        let mut body = Vec::new();
        while let Some(chunk) = res.chunk().await.map_err(|_| OAuthError)? {
            if body.len() + chunk.len() > 65536 {
                return Err(OAuthError);
            }
            body.extend_from_slice(&chunk);
        }
        if body.iter().find(|b| !b.is_ascii_whitespace()) != Some(&b'{') {
            return Err(OAuthError);
        }
        Ok(body)
    }

    fn access(&self, t: &str) -> bool {
        if self.options.audience.is_none() {
            return t.strip_prefix("oath_at_").is_some_and(|v| hex(v, 64));
        }
        t.len() <= 3500
            && t.split('.').count() == 3
            && t.split('.').all(|part| {
                !part.is_empty()
                    && part
                        .bytes()
                        .all(|b| b.is_ascii_alphanumeric() || b"_-".contains(&b))
            })
    }

    async fn tokens(&self, form: &[(&str, &str)]) -> Result<Tokens, OAuthError> {
        let t: Tokens = serde_json::from_slice(&self.request("/oauth/token", form, None).await?)
            .map_err(|_| OAuthError)?;
        if !self.access(&t.access_token)
            || !refresh_token(&t.refresh_token)
            || t.token_type != "Bearer"
            || t.scope != self.scope()
            || !(1..=300).contains(&t.expires_in)
        {
            return Err(OAuthError);
        }
        Ok(t)
    }
    pub async fn refresh(&self, token: &str) -> Result<Tokens, OAuthError> {
        if !refresh_token(token) {
            return Err(OAuthError);
        }
        self.tokens(&[("grant_type", "refresh_token"), ("refresh_token", token)])
            .await
    }
    pub async fn revoke(&self, token: &str) -> Result<(), OAuthError> {
        if !self.access(token) && !refresh_token(token) {
            return Err(OAuthError);
        }
        self.request("/oauth/revoke", &[("token", token)], None)
            .await?;
        Ok(())
    }
    pub async fn profile(&self, token: &str) -> Result<Profile, OAuthError> {
        if !self.access(token) {
            return Err(OAuthError);
        }
        let p: Profile =
            serde_json::from_slice(&self.request("/oauth/profile", &[], Some(token)).await?)
                .map_err(|_| OAuthError)?;
        if p.iss != self.options.issuer
            || p.client_id != self.options.client_id
            || (self.options.attributes && p.oath_attributes.is_none())
            || p.sub.is_empty()
            || p.name.is_empty()
        {
            return Err(OAuthError);
        }
        Ok(p)
    }

    pub async fn verify(&self, token: &str) -> Result<AccessClaims, OAuthError> {
        let o = &self.options;
        let audience = o.audience.as_ref().ok_or(OAuthError)?;
        if !self.access(token) {
            return Err(OAuthError);
        }
        let snapshot = self.cache.lock().await.keys.clone();
        if let Some((loaded, keys)) = &snapshot {
            if loaded.elapsed() < Duration::from_secs(60) {
                if let Some(c) = keys.verify(token) {
                    return Ok(c);
                }
            }
        }
        let mut cache = self.cache.lock().await;
        if snapshot.as_ref().map(|s| s.0) == cache.keys.as_ref().map(|s| s.0) {
            if cache
                .retry
                .is_some_and(|last| last.elapsed() < Duration::from_secs(5))
            {
                return Err(OAuthError);
            }
            cache.retry = Some(Instant::now());
            let doc: Discovery = serde_json::from_slice(
                &self
                    .request("/.well-known/openid-configuration", &[], None)
                    .await?,
            )
            .map_err(|_| OAuthError)?;
            if doc.issuer != o.issuer || doc.jwks_uri != format!("{}/oauth/jwks", o.issuer) {
                return Err(OAuthError);
            }
            let body = self.request("/oauth/jwks", &[], None).await?;
            let keys = AccessVerifier::new(
                std::str::from_utf8(&body).map_err(|_| OAuthError)?,
                AccessRequirements {
                    issuer: o.issuer.clone(),
                    audience: audience.clone(),
                    client_id: o.client_id.clone(),
                },
            )
            .map_err(|_| OAuthError)?;
            cache.keys = Some((Instant::now(), Arc::new(keys)));
        }
        cache
            .keys
            .as_ref()
            .ok_or(OAuthError)?
            .1
            .verify(token)
            .ok_or(OAuthError)
    }
}
