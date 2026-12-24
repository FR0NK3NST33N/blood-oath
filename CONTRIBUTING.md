# Contributing to Blood Oath

Run commands from the repository root in a POSIX shell. Use disposable accounts and keep credentials and local databases out of commits.

| Change | Start here |
| --- | --- |
| Guides or site | [Documentation](#documentation) with Node.js 24 and npm |
| Blood code | [Native setup](README.md#install-blood-for-native-development), then [workspace checks](README.md#verification) |
| Server or SDK | [Build the CLI](#standalone-server), then run the relevant [client checks](#client-checks) |

## Library and examples

Run `blood test --engine native` during development. Before submitting changes, run the [workspace checks](README.md#verification). Use the [playground](README.md#try-the-example-app) to try browser flows with simulated identities. The automated tests do not need live OAuth credentials.

## External library installation

Test the [published Git dependency](docs/embedded.md) with Python 3, Blood and Git on your path.

```sh
python3 scripts/check-embedded.py
```

The script builds a temporary project outside the workspace using the guide’s manifest, installation command, program and test. The check needs network access. Use `--ref` with a public full commit ID or tag to test a different revision. Uncommitted workspace changes are excluded.

## Standalone server

Build the native CLI before running the Python 3 smoke tests or any client integration suite. Rebuild after editing Blood code.

```sh
mkdir -p bin
blood build oathserver.main --release -o bin/oath
python3 apps/server/smoke.py
```

The [smoke suite](apps/server/smoke.py) starts temporary processes and checks account creation, restarts, session revocation and recovery. For PostgreSQL changes, run [the disposable Docker suite](docs/storage.md#testing) as well.

For browser changes, run the [hosted UI check](docs/hosted-ui.md#test-the-ui) or the [issuer check](docs/issuer.md#checks-and-limits).

## Client checks

Choose the stack you changed. The following commands use the CLI built above and launch their own test services. You can leave your development database alone. The Go, .NET and Rust checks need Python 3 for the shared [session contract harness](contracts/v1/check_client.py).

## Node.js

Use Node.js 22 or later with npm.

```sh
(cd clients/typescript && npm ci --ignore-scripts && npm test && npm run test:integration)
```

## Go

Use Go 1.22 or later.

```sh
(cd clients/go && go test ./... && go vet ./...)
(cd examples/go-api && go build -o ../../bin/oath-go .)
python3 -B contracts/v1/check_client.py bin/oath-go
```

## ASP.NET Core

Use the .NET 10 SDK.

```sh
dotnet build examples/aspnet-api -c Release -warnaserror
python3 -B contracts/v1/check_client.py dotnet examples/aspnet-api/bin/Release/net10.0/Example.dll
```

## Rust

Use Rust and Cargo with the checked-in lockfile.

```sh
cargo test --locked --workspace
cargo build --locked -p oath-example
python3 -B contracts/v1/check_client.py target/debug/oath-example
```

## Documentation

Edit the relevant guide or README. The [site generator](site/build.mjs) uses these sources directly. Build the site with Node.js 24 and npm.

```sh
(cd site && npm ci --ignore-scripts && npm run build)
```

Open `site/dist/index.html` in your browser. The build checks local links and heading references. Keep generated pages out of Git.

## Optional task shortcuts

If you already use [mise](https://mise.jdx.dev/), review [mise.toml](mise.toml) before running `mise trust` and `mise install`. Run `mise exec -- blood pkg fetch` once. Then use `mise run verify`, `mise run smoke-server` or `mise run verify-clients` to run the corresponding checks. You still need the prerequisites for each suite.
