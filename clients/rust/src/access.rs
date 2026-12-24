use super::origin;
use base64::{engine::general_purpose::URL_SAFE_NO_PAD as B64, Engine};
use ring::signature::{RsaPublicKeyComponents, RSA_PKCS1_2048_8192_SHA256};
use serde::{de::DeserializeOwned, Deserialize};
use std::{
    collections::HashMap,
    time::{SystemTime, UNIX_EPOCH},
};

#[derive(Clone)]
pub struct AccessRequirements {
    pub issuer: String,
    pub audience: String,
    pub client_id: String,
}

#[derive(Clone, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct AccessClaims {
    #[serde(default, deserialize_with = "decode_fields")]
    pub oath_attributes: Option<Attributes>,
    pub iss: String,
    pub aud: String,
    pub client_id: String,
    pub sub: String,
    pub scope: String,
    pub jti: String,
    pub iat: u64,
    pub exp: u64,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Header {
    alg: String,
    typ: String,
    kid: String,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Key {
    alg: String,
    kty: String,
    kid: String,
    r#use: String,
    n: String,
    e: String,
}

#[derive(Deserialize)]
struct Set {
    keys: Vec<Key>,
}

#[derive(Debug)]
pub struct InvalidAccessConfig;

/// Offline verifier for a trusted key snapshot. Cannot detect revocation.
#[derive(Clone)]
pub struct AccessVerifier {
    expected: AccessRequirements,
    keys: HashMap<String, Vec<u8>>,
}

#[derive(Clone, Deserialize)]
#[serde(untagged)]
pub enum Attribute {
    Text(String),
    Integer(i64),
    Boolean(bool),
}
pub type Attributes = HashMap<String, Attribute>;

pub(super) fn decode_fields<'de, D: serde::Deserializer<'de>>(
    d: D,
) -> Result<Option<Attributes>, D::Error> {
    struct Fields;
    impl<'de> serde::de::Visitor<'de> for Fields {
        type Value = Attributes;
        fn expecting(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result {
            f.write_str("an object with unique subject fields")
        }
        fn visit_map<M: serde::de::MapAccess<'de>>(
            self,
            mut map: M,
        ) -> Result<Self::Value, M::Error> {
            let mut fields = Attributes::new();
            while let Some((key, value)) = map.next_entry()? {
                if fields.insert(key, value).is_some() {
                    return Err(serde::de::Error::custom("duplicate subject field"));
                }
            }
            Ok(fields)
        }
    }
    let fields = d.deserialize_map(Fields)?;
    let valid = fields.len() <= 32
        && fields.iter().all(|(name, v)| {
            name.split('.').count() == 2
                && name.split('.').all(|s| {
                    !s.is_empty()
                        && s.len() <= 64
                        && s.as_bytes()[0].is_ascii_alphabetic()
                        && s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_')
                })
                && match v {
                    Attribute::Text(t) => t.len() <= 512,
                    Attribute::Integer(n) => n.unsigned_abs() <= 9007199254740991,
                    Attribute::Boolean(_) => true,
                }
        });
    if !valid {
        return Err(serde::de::Error::custom("invalid subject fields"));
    }
    Ok(Some(fields))
}

fn identifier(s: &str) -> bool {
    (1..=128).contains(&s.len())
        && s.bytes()
            .all(|b| b.is_ascii_alphanumeric() || b"._~-".contains(&b))
}

// serde also accepts positional arrays for structs. JWTs require objects.
fn object<T: DeserializeOwned>(part: &str) -> Option<T> {
    let bytes = B64.decode(part).ok()?;
    if bytes.iter().find(|b| !b.is_ascii_whitespace()) != Some(&b'{') {
        return None;
    }
    serde_json::from_slice(&bytes).ok()
}

impl AccessVerifier {
    pub fn new(jwks: &str, expected: AccessRequirements) -> Result<Self, InvalidAccessConfig> {
        let set: Set = serde_json::from_str(jwks).map_err(|_| InvalidAccessConfig)?;
        if origin(&expected.issuer, false).is_none()
            || origin(&expected.audience, false).is_none()
            || !identifier(&expected.client_id)
            || !(1..=8).contains(&set.keys.len())
        {
            return Err(InvalidAccessConfig);
        }
        let mut keys = HashMap::new();
        for key in set.keys {
            let n = B64.decode(key.n).map_err(|_| InvalidAccessConfig)?;
            if !identifier(&key.kid)
                || key.kty != "RSA"
                || key.alg != "RS256"
                || key.r#use != "sig"
                || key.e != "AQAB"
                || !(256..=512).contains(&n.len())
                || n[0] < 128
                || n[n.len() - 1] & 1 == 0
                || keys.values().any(|prev| prev == &n)
                || keys.insert(key.kid, n).is_some()
            {
                return Err(InvalidAccessConfig);
            }
        }
        Ok(Self { expected, keys })
    }

    pub fn verify(&self, token: &str) -> Option<AccessClaims> {
        if token.len() > 3500 {
            return None;
        }
        let (input, sig) = token.rsplit_once('.')?;
        let (head, body) = input.split_once('.')?;
        let header: Header = object(head)?;
        if header.typ != "at+jwt" || header.alg != "RS256" {
            return None;
        }
        let key = RsaPublicKeyComponents {
            n: self.keys.get(&header.kid)?.as_slice(),
            e: &[1, 0, 1][..],
        };
        key.verify(
            &RSA_PKCS1_2048_8192_SHA256,
            input.as_bytes(),
            &B64.decode(sig).ok()?,
        )
        .ok()?;
        let c: AccessClaims = object(body)?;
        let now = SystemTime::now().duration_since(UNIX_EPOCH).ok()?.as_secs();
        (c.iss == self.expected.issuer
            && c.aud == self.expected.audience
            && c.client_id == self.expected.client_id
            && !c.sub.is_empty()
            && !c.scope.is_empty()
            && (c.oath_attributes.is_none() || c.scope.ends_with(" oath:attributes"))
            && !c.jti.is_empty()
            && c.iat <= now
            && c.exp > now
            && c.exp - c.iat <= 300)
            .then_some(c)
    }
}
