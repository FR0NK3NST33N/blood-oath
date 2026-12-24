//! Blood Oath v1 session validation and Axum middleware.
use axum::{
    extract::{Request, State},
    http::{header, HeaderMap, HeaderValue, StatusCode},
    middleware::Next,
    response::{IntoResponse, Response},
};
use reqwest::{redirect::Policy, Url};
use serde::{Deserialize, Serialize};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

#[derive(Clone, Deserialize, Serialize)]
pub struct User {
    pub id: String,
    pub email: String,
    pub name: String,
}

#[derive(Clone, Deserialize)]
pub struct Session {
    pub user: User,
    pub expires_at: u64,
}

#[derive(Clone)]
pub struct Client {
    http: reqwest::Client,
    url: Url,
    host: HeaderValue,
}

#[derive(Debug)]
pub struct Unavailable;

fn origin(value: &str, direct: bool) -> Option<Url> {
    let url = Url::parse(value).ok()?;
    let host = url.host_str()?;
    let local = host == "localhost" || direct && matches!(host, "127.0.0.1" | "[::1]");
    (url.origin().ascii_serialization() == value
        && (url.scheme() == "https" || local && url.scheme() == "http"))
        .then_some(url)
}

fn hex(value: &str, size: usize) -> bool {
    value.len() == size
        && value
            .bytes()
            .all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f'))
}

fn session_cookie(headers: &HeaderMap) -> Option<HeaderValue> {
    let mut cookie = None;
    for line in headers.get_all(header::COOKIE) {
        for field in line.to_str().ok()?.split(';').map(str::trim) {
            if field.split('=').next()?.trim() != "__Host-oath" {
                continue;
            }
            if cookie.is_some() || !hex(field.strip_prefix("__Host-oath=")?, 64) {
                return None;
            }
            let mut value = HeaderValue::from_str(field).ok()?;
            value.set_sensitive(true);
            cookie = Some(value);
        }
    }
    cookie
}

impl Client {
    /// Use the configured public origin and an optional trusted direct endpoint.
    pub fn new(public: &str, endpoint: Option<&str>) -> Result<Self, &'static str> {
        Self::with_timeout(public, endpoint, Duration::from_secs(3))
    }

    pub fn with_timeout(
        public: &str,
        endpoint: Option<&str>,
        timeout: Duration,
    ) -> Result<Self, &'static str> {
        let public_url = origin(public, false).ok_or("invalid public origin")?;
        let host = HeaderValue::from_str(public_url.authority()).map_err(|_| "invalid host")?;
        let mut url = origin(endpoint.unwrap_or(public), true).ok_or("invalid endpoint")?;
        url.set_path("/api/auth/get-session");
        if timeout.is_zero() {
            return Err("invalid timeout");
        }
        let http = reqwest::Client::builder()
            .no_proxy()
            .redirect(Policy::none())
            .timeout(timeout)
            .build()
            .map_err(|_| "cannot create session client")?;
        Ok(Self { http, url, host })
    }

    /// Anonymous requests return Ok(None). Never reuse a previous session on error.
    pub async fn get_session(&self, headers: &HeaderMap) -> Result<Option<Session>, Unavailable> {
        let Some(cookie) = session_cookie(headers) else {
            return Ok(None);
        };
        let mut response = self
            .http
            .get(self.url.clone())
            .header(header::HOST, self.host.clone())
            .header(header::COOKIE, cookie)
            .header(header::ACCEPT, "application/json")
            .header(header::CACHE_CONTROL, "no-store")
            .send()
            .await
            .map_err(|_| Unavailable)?;
        let media = response
            .headers()
            .get(header::CONTENT_TYPE)
            .and_then(|v| v.to_str().ok())
            .and_then(|v| v.split(';').next());
        if response.status() != StatusCode::OK
            || !media.is_some_and(|v| v.trim().eq_ignore_ascii_case("application/json"))
        {
            return Err(Unavailable);
        }
        let mut body = Vec::new();
        while let Some(chunk) = response.chunk().await.map_err(|_| Unavailable)? {
            if body.len() + chunk.len() > 16384 {
                return Err(Unavailable);
            }
            body.extend_from_slice(&chunk);
        }
        let text = std::str::from_utf8(&body).map_err(|_| Unavailable)?;
        let Some(session) =
            serde_json::from_str::<Option<Session>>(text).map_err(|_| Unavailable)?
        else {
            return Ok(None);
        };
        let user = &session.user;
        let (local, domain) = user.email.split_once('@').ok_or(Unavailable)?;
        if !hex(&user.id, 32)
            || user.name.trim().is_empty()
            || user.name.chars().count() > 128
            || local.is_empty()
            || domain.is_empty()
            || domain.contains('@')
            || user.email.contains(char::is_whitespace)
            || user.email.chars().count() > 254
            || !(1..=9007199254740991).contains(&session.expires_at)
        {
            return Err(Unavailable);
        }
        let now = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map_err(|_| Unavailable)?
            .as_secs();
        Ok((session.expires_at > now).then_some(session))
    }
}

