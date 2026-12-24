package oath

import (
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

func TestConfiguration(t *testing.T) {
	for _, origin := range []string{"", "http://example.org", "https://app.example/", "https://a:b@host", "http://127.0.0.1", "https://app.example?x=1"} {
		if _, err := NewClient(Config{Origin: origin}); err == nil {
			t.Errorf("accepted %q", origin)
		}
	}
	if _, err := NewClient(Config{Origin: "https://app.example", Endpoint: "http://auth:8787"}); err == nil {
		t.Error("accepted remote plaintext")
	}
}

func TestDuplicateHeadersAndCancellation(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		<-r.Context().Done()
	}))
	defer server.Close()
	c, err := NewClient(Config{Origin: "https://app.example", Endpoint: server.URL, Timeout: 100 * time.Millisecond})
	if err != nil {
		t.Fatal(err)
	}
	r := httptest.NewRequest("GET", "/", nil)
	cookie := "__Host-oath=" + strings.Repeat("a", 64)
	r.Header.Add("Cookie", cookie)
	r.Header.Add("Cookie", cookie)
	if s, err := c.GetSession(r); s != nil || err != nil {
		t.Fatal("ambiguous cookie accepted")
	}
	r.Header.Set("Cookie", cookie)
	if s, err := c.GetSession(r); s != nil || err != ErrUnavailable {
		t.Fatal("timeout should fail closed")
	}
	if _, ok := FromContext(r.Context()); ok {
		t.Fatal("unexpected session")
	}
}
