# Storage

Oath calls Blood’s `sql.Db` capability. Choose a driver when providing that capability. The [schema and transaction lock](../packages/oath/storage.blood), credential checks, session logic and audit records are shared. Use disposable accounts while Blood and its network and cryptographic libraries remain experimental.

## Standalone server

SQLite is the default. The `database` setting is a file path. Run one Oath process per SQLite file.

For PostgreSQL use [the PostgreSQL configuration](../apps/server/oath.postgres.example.json). Set `databaseDriver` to `postgres`, omit the SQLite `database` path and supply `OATH_DATABASE_URL` through the process environment. Neither the server configuration nor the command line needs a password. Use a dedicated database and role that can create and update the Oath tables in its own schema. The server creates missing tables on startup. Keep all instances on the same search path, MFA key, policies and mail settings.

```sh
mise run build-server
./bin/oath serve --config apps/server/oath.postgres.example.json
```

Use a PostgreSQL URL such as `postgres://oath@db.example.org:5432/oath?sslmode=verify-full`. Supply real credentials through your environment manager. For non-loopback hosts the standalone server requires `sslmode=verify-full` or `sslmode=require`. Only `127.0.0.1` and `localhost` permit an unencrypted local test connection. The Compose service forwards the URL when present. Mount a matching configuration with the correct container listener and public origin.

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

Run `mise run smoke-server` for SQLite and `mise run verify-postgres` for PostgreSQL 16. The latter requires Docker and Python 3. It starts a temporary container with a random credential and a loopback port, runs the same compiled-server tests, and removes the container. It never uses your configured database URL.
