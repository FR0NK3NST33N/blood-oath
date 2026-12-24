package oath

import (
	"bytes"
	"crypto"
	"crypto/rsa"
	"crypto/sha256"
	"encoding/base64"
	"encoding/json"
	"errors"
	"io"
	"math/big"
	"regexp"
	"strings"
	"time"
	"unicode/utf8"
)

type AccessRequirements struct{ Issuer, Audience, ClientID string }
type Attributes map[string]any

var fieldName = regexp.MustCompile(`^[A-Za-z][A-Za-z0-9_]{0,63}\.[A-Za-z][A-Za-z0-9_]{0,63}$`)

func (a *Attributes) UnmarshalJSON(data []byte) error {
	d := json.NewDecoder(bytes.NewReader(data))
	d.UseNumber()
	if t, err := d.Token(); err != nil || t != json.Delim('{') {
		return errAccessConfig
	}
	attrs := Attributes{}
	for d.More() {
		k, e := d.Token()
		key, ok := k.(string)
		if e != nil || !ok || !fieldName.MatchString(key) || attrs[key] != nil || len(attrs) >= 32 {
			return errAccessConfig
		}
		v, e := d.Token()
		if e != nil {
			return errAccessConfig
		}
		switch value := v.(type) {
		case bool:
			attrs[key] = value
		case string:
			if len(value) > 512 {
				return errAccessConfig
			}
			attrs[key] = value
		case json.Number:
			n, e := value.Int64()
			if e != nil || n < -9007199254740991 || n > 9007199254740991 {
				return errAccessConfig
			}
			attrs[key] = n
		default:
			return errAccessConfig
		}
	}
	*a = attrs
	return nil
}

type AccessClaims struct {
	Attributes Attributes `json:"oath_attributes"`
	Issuer     string     `json:"iss"`
	Audience   string     `json:"aud"`
	ClientID   string     `json:"client_id"`
	Subject    string     `json:"sub"`
	Scope      string     `json:"scope"`
	ID         string     `json:"jti"`
	IssuedAt   int64      `json:"iat"`
	ExpiresAt  int64      `json:"exp"`
}

type AccessVerifier struct {
	expected AccessRequirements
	keys     map[string]*rsa.PublicKey
}

var accessID = regexp.MustCompile(`^[A-Za-z0-9._~-]{1,128}$`)
var errAccessConfig = errors.New("invalid Blood Oath verification configuration")

func rawURL(s string) []byte {
	data, err := base64.RawURLEncoding.Strict().DecodeString(s)
	if err != nil || strings.ContainsAny(s, "\r\n") {
		return nil
	}
	return data
}

// NewAccessVerifier builds an offline verifier from a trusted issuer's public JWKS.
func NewAccessVerifier(jwks []byte, expected AccessRequirements) (*AccessVerifier, error) {
	if _, err := origin(expected.Issuer, false); err != nil {
		return nil, err
	}
	if _, err := origin(expected.Audience, false); err != nil {
		return nil, err
	}
	var set struct {
		Keys []struct{ Kid, Kty, Alg, Use, N, E string }
	}
	dec := json.NewDecoder(bytes.NewReader(jwks))
	dec.DisallowUnknownFields()
	if !accessID.MatchString(expected.ClientID) || dec.Decode(&set) != nil || dec.Decode(new(any)) != io.EOF || len(set.Keys) < 1 || len(set.Keys) > 8 {
		return nil, errAccessConfig
	}
	v := &AccessVerifier{expected, make(map[string]*rsa.PublicKey)}
	seen := map[string]bool{}
	for _, k := range set.Keys {
		n := rawURL(k.N)
		if !accessID.MatchString(k.Kid) || v.keys[k.Kid] != nil || seen[k.N] || k.Kty != "RSA" || k.Alg != "RS256" || k.Use != "sig" || k.E != "AQAB" || len(n) < 256 || len(n) > 512 || n[0] < 128 || n[len(n)-1]&1 == 0 {
			return nil, errAccessConfig
		}
		seen[k.N] = true
		v.keys[k.Kid] = &rsa.PublicKey{N: new(big.Int).SetBytes(n), E: 65537}
	}
	return v, nil
}

// Require exact, unique names even though encoding/json matches struct fields case-insensitively.
func accessObject(part string, dest any, names ...string) bool {
	data := rawURL(part)
	if !utf8.Valid(data) {
		return false
	}
	d := json.NewDecoder(bytes.NewReader(data))
	if t, e := d.Token(); e != nil || t != json.Delim('{') {
		return false
	}
	missing := map[string]bool{}
	for _, name := range names {
		missing[name] = true
	}
	optional := len(names) == 8
	for d.More() {
		t, e := d.Token()
		name, ok := t.(string)
		if optional && name == "oath_attributes" {
			missing[name] = true
			optional = false
		}
		if e != nil || !ok || !missing[name] {
			return false
		}
		delete(missing, name)
		var val json.RawMessage
		if d.Decode(&val) != nil || string(val) == "null" {
			return false
		}
	}
	return len(missing) == 0 && json.Unmarshal(data, dest) == nil
}

// Verify checks a raw access token. Offline checks cannot detect revocation.
func (v *AccessVerifier) Verify(token string) (AccessClaims, bool) {
	var zero AccessClaims
	if len(token) > 3500 {
		return zero, false
	}
	p := strings.Split(token, ".")
	var h struct{ Alg, Typ, Kid string }
	if len(p) != 3 || !accessObject(p[0], &h, "alg", "typ", "kid") || h.Typ != "at+jwt" || h.Alg != "RS256" {
		return zero, false
	}
	key := v.keys[h.Kid]
	hash := sha256.Sum256([]byte(p[0] + "." + p[1]))
	if key == nil || rsa.VerifyPKCS1v15(key, crypto.SHA256, hash[:], rawURL(p[2])) != nil {
		return zero, false
	}
	var c AccessClaims
	now := time.Now().Unix()
	if !accessObject(p[1], &c, "iss", "aud", "client_id", "sub", "scope", "jti", "iat", "exp") ||
		c.Issuer != v.expected.Issuer || c.Audience != v.expected.Audience || c.ClientID != v.expected.ClientID ||
		(c.Attributes != nil && !strings.HasSuffix(c.Scope, " oath:attributes")) || c.Subject == "" || c.Scope == "" || c.ID == "" || c.IssuedAt < 0 || c.IssuedAt > now || c.ExpiresAt <= now || c.ExpiresAt-c.IssuedAt > 300 {
		return zero, false
	}
	return c, true
}
