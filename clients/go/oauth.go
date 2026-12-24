package oath

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"encoding/json"
	"errors"
	"io"
	"mime"
	"net/http"
	"net/url"
	"regexp"
	"strings"
	"sync"
	"sync/atomic"
	"time"
)

type OAuthOptions struct {
	Issuer, ClientID, RedirectURI, Audience string
	Attributes                              bool
}

func (o OAuthOptions) scope() string {
	if o.Attributes {
		return "profile oath:attributes"
	}
	return "profile"
}

type OAuthClient struct {
	config         OAuthOptions
	http           *http.Client
	mu             sync.Mutex
	keys           *AccessVerifier
	expires, retry time.Time
}
type Authorization struct {
	URL             string
	client          *OAuthClient
	state, verifier string
	until           time.Time
	used            atomic.Bool
}
type Tokens struct {
	AccessToken  string `json:"access_token"`
	RefreshToken string `json:"refresh_token"`
	TokenType    string `json:"token_type"`
	ExpiresIn    int    `json:"expires_in"`
	Scope        string `json:"scope"`
}
type Profile struct {
	Attributes Attributes `json:"oath_attributes"`
	Issuer     string     `json:"iss"`
	ClientID   string     `json:"client_id"`
	Subject    string     `json:"sub"`
	Name       string     `json:"name"`
}

var ErrOAuth = errors.New("Blood Oath OAuth request failed")
var refreshPattern = regexp.MustCompile(`^oath_rt_[a-f0-9]{64}$`)
var opaquePattern = regexp.MustCompile(`^oath_at_[a-f0-9]{64}$`)
var jwtPattern = regexp.MustCompile(`^[a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+$`)
var codePattern = regexp.MustCompile(`^[a-f0-9]{64}$`)

func NewOAuthClient(o OAuthOptions) (*OAuthClient, error) {
	if _, err := origin(o.Issuer, false); err != nil {
		return nil, err
	}
	if o.Audience != "" {
		if _, err := origin(o.Audience, false); err != nil {
			return nil, err
		}
	}
	u, err := url.Parse(o.RedirectURI)
	if err != nil || !accessID.MatchString(o.ClientID) || u.User != nil || u.Path == "" || strings.ContainsAny(o.RedirectURI, "?#\\") {
		return nil, ErrOAuth
	}
	if _, err = origin(u.Scheme+"://"+u.Host, false); err != nil {
		return nil, err
	}
	return &OAuthClient{config: o, http: &http.Client{Timeout: 3 * time.Second, Transport: &http.Transport{}, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }}}, nil
}

func (c *OAuthClient) Authorize() (*Authorization, error) {
	var r [64]byte
	if _, err := rand.Read(r[:]); err != nil {
		return nil, err
	}
	a := &Authorization{client: c, state: hex.EncodeToString(r[:32]), verifier: hex.EncodeToString(r[32:]), until: time.Now().Add(10 * time.Minute)}
	hash := sha256.Sum256([]byte(a.verifier))
	q := url.Values{"client_id": {c.config.ClientID}, "redirect_uri": {c.config.RedirectURI}, "state": {a.state}, "scope": {c.config.scope()}, "response_type": {"code"}, "code_challenge_method": {"S256"}, "code_challenge": {base64.RawURLEncoding.EncodeToString(hash[:])}}
	a.URL = c.config.Issuer + "/oauth/authorize?" + q.Encode()
	return a, nil
}

func (a *Authorization) Exchange(ctx context.Context, callback string) (Tokens, error) {
	c := a.client
	if c == nil || !time.Now().Before(a.until) || strings.Contains(callback, "#") {
		return Tokens{}, ErrOAuth
	}
	query, ok := strings.CutPrefix(callback, c.config.RedirectURI+"?")
	q, err := url.ParseQuery(query)
	if !ok || err != nil || len(q) != 3 || len(q["state"]) != 1 || len(q["iss"]) != 1 || len(q["code"]) != 1 ||
		q.Get("state") != a.state || q.Get("iss") != c.config.Issuer || !codePattern.MatchString(q.Get("code")) || a.used.Swap(true) {
		return Tokens{}, ErrOAuth
	}
	return c.tokens(ctx, url.Values{"grant_type": {"authorization_code"}, "code": {q.Get("code")}, "redirect_uri": {c.config.RedirectURI}, "code_verifier": {a.verifier}})
}

