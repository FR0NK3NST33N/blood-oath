# Storage

Start with SQLite for a single process. Choose PostgreSQL if several Oath processes need to share accounts. The [schema and transaction lock](../packages/oath/storage.blood), credential checks, session logic and audit records are shared. Use disposable accounts while Blood and its network and cryptographic libraries remain experimental.

## Standalone server

SQLite is the default. The `database` setting is a file path. Run one Oath process per SQLite file.

### Connect to PostgreSQL

1. Create a dedicated database and role with permission to create and update tables in its own schema.
2. Set `databaseDriver` to `postgres` and omit `database`, as in the [example](../apps/server/oath.postgres.example.json).
3. Supply `OATH_DATABASE_URL` through your environment manager. Keep credentials out of JSON and shell history.
4. Use the same search path, MFA key, policies and mail settings on every instance. Oath creates missing tables on startup.

**Switching drivers does not migrate data.** Keep the original database intact. Users, sessions and keys stay in that database.

After [installing Blood](../README.md#install-blood-for-native-development) and setting `OATH_DATABASE_URL`, run these commands from the repository root.

```sh
mkdir -p bin
blood build oathserver.main --release -o bin/oath
./bin/oath serve --config apps/server/oath.postgres.example.json
```

### Connection settings

```text
postgres://oath@db.example.org:5432/oath?sslmode=verify-full
```

For non-loopback hosts the standalone server requires `sslmode=verify-full` or `sslmode=require`. Only `127.0.0.1` and `localhost` permit an unencrypted local test connection.

The Compose service forwards the URL when present. For [Docker Compose](../apps/server/README.md#docker-compose), copy the container settings, remove `database`, and set `databaseDriver` to `postgres`. Within the container, `localhost` points to the Oath container itself.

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

- **SQLite** starts multi-step writes with an immediate transaction.
- **PostgreSQL** uses `READ COMMITTED` and locks `oath_events` in `SHARE ROW EXCLUSIVE` mode before reading credentials. Writers serialize across processes so event readers can’t skip an earlier ID that commits later. Regular reads continue.

Password hashing and provider exchanges happen outside the lock. Single-statement claims and counters use conditional SQL.

This coarse lock prioritizes consistent behavior over parallel write throughput. Keep transactions short. Avoid holding an outer application transaction while calling Oath. PostgreSQL identity values can have gaps after rollback. Consumers should use `events_after` instead of guessing the next ID.

## Testing

[Build the CLI](../apps/server/README.md#run-locally) and use Python 3 to check SQLite.

```sh SQLite
python3 apps/server/smoke.py
```

With Docker running, test PostgreSQL 16 in a disposable container. This uses a random credential and a loopback port, ignores your database URL and removes the container afterward.

```sh PostgreSQL
python3 -B apps/server/postgres.py
```

The [shared HTTP suite](../apps/server/smoke.py) exercises registration, rate limits, MFA, revocation, policy changes, verification, password recovery and server restarts. The native Blood library tests use SQLite.

<details>
<summary>What the two-process test checks</summary>

The [PostgreSQL suite](../apps/server/postgres.py) also starts two independent Oath processes against one empty database. They compete for registration, session revocation and a single recovery code. A database constraint then forces the session audit insert to fail. The test checks that the session and audit counts stay unchanged and retries the same challenge and code on the other process. It holds an earlier event open to check cursor ordering and restarts with the session timestamp table missing to check compatibility with older sessions.

</details>

These tests use local, unencrypted PostgreSQL 16 connections. They do not exercise remote TLS, connection failover or production load.
