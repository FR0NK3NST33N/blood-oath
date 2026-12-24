# Blood Oath for Go

Use Go 1.22 or later to protect a `net/http` handler. The client uses only the standard library.

## Try the example

[Start Oath](../../apps/server/README.md#run-locally) with Docker or Blood. Run the example from the repository root in a second terminal.

```sh
cd examples/go-api
OATH_ORIGIN=http://localhost:8787 OATH_ENDPOINT=http://127.0.0.1:8787 go run .
```

The [example](../../examples/go-api/main.go) listens on loopback port 8080. In a third terminal, check that an anonymous request returns `401`.

```sh
curl -i http://localhost:8080/me
```

Try the [protected endpoint](../../contracts/v1/README.md#try-a-protected-endpoint) or run the [Go tests](../../CONTRIBUTING.md#go).

## Add the local module

The [example module](../../examples/go-api/go.mod) uses a local replace directive while this SDK is unpublished. To use the source in another Go module, replace the path below with your local clone and run these commands in your module directory.

```sh
go mod edit -replace github.com/FR0NK3NST33N/blood-oath/clients/go=/path/to/blood-oath/clients/go
go get github.com/FR0NK3NST33N/blood-oath/clients/go@v0.0.0
```

## Protect a handler

Import `github.com/FR0NK3NST33N/blood-oath/clients/go` as `oath`.

```go
client, err := oath.NewClient(oath.Config{
    Origin: "https://app.example.org",
    Endpoint: "http://127.0.0.1:8787",
})
if err != nil {
    log.Fatal(err)
}
mux.Handle("GET /me", client.RequireSession(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
    session, _ := oath.FromContext(r.Context())
    fmt.Fprintln(w, session.User.ID)
})))
```

Reuse the client. For optional authentication, call `client.GetSession(r)`. A nil session with no error means anonymous. Treat `oath.ErrUnavailable` as a service failure. Middleware returns 401 or 503 respectively. The client honors request cancellation and applies a three-second deadline by default. Set `Config.Timeout` to override it.

## Verify JWT access tokens offline

For a [JWT client](../../docs/issuer.md#choose-an-access-token-strategy), load the public JSON from the trusted issuer's `/oauth/jwks`. Keep the issuer, API audience and client ID in application configuration. Build one verifier at startup and replace it on [key rotation](../../docs/openid-provider.md#rotate-keys). The SDK makes no network requests during verification.

Pass the raw token from a single Bearer header. Reject missing or ambiguous credentials. This example checks the `profile` scope and returns a user ID for the configured issuer.

```go
import (
    "slices"
    "strings"

    oath "github.com/FR0NK3NST33N/blood-oath/clients/go"
)

func build(jwks []byte) (*oath.AccessVerifier, error) {
    return oath.NewAccessVerifier(jwks, oath.AccessRequirements{
        Issuer:   "https://auth.example.org",
        Audience: "https://api.example.org",
        ClientID: "notes",
    })
}

func subject(verifier *oath.AccessVerifier, token string) (string, bool) {
    claims, ok := verifier.Verify(token)
    if !ok || !slices.Contains(strings.Split(claims.Scope, " "), "profile") {
        return "", false
    }
    return claims.Subject, true
}
```

Reject failed verification. Enforce business permissions separately. These helpers accept Blood Oath RS256 access tokens only. Existing session middleware continues to check cookies online. For immediate revocation or current custom attributes, use a [live lookup](../../docs/issuer.md#read-the-profile). Offline tokens can remain valid for up to five minutes after sign-out.

Run `mise run verify-access` from the repository root for the shared issuer and offline SDK checks.

## OAuth client

Use one [OAuth client](../../docs/issuer.md#oauth-client-sdks) per registration. Omit `Audience` for opaque tokens.

```go
client, err := oath.NewOAuthClient(oath.OAuthOptions{
    Issuer: "https://auth.example.org", ClientID: "notes",
    RedirectURI: "https://notes.example.org/cb", Audience: "https://api.example.org",
})
if err != nil { return err }
pending, err := client.Authorize()
if err != nil { return err }
// Keep pending in the initiating browser's server-side session. Redirect to pending.URL.
// On callback, remove pending from that session and exchange once.
pair, err := pending.Exchange(ctx, callbackURL)
if err != nil { return err }
profile, err := client.Profile(ctx, pair.AccessToken)
if err != nil { return err }
```

Use `profile.Subject` with the issuer for identity. For JWTs, `client.Verify(ctx, pair.AccessToken)` caches discovered keys. Check every error. Serialize calls to `client.Refresh(ctx, pair.RefreshToken)`, save both new tokens together and call `client.Revoke(ctx, current.RefreshToken)` to end the grant.

## Protect a bearer route

Use the offline verifier to authenticate one Authorization header. The middleware ignores cookies and returns 401 on failure. Keep permission checks in the handler.

```go
mux.Handle("GET /me", verifier.RequireAccess(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
    claims, ok := oath.AccessFromContext(r.Context())
    if !ok || !slices.Contains(strings.Split(claims.Scope, " "), "profile") {
        w.WriteHeader(http.StatusForbidden)
        return
    }
    w.Header().Set("Content-Type", "application/json")
    json.NewEncoder(w).Encode(map[string]string{"id": claims.Subject})
})))
```