func (c *OAuthClient) request(ctx context.Context, path string, form url.Values, token string, out any) error {
	method := http.MethodGet
	var body io.Reader
	if form != nil {
		method = http.MethodPost
		form.Set("client_id", c.config.ClientID)
		body = strings.NewReader(form.Encode())
	}
	req, err := http.NewRequestWithContext(ctx, method, c.config.Issuer+path, body)
	if err != nil {
		return ErrOAuth
	}
	req.Header.Set("Cache-Control", "no-store")
	if form != nil {
		req.Header.Set("Content-Type", "application/x-www-form-urlencoded")
	}
	if token != "" {
		req.Header.Set("Authorization", "Bearer "+token)
	}
	res, err := c.http.Do(req)
	if err != nil {
		return ErrOAuth
	}
	defer res.Body.Close()
	if res.StatusCode != 200 {
		return ErrOAuth
	}
	if out == nil {
		return nil
	}
	media, _, err := mime.ParseMediaType(res.Header.Get("Content-Type"))
	if err != nil || media != "application/json" {
		return ErrOAuth
	}
	data, err := io.ReadAll(io.LimitReader(res.Body, 65537))
	if err != nil || len(data) > 65536 || json.Unmarshal(data, out) != nil {
		return ErrOAuth
	}
	return nil
}

func (c *OAuthClient) access(token string) bool {
	if len(token) > 3500 {
		return false
	}
	if c.config.Audience != "" {
		return jwtPattern.MatchString(token)
	}
	return opaquePattern.MatchString(token)
}

func (c *OAuthClient) tokens(ctx context.Context, form url.Values) (Tokens, error) {
	var t Tokens
	if c.request(ctx, "/oauth/token", form, "", &t) != nil || !c.access(t.AccessToken) || !refreshPattern.MatchString(t.RefreshToken) ||
		t.TokenType != "Bearer" || t.Scope != c.config.scope() || t.ExpiresIn < 1 || t.ExpiresIn > 300 {
		return Tokens{}, ErrOAuth
	}
	return t, nil
}

func (c *OAuthClient) Refresh(ctx context.Context, token string) (Tokens, error) {
	if !refreshPattern.MatchString(token) {
		return Tokens{}, ErrOAuth
	}
	return c.tokens(ctx, url.Values{"grant_type": {"refresh_token"}, "refresh_token": {token}})
}

func (c *OAuthClient) Revoke(ctx context.Context, token string) error {
	if !refreshPattern.MatchString(token) && !c.access(token) {
		return ErrOAuth
	}
	return c.request(ctx, "/oauth/revoke", url.Values{"token": {token}}, "", nil)
}

func (c *OAuthClient) Profile(ctx context.Context, token string) (Profile, error) {
	var p Profile
	if !c.access(token) || c.request(ctx, "/oauth/profile", nil, token, &p) != nil || p.Issuer != c.config.Issuer || p.ClientID != c.config.ClientID || (c.config.Attributes && p.Attributes == nil) || p.Subject == "" || p.Name == "" {
		return Profile{}, ErrOAuth
	}
	return p, nil
}

func (c *OAuthClient) Verify(ctx context.Context, token string) (AccessClaims, error) {
	if c.config.Audience == "" || !c.access(token) {
		return AccessClaims{}, ErrOAuth
	}
	c.mu.Lock()
	now := time.Now()
	keys := c.keys
	if keys != nil && now.Before(c.expires) {
		c.mu.Unlock()
		if claims, ok := keys.Verify(token); ok {
			return claims, nil
		}
		c.mu.Lock()
	}
	defer c.mu.Unlock()
	if keys == c.keys {
		if now.Before(c.retry) {
			return AccessClaims{}, ErrOAuth
		}
		c.retry = now.Add(5 * time.Second)
		var doc struct {
			Issuer string
			URI    string `json:"jwks_uri"`
		}
		var raw json.RawMessage
		o := c.config
		if c.request(ctx, "/.well-known/openid-configuration", nil, "", &doc) != nil || doc.Issuer != o.Issuer ||
			doc.URI != o.Issuer+"/oauth/jwks" || c.request(ctx, "/oauth/jwks", nil, "", &raw) != nil {
			return AccessClaims{}, ErrOAuth
		}
		next, err := NewAccessVerifier(raw, AccessRequirements{o.Issuer, o.Audience, o.ClientID})
		if err != nil {
			return AccessClaims{}, ErrOAuth
		}
		c.keys = next
		c.expires = time.Now().Add(time.Minute)
	}
	claims, ok := c.keys.Verify(token)
	if !ok {
		return AccessClaims{}, ErrOAuth
	}
	return claims, nil
}
