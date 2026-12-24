# Blood Oath for Go

Use Go 1.22 or later. The [example module](../../examples/go-api/go.mod) uses a local replace directive while this SDK is unpublished. The client uses only the standard library.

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

Run `mise run verify-go` for tests or start `mise run serve` and run the following from the repository root in a second terminal.

```sh
cd examples/go-api
OATH_ORIGIN=http://localhost:8787 OATH_ENDPOINT=http://127.0.0.1:8787 go run .
```

The [example](../../examples/go-api/main.go) listens on loopback port 8080. See the [session contract](../../contracts/v1/README.md) for cookie handling and deployment assumptions.
