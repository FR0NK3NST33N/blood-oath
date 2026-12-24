# Storage

Start with SQLite for a single process. Choose PostgreSQL if several Oath processes need to share accounts. The [schema and transaction lock](../packages/oath/storage.blood), credential checks, session logic and audit records are shared. Use disposable accounts while Blood and its network and cryptographic libraries remain experimental.

## Standalone server

SQLite is the default. The `database` setting is a file path. Run one Oath process per SQLite file.

### Connect to PostgreSQL

1. Create a dedicated database and role with permission to create and update tables in its own schema.
2. Set `databaseDriver` to `postgres` and omit `database`, as in the [example](../apps/server/oath.postgres.example.json).
3. Supply `OATH_DATABASE_URL` through your environment manager. Keep credentials out of JSON and shell history.
4. Use the same search path, MFA key, policies and mail settings on every instance. Oath applies pending migrations on startup.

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

## Schema migrations

The server, service and API key commands call `oath.install()` before using the database. Embedded applications call it at startup with their own `sql.Db`. To check the history from Blood without installing, call `oath.migration_status()?`. For an explicit plugin selection, pass the same `config.plugins` to both calls and mount that configuration.

Use the same working directory, configuration and database environment as the server. Omit `--config` for the default `./oath.db`. For PostgreSQL, set `OATH_DATABASE_URL` and pass the PostgreSQL configuration. Neither command starts an HTTP listener.

```sh
./bin/oath migrate --status --config oath.json
```

The output is JSON, for example `{"current":1,"latest":2,"state":"pending"}`. Status skips schema and data changes. A missing SQLite file stays absent. Existing files use the normal SQLite connection, which can enable WAL and create sidecar files. Status requires normal database access.

| State | Meaning and action |
| --- | --- |
| `pending` | Back up the database and check the target before applying. Version 0 covers both new databases and installations from before migration tracking. |
| `current` | All recorded versions, names and checksums match this binary. |
| `newer` | The database has a higher version. Use the matching or a newer compatible binary. |
| `mismatch` | History has a gap or an unexpected name or checksum. Investigate the build and database before retrying. |

The last two states return a nonzero exit code and block installation and startup. Do not delete history or change checksums to bypass the check. Binaries released before version tracking cannot enforce this guard. Stop older processes before upgrading.

After rehearsing the upgrade on a restored copy, apply it explicitly or let the new server apply it on startup.

```sh
./bin/oath migrate --config oath.json
./bin/oath migrate --status --config oath.json
```

### Plugin migrations

