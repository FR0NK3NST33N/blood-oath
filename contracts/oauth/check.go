package main

import (
	"context"
	"encoding/json"
	"fmt"
	oath "github.com/FR0NK3NST33N/blood-oath/clients/go"
	"os"
)

func check(ok bool) {
	if !ok {
		panic("OAuth contract failed")
	}
}
func main() {
	d := json.NewDecoder(os.Stdin)
	var options struct {
		oath.OAuthOptions
		Subject, Probe string
	}
	check(d.Decode(&options) == nil)
	if options.Probe != "" {
		var c *oath.OAuthClient
		for i := 0; i < 7; i++ {
			var token string
			if i < 4 {
				if i > 0 {
					check(d.Decode(&options) == nil)
				}
				var err error
				c, err = oath.NewOAuthClient(options.OAuthOptions)
				check(err == nil)
				token = options.Probe
			} else {
				check(d.Decode(&token) == nil)
			}
			if _, err := c.Verify(context.Background(), token); err == nil {
				fmt.Println("yes")
			} else {
				fmt.Println("no")
			}
		}
		return
	}
	c, err := oath.NewOAuthClient(options.OAuthOptions)
	check(err == nil)
	a, err := c.Authorize()
	check(err == nil)
	fmt.Println(a.URL)
	var reply struct {
		Callback string
		Invalid  []string
	}
	check(d.Decode(&reply) == nil)
	ctx := context.Background()
	for _, url := range reply.Invalid {
		_, err = a.Exchange(ctx, url)
		check(err != nil)
	}
	pair, err := a.Exchange(ctx, reply.Callback)
	check(err == nil)
	_, err = a.Exchange(ctx, reply.Callback)
	check(err != nil)
	p, err := c.Profile(ctx, pair.AccessToken)
	check(err == nil && p.Subject == options.Subject)
	if options.Audience != "" {
		v, err := c.Verify(ctx, pair.AccessToken)
		check(err == nil && v.Subject == options.Subject)
		if options.Attributes {
			for _, a := range []oath.Attributes{p.Attributes, v.Attributes} {
				check(len(a) == 3 && a["employee.team"] == "A" && a["employee.level"] == int64(3) && a["employee.active"] == true)
			}
		}
		_, err = c.Verify(ctx, pair.AccessToken+"x")
		check(err != nil)
	}
	next, err := c.Refresh(ctx, pair.RefreshToken)
	check(err == nil && next.RefreshToken != pair.RefreshToken)
	_, err = c.Profile(ctx, pair.AccessToken)
	check(err != nil)
	p, err = c.Profile(ctx, next.AccessToken)
	check(err == nil && p.Subject == options.Subject)
	check(c.Revoke(ctx, next.RefreshToken) == nil)
	_, err = c.Profile(ctx, next.AccessToken)
	check(err != nil)
	_, err = c.Refresh(ctx, next.RefreshToken)
	check(err != nil)
	if options.Audience != "" {
		v, err := c.Verify(ctx, next.AccessToken)
		check(err == nil && v.Subject == options.Subject)
	}
}
