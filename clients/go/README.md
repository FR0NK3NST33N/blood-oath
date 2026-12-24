# Blood Oath for Go

Use Go 1.22 or later. The [example module](../../examples/go-api/go.mod) uses a local replace directive while this SDK is unpublished. The client uses only the standard library. To use the source in another Go module, replace the path below with your local clone and run these commands in your module directory.

```sh
go mod edit -replace github.com/FR0NK3NST33N/blood-oath/clients/go=/path/to/blood-oath/clients/go
go get github.com/FR0NK3NST33N/blood-oath/clients/go@v0.0.0
```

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

## Try the example

[Start Oath](../../apps/server/README.md#run-locally) with Docker or Blood. In another terminal at the repository root, run

```sh
cd examples/go-api
OATH_ORIGIN=http://localhost:8787 OATH_ENDPOINT=http://127.0.0.1:8787 go run .
```

The [example](../../examples/go-api/main.go) listens on loopback port 8080. Try the [protected endpoint](../../contracts/v1/README.md#try-a-protected-endpoint) or run the [Go tests](../../CONTRIBUTING.md#go).
