package main

import (
	"encoding/json"
	oath "github.com/FR0NK3NST33N/blood-oath/clients/go"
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
}
