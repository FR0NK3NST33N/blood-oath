# Private projects API

After [installing Blood](../../README.md#install-blood-for-native-development), run `blood run projects.main` from the workspace root. The server listens on IPv4 loopback at `http://localhost:14318`. It uses temporary SQLite, so restarting clears users and projects. Use a separate cookie jar from the OAuth demo because localhost cookies are shared across ports.

## Try it

In a second shell, run this example with curl. Registration signs you in and writes the session cookie into a temporary file. Use a fresh address on subsequent runs.

```sh
base=http://localhost:14318
jar=$(mktemp)
curl -fsS -c "$jar" -H "Origin: $base" -H 'Content-Type: application/json' \
  -d '{"name":"Ada","email":"ada@example.org","password":"example passphrase"}' \
  "$base/api/auth/sign-up/email"

curl -fsS -b "$jar" -H "Origin: $base" -H 'Content-Type: application/json' \
  -d '{"name":"Bridge"}' "$base/api/projects"

curl -fsS -b "$jar" "$base/api/projects"

curl -fsS -b "$jar" -H "Origin: $base" -X POST "$base/api/auth/sign-out"
rm "$jar"
```

The create response includes an ID. Before signing out, use it with `curl -fsS -b "$jar" "$base/api/projects/ID"`, replacing `ID` with the returned value. A missing project and another user's project both return 404. The protected routes return 401 without an active session and 503 if session lookup fails.

## How it fits together

[main.blood](main.blood) registers Oath and three application routes on one router. The API validates the host and dispatches matched authentication requests to `oath.handle`. Project requests go through `oath.authenticate` and a request-scoped `oath.Authenticated` layer.

The project handler declares `needs { oath.CurrentUser, sql.Db, std.sys.Random }`. Each insert takes the owner from `oath.CurrentUser.id()`. Both reads filter by that owner in SQL. The application owns the projects table and never reads Oath's session tables. This example allows unverified users to own projects. A service requiring verified mail can check `oath.email_verified(oath.CurrentUser.session().user)` before granting access.

Run `blood test --engine native examples/blood-api/api_tests.blood` to exercise the [HTTP tests](api_tests.blood) without opening a socket.
