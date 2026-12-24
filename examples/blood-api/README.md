# Private projects API

Run a private project list on localhost. After [installing Blood](../../README.md#install-blood-for-native-development), start the example from the workspace root. Restarting clears all users and projects.

```sh Server
blood run projects.main
```

## Try it

In a second terminal, register with a fresh address. Keep using this shell for the next steps. The temporary cookie jar isolates this example from other localhost ports.

```sh Create an account
base=http://localhost:14318
jar=$(mktemp)
curl -fsS -c "$jar" -H "Origin: $base" -H 'Content-Type: application/json' \
  -d '{"name":"Ada","email":"ada@example.org","password":"example passphrase"}' \
  "$base/api/auth/sign-up/email"
```

## Create and read a project

The first request returns a project ID. The list should include **Bridge**.

```sh
curl -fsS -b "$jar" -H "Origin: $base" -H 'Content-Type: application/json' \
  -d '{"name":"Bridge"}' "$base/api/projects"

curl -fsS -b "$jar" "$base/api/projects"
```

Use the returned ID in `GET /api/projects/{id}`. Both missing projects and projects owned by someone else return `404`. For a [user or service identity](../../docs/subjects.md), try `GET /api/whoami`.

## Check revocation

Sign out and replay the saved cookie. Expect `401`. A session lookup failure returns `503`.

```sh
curl -fsS -b "$jar" -H "Origin: $base" -X POST "$base/api/auth/sign-out"
curl -i -b "$jar" "$base/api/projects"
rm "$jar"
```

## How it fits together

[main.blood](main.blood) registers Oath and three application routes on one router. The API validates the host and dispatches matched authentication requests to `oath.handle`. Project requests go through `oath.authenticate` and a request-scoped `oath.Authenticated` layer.

The project handler declares `needs { oath.CurrentUser, sql.Db, std.sys.Random }`. Each insert takes the owner from `oath.CurrentUser.id()`. Both reads filter by that owner in SQL. The application owns the projects table and never reads Oath's session tables. This example allows unverified users to own projects. A service requiring verified mail can check `oath.email_verified(oath.CurrentUser.session().user)` before granting access.

Run the [HTTP tests](api_tests.blood) without opening a socket.

```sh
blood test --engine native examples/blood-api/api_tests.blood
```