On a new database, [selecting no machine plugins](configuration.md#select-plugins) skips service accounts, service sessions and API key tables. The `services` plugin owns the first two tables and `apiKeys` owns the third. They share a separate `oath_plugin_migrations` ledger keyed by plugin ID and version. The installer resolves dependencies and commits plugin migrations inside the core transaction. A failed key migration also rolls back any service tables created in that attempt.

The `current` and `latest` numbers describe core versions. Even when those match, `state` can be `pending` for an enabled plugin. Existing installations keep their original version 1 checksum. Their next install adopts the machine tables with conditional creation and records the selected plugin versions. Disabling a plugin preserves its data and history. Unknown plugins, a newer recorded version or a mismatched checksum block startup even when that plugin is disabled.

The first core migration adopts the existing account, session and reset queue tables. The second adds issuer grants, refresh tokens and OpenID data. Both use conditional creation to preserve legacy records. The `oath_schema_migrations` table belongs to Oath, separate from the application's history. SQLite takes an immediate write transaction. PostgreSQL takes a transaction-scoped advisory lock before reading history. All pending steps and their records commit together. A failed step rolls back that attempt. Correct the cause and retry.

Status checks recorded history. It does not detect manual changes to every table, index or constraint. For development, append new numbered steps in [storage.blood](../packages/oath/storage.blood). Keep earlier statements unchanged, including whitespace, because the checksums cover their text.

## Backup and recovery

Stop all writers during the upgrade window. Save the exact binary, configuration and required secrets, including the MFA encryption key and any signing keys, in protected storage. Use a new, access-restricted backup location for each attempt. These examples assume a dedicated test database. For an embedded app, coordinate the backup and restore with the owner of the entire database.

### SQLite

Run from the directory containing the database. Substitute its real filename and use fresh backup and restore names. Committed records can still be in the [write-ahead log](https://www.sqlite.org/wal.html). Use the [SQLite shell](https://www.sqlite.org/cli.html) to take a consistent snapshot.

```sh
umask 077
sqlite3 -readonly oath.db ".backup 'oath-backup.db'"
sqlite3 restored.db ".restore oath-backup.db"
sqlite3 restored.db 'PRAGMA integrity_check; PRAGMA foreign_key_check;'
```

Expect one `ok` line and no foreign key violations. Use a separate test configuration pointing to `restored.db`. Keep the original file and its sidecars together.

### PostgreSQL

Use a role with the necessary backup and restore privileges. Set the PostgreSQL client connection parameters separately from Oath. Replace `oath` with the source database name and choose an unused restore name.

```sh
umask 077
pg_dump -Fc -f oath.dump oath
createdb -T template0 oath_restore
pg_restore --exit-on-error --single-transaction -d oath_restore oath.dump
```

Use a separate `OATH_DATABASE_URL` targeting `oath_restore`. See the PostgreSQL guides for [database dumps](https://www.postgresql.org/docs/16/backup-dump.html) and [restoring archives](https://www.postgresql.org/docs/16/app-pgrestore.html).

### Verify before reopening traffic

Check migration status against the restored database, rehearse the upgrade there and test an existing account, an active session and a revoked session. Isolate outbound mail and provider callbacks during rehearsal. If a committed upgrade must be reversed, restore the pre-upgrade backup into a separate database and use its matching binary and secrets. There is no automatic down migration. Restoring an older snapshot can lose newer writes and revive revoked credentials. Reconcile those changes and invalidate affected credentials before reopening traffic.

## Optional Redis rate limits

The primary database provides `sql.Db` and keeps all durable authentication data. By default the HTTP rate limiter also uses that database. To share its counters across processes, add this optional block to the standalone configuration and set `OATH_REDIS_PASSWORD` in the server environment.

```json
{
  "secondaryStorage": {
    "driver": "redis",
    "prefix": "projects-dev",
    "port": 6379
  }
}
```

Use an authenticated Redis default user on IPv4 loopback. The adapter speaks RESP2 over local TCP and does not implement TLS, remote host selection or pooling. For a remote deployment use an authenticated local TLS tunnel. Choose a distinct prefix for each deployment, up to 64 ASCII letters, digits, dots, underscores, hyphens or tildes. Instances sharing counters must agree on the prefix, [budgets and window](../README.md#http-rate-limits). Startup rejects missing credentials or disabled limits with this block. Omit the block to use SQL.

Each reservation opens a connection, authenticates and runs one [atomic Redis script](https://redis.io/docs/latest/develop/programmability/eval-intro/). It uses `EVAL`, `GET`, `SET`, `PTTL` and `INCR`. Keys contain a route and address digest under the configured prefix. Retries leave the original expiry intact. A rejected request returns 429 with a retry delay. A counter failure returns 503 for requests requiring that counter. There is no automatic switch to a second budget. The readiness probe checks the primary database only.

Redis loss, eviction or a prefix change resets the affected budgets. Restrict access and monitor memory and eviction. Sessions, MFA attempts, proofs, refresh tokens, audit events and revocations remain in SQL. Direct library calls still require application-level defenses.

### Embedded rate stores

The standard handlers provide `oath.SqlRates`. To choose a backend, provide `oath.RedisRates(redis)` with an `oath.RedisConfig` containing `port`, `prefix` and `password`, or implement `oath.RateStore` yourself. Use `handle_with_rates`, `handle_providers_with_rates` and `handle_email_with_rates` for the corresponding routes. The store reserves one hashed bucket atomically and returns zero to allow a hit, positive seconds to wait, or an error. Supply the same backend on all routes.

Run `mise run verify-redis` with `redis-server` and `redis-cli` on PATH. The test starts its own password-protected instance on a disposable port. It checks simultaneous requests across independent databases, namespace isolation, expiry and failure behavior.

## Transaction boundaries

- **SQLite** starts multi-step writes with an immediate transaction.
- **PostgreSQL** uses `READ COMMITTED` and locks `oath_events` in `SHARE ROW EXCLUSIVE` mode before reading credentials. Writers serialize across processes so event readers can’t skip an earlier ID that commits later. Regular reads continue.

Password hashing and provider exchanges happen outside the lock. Single-statement claims and counters use conditional SQL.

This coarse lock prioritizes consistent behavior over parallel write throughput. Keep transactions short. Avoid holding an outer application transaction while calling Oath. PostgreSQL identity values can have gaps after rollback. Consumers should use `events_after` instead of guessing the next ID.

## Testing

[Build the CLI](../apps/server/README.md#run-locally) and use Python 3 to check SQLite.

```sh SQLite
python3 -B apps/server/migrations.py
python3 -B apps/server/smoke.py
```

With Docker running, test PostgreSQL 16 in a disposable container. This uses a random credential and a loopback port, ignores your database URL and removes the container afterward.

```sh PostgreSQL
python3 -B apps/server/postgres.py
```

Both drivers run the [migration contract](../apps/server/migrations.py) against disposable databases. It checks rollback, partial upgrades, repeat runs, conflicting histories and downgrade refusal. The [shared HTTP suite](../apps/server/smoke.py) exercises registration, rate limits, MFA, revocation, policy changes, verification, password recovery and server restarts. The native Blood library tests use SQLite.

<details>
<summary>What the two-process test checks</summary>

The [PostgreSQL suite](../apps/server/postgres.py) also starts two independent Oath processes against one empty database. They compete for registration, session revocation and a single recovery code. A database constraint then forces the session audit insert to fail. The test checks that the session and audit counts stay unchanged and retries the same challenge and code on the other process. It holds an earlier event open to check cursor ordering and restarts with the session timestamp table missing to check compatibility with older sessions.

</details>

These tests use local, unencrypted PostgreSQL 16 connections. They do not exercise remote TLS, connection failover or production load.
