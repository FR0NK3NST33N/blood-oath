package main

import (
	"encoding/json"
	oath "github.com/FR0NK3NST33N/blood-oath/clients/go"
	"net/http"
	"net/http/httptest"
	"os"
)

func main() {
	var suite struct {
		Issuer, Audience, Client string
		InvalidKeys              []string
		Cases                    []struct{ Name, Keys, Token, Subject string }
	}
	if err := json.NewDecoder(os.Stdin).Decode(&suite); err != nil {
		panic(err)
	}
	expected := oath.AccessRequirements{Issuer: suite.Issuer, Audience: suite.Audience, ClientID: suite.Client}
	for _, keys := range suite.InvalidKeys {
		if _, err := oath.NewAccessVerifier([]byte(keys), expected); err == nil {
			panic("invalid JWKS accepted")
		}
	}
	for _, test := range suite.Cases {
		v, err := oath.NewAccessVerifier([]byte(test.Keys), expected)
		if err != nil {
			panic(err)
		}
		c, ok := v.Verify(test.Token)
		if ok != (test.Subject != "") || c.Subject != test.Subject || (ok && c.Scope != "openid profile") {
			panic(test.Name)
		}
	}
	first := suite.Cases[0]
	v, err := oath.NewAccessVerifier([]byte(first.Keys), expected)
	if err != nil {
		panic(err)
	}
	h := v.RequireAccess(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		c, ok := oath.AccessFromContext(r.Context())
		if !ok || c.Subject != first.Subject {
			panic("missing identity")
		}
		w.WriteHeader(200)
	}))
	bearer := "Bearer " + first.Token
	for i, values := range [][]string{{bearer}, {}, {bearer, bearer}, {"Basic " + first.Token}, {bearer + "x"}} {
		r := httptest.NewRequest("GET", "/", nil)
		r.Header["Authorization"] = values
		w := httptest.NewRecorder()
		h.ServeHTTP(w, r)
		if w.Header().Get("Cache-Control") != "no-store" || (i == 0 && w.Code != 200) || (i != 0 && (w.Code != 401 || w.Header().Get("WWW-Authenticate") != "Bearer")) {
			panic("bearer middleware")
		}
	}
}
