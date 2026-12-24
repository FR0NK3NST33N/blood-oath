// Package oath authenticates HTTP requests using Blood Oath's v1 session endpoint.
package oath

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"mime"
	"net/http"
	"net/url"
	"regexp"
	"strings"
	"time"
	"unicode"
	"unicode/utf8"
)

type User struct {
	ID    string `json:"id"`
	Email string `json:"email"`
	Name  string `json:"name"`
}
type Session struct {
	User      User  `json:"user"`
	ExpiresAt int64 `json:"expires_at"` // UTC Unix seconds
}
type Config struct {
	Origin   string        // Public origin configured in Oath.
	Endpoint string        // Optional trusted direct connection origin.
	Timeout  time.Duration // Zero selects three seconds.
}
type Client struct {
	host, endpoint string
	http           *http.Client
}

var (
	ErrUnavailable = errors.New("session validation unavailable")
	tokenPattern   = regexp.MustCompile("^__Host-oath=[a-f0-9]{64}$")
	idPattern      = regexp.MustCompile("^[a-f0-9]{32}$")
)

func origin(value string, direct bool) (*url.URL, error) {
	u, err := url.Parse(value)
	if err == nil && u.Hostname() != "" && value == u.Scheme+"://"+u.Host && !strings.HasSuffix(u.Host, ":") {
		local := u.Hostname() == "localhost" || direct && (u.Hostname() == "127.0.0.1" || u.Hostname() == "::1")
		if u.Scheme == "https" || local && u.Scheme == "http" {
			return u, nil
		}
	}
	return nil, errors.New("expected HTTPS or local origin without a path")
}

// NewClient creates a reusable client with no session cache or cookie jar.
func NewClient(config Config) (*Client, error) {
	public, err := origin(config.Origin, false)
	if err != nil {
		return nil, err
	}
	if config.Endpoint == "" {
		config.Endpoint = config.Origin
	}
	if _, err = origin(config.Endpoint, true); err != nil {
		return nil, err
	}
	if config.Timeout < 0 {
		return nil, errors.New("negative timeout")
	}
	if config.Timeout == 0 {
		config.Timeout = 3 * time.Second
	}
	return &Client{public.Host, config.Endpoint + "/api/auth/get-session", &http.Client{
		Timeout: config.Timeout, CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse },
	}}, nil
}

func sessionCookie(headers []string) string {
	var result string
	for _, line := range headers {
		for _, field := range strings.Split(line, ";") {
			field = strings.TrimSpace(field)
			key, _, _ := strings.Cut(field, "=")
			if strings.TrimSpace(key) != "__Host-oath" {
				continue
			}
			if result != "" || !tokenPattern.MatchString(field) {
				return ""
			}
			result = field
		}
	}
	return result
}

// GetSession returns (nil, nil) for anonymous requests and ErrUnavailable on failure.
func (c *Client) GetSession(r *http.Request) (*Session, error) {
	cookie := sessionCookie(r.Header.Values("Cookie"))
	if cookie == "" {
		return nil, nil
	}
	req, err := http.NewRequestWithContext(r.Context(), http.MethodGet, c.endpoint, nil)
	if err != nil {
		return nil, ErrUnavailable
	}
	req.Host = c.host
	req.Header.Set("Cookie", cookie)
	req.Header.Set("Accept", "application/json")
	req.Header.Set("Cache-Control", "no-store")
	res, err := c.http.Do(req)
	if err != nil {
		return nil, ErrUnavailable
	}
	defer res.Body.Close()
	typ, _, err := mime.ParseMediaType(res.Header.Get("Content-Type"))
	if res.StatusCode != 200 || err != nil || typ != "application/json" {
		return nil, ErrUnavailable
	}
	body, err := io.ReadAll(io.LimitReader(res.Body, 16385))
	if err != nil || len(body) > 16384 || !utf8.Valid(body) {
		return nil, ErrUnavailable
	}
	return decode(body)
}

func decode(body []byte) (*Session, error) {
	// Map lookups keep JSON field names case-sensitive, including future fields.
	var obj map[string]json.RawMessage
	if json.Unmarshal(body, &obj) != nil {
		return nil, ErrUnavailable
	}
	if obj == nil {
		return nil, nil
	}
	var fields map[string]json.RawMessage
	var s Session
	if json.Unmarshal(obj["user"], &fields) != nil || json.Unmarshal(obj["expires_at"], &s.ExpiresAt) != nil {
		return nil, ErrUnavailable
	}
	if json.Unmarshal(fields["id"], &s.User.ID) != nil || json.Unmarshal(fields["email"], &s.User.Email) != nil || json.Unmarshal(fields["name"], &s.User.Name) != nil {
		return nil, ErrUnavailable
	}
	email := s.User.Email
	left, right, ok := strings.Cut(email, "@")
	if !idPattern.MatchString(s.User.ID) || strings.TrimSpace(s.User.Name) == "" || utf8.RuneCountInString(s.User.Name) > 128 ||
		!ok || left == "" || right == "" || strings.Contains(right, "@") || strings.IndexFunc(email, unicode.IsSpace) >= 0 || utf8.RuneCountInString(email) > 254 ||
		s.ExpiresAt <= 0 || s.ExpiresAt > 9007199254740991 {
		return nil, ErrUnavailable
	}
	if s.ExpiresAt <= time.Now().Unix() {
		return nil, nil
	}
	return &s, nil
}

type sessionKey struct{}

// FromContext returns the session installed by RequireSession.
func FromContext(ctx context.Context) (Session, bool) {
	s, ok := ctx.Value(sessionKey{}).(Session)
	return s, ok
}

// RequireSession passes authenticated requests to next with a request-scoped session.
func (c *Client) RequireSession(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Cache-Control", "no-store")
		s, err := c.GetSession(r)
		if err != nil {
			w.WriteHeader(http.StatusServiceUnavailable)
			return
		}
		if s == nil {
			w.WriteHeader(http.StatusUnauthorized)
			return
		}
		next.ServeHTTP(w, r.WithContext(context.WithValue(r.Context(), sessionKey{}, *s)))
	})
}
