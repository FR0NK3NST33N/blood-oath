# Storage

Start with SQLite for a single process. Choose PostgreSQL if several Oath processes need to share accounts. The [schema and transaction lock](../packages/oath/storage.blood), credential checks, session logic and audit records are shared. Use disposable accounts while Blood and its network and cryptographic libraries remain experimental.

## Standalone server

SQLite is the default. The `database` setting is a file path. Run one Oath process per SQLite file.

For PostgreSQL, start with the [example configuration](../apps/server/oath.postgres.example.json). Set `databaseDriver` to `postgres`, omit the SQLite `database` path and supply `OATH_DATABASE_URL` through the process environment. Neither the server configuration nor the command line needs a password. Use a dedicated database and role that can create and update the Oath tables in its own schema. The server creates missing tables on startup. Keep all instances on the same search path, MFA key, policies and mail settings.

After [installing Blood](../README.md#install-blood-for-native-development) and setting `OATH_DATABASE_URL`, run these commands from the repository root.

```sh
mkdir -p bin
blood build oathserver.main --release -o bin/oath
./bin/oath serve --config apps/server/oath.postgres.example.json
```

Use a PostgreSQL URL such as `postgres://oath@db.example.org:5432/oath?sslmode=verify-full`. Supply real credentials through your environment manager. For non-loopback hosts the standalone server requires `sslmode=verify-full` or `sslmode=require`. Only `127.0.0.1` and `localhost` permit an unencrypted local test connection. The Compose service forwards the URL when present. For [Docker Compose](../apps/server/README.md#docker-compose), copy the container settings, remove `database`, and set `databaseDriver` to `postgres`. Within the container, `localhost` points to the Oath container itself.

Switching drivers selects a different database. It does not transfer an existing SQLite file or its users, sessions or keys. Keep the original database intact. A cross-engine data importer is outside this integration.

## Embedded Blood applications

Use the same `oath.install()` at startup for either driver. Add the driver to the consuming application's dependencies. [The server package](../apps/server/package.blood) shows the pinned capabilities. Embedded apps own connection configuration, including TLS policy.

```blood
provide { std.sys.Host } {
    let pool = sql.pg.Pool.open_url(url)?
    defer pool.close()
    provide { sql.pg.Pooled(pool) } {
        oath.install()?
        // Serve application requests with sql.Db in scope.
    }
}
```

## Transaction boundaries

SQLite begins multi-step writes with an immediate transaction. PostgreSQL starts them at READ COMMITTED. Before reading credentials inside a write transaction, Oath takes a SHARE ROW EXCLUSIVE lock on `oath_events`. This serializes these writes across Oath processes and prevents an event reader from skipping a lower ID that commits later. Regular reads can continue. Password hashing and provider exchanges stay outside the lock. Standalone single-statement claims and counters use conditional SQL.

This coarse lock prioritizes consistent behavior over parallel write throughput. Keep transactions short. Avoid holding an outer application transaction while calling Oath. PostgreSQL identity values can have gaps after rollback. Consumers should use `events_after` instead of guessing the next ID.

## Testing

After [building the CLI](../apps/server/README.md#run-locally), run `python3 apps/server/smoke.py` for SQLite and `python3 -B apps/server/postgres.py` for PostgreSQL 16. The latter requires Docker and Python 3. It starts a temporary container with a random credential and a loopback port, runs the same compiled-server tests, and removes the container. It never uses your configured database URL.

The [shared HTTP suite](../apps/server/smoke.py) exercises registration, rate limits, MFA, revocation, policy changes, verification, password recovery and server restarts. The native Blood library tests use SQLite.

The [PostgreSQL suite](../apps/server/postgres.py) also starts two independent Oath processes against one empty database. They compete for registration, session revocation and a single recovery code. A database constraint then forces the session audit insert to fail. The test checks that the session and audit counts stay unchanged and retries the same challenge and code on the other process. It holds an earlier event open to check cursor ordering and restarts with the session timestamp table missing to check compatibility with older sessions.

These tests use local, unencrypted PostgreSQL 16 connections. They do not exercise remote TLS, connection failover or production load.