/// Mount with axum::middleware::from_fn_with_state and extract Extension<Session>.
pub async fn require_session(
    State(client): State<Client>,
    mut req: Request,
    next: Next,
) -> Response {
    let mut res = match client.get_session(req.headers()).await {
        Ok(Some(session)) => {
            req.extensions_mut().insert(session);
            next.run(req).await
        }
        Ok(None) => StatusCode::UNAUTHORIZED.into_response(),
        Err(_) => StatusCode::SERVICE_UNAVAILABLE.into_response(),
    };
    res.headers_mut()
        .insert(header::CACHE_CONTROL, HeaderValue::from_static("no-store"));
    res
}

mod access;
pub use access::{
    AccessClaims, AccessRequirements, AccessVerifier, Attribute, Attributes, InvalidAccessConfig,
};

mod oauth;
pub use oauth::{Authorization, OAuthClient, OAuthError, OAuthOptions, Profile, Tokens};

/// Mount with from_fn_with_state(verifier, require_access) and extract Extension<AccessClaims>.
pub async fn require_access(
    State(verifier): State<AccessVerifier>,
    mut req: Request,
    next: Next,
) -> Response {
    let claims = {
        let mut values = req.headers().get_all(header::AUTHORIZATION).iter();
        values
            .next()
            .filter(|_| values.next().is_none())
            .and_then(|value| value.to_str().ok())
            .and_then(|value| value.split_once(' '))
            .filter(|(scheme, _)| scheme.eq_ignore_ascii_case("Bearer"))
            .and_then(|(_, token)| verifier.verify(token))
    };
    let mut res = match claims {
        Some(claims) => {
            req.extensions_mut().insert(claims);
            next.run(req).await
        }
        None => (
            StatusCode::UNAUTHORIZED,
            [(header::WWW_AUTHENTICATE, "Bearer")],
        )
            .into_response(),
    };
    res.headers_mut()
        .insert(header::CACHE_CONTROL, HeaderValue::from_static("no-store"));
    res
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn direct_loopback_only() {
        assert!(origin("http://127.0.0.1:8787", true).is_some());
        assert!(origin("http://127.0.0.1:8787", false).is_none());
        for value in [
            "http://remote",
            "https://user@app.example",
            "https://app.example/path",
            "https://app.example?x=1",
        ] {
            assert!(origin(value, true).is_none());
        }
    }

    #[test]
    fn repeated_cookie_headers_are_anonymous() {
        let mut headers = HeaderMap::new();
        let field = HeaderValue::from_str(&format!("__Host-oath={}", "a".repeat(64))).unwrap();
        headers.append(header::COOKIE, field.clone());
        assert!(session_cookie(&headers).unwrap().is_sensitive());
        headers.append(header::COOKIE, field);
        assert!(session_cookie(&headers).is_none());
    }
}
