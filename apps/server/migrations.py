"""CLI migration contract. Only call with a disposable test database."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile

from smoke import ROOT


def command(directory, env, *args, success=True):
    result = subprocess.run([ROOT / "bin/oath", *args, "--config", "test.json"],
                            cwd=directory, env=env, capture_output=True, text=True, timeout=10)
    assert (result.returncode == 0) == success, (args, result.returncode, result.stderr)
    return result


def status(directory, env, version, state):
    ok = state in ("pending", "current")
    result = command(directory, env, "migrate", "--status", success=ok)
    assert json.loads(result.stdout) == {"current": version, "latest": 2, "state": state}
    if not ok:
        assert "MigrationMismatch" in result.stderr


def check_migrations(directory, env, sql, table_count):
    def apply():
        result = command(directory, env, "migrate")
        assert json.loads(result.stdout) == {"current": 2, "latest": 2, "state": "current"}

    def refuse():
        for args in [("migrate",), ("serve",), ("service", "create", "rejected")]:
            result = command(directory, env, *args, success=False)
            assert "MigrationMismatch" in result.stderr, result.stderr

    # An application's own migration history must not be consulted or changed.
    sql("CREATE TABLE schema_migrations (version BIGINT PRIMARY KEY)")
    sql("INSERT INTO schema_migrations VALUES (987)")
    # Legacy/incompatible table causes the last CREATE INDEX in step 2 to fail.
    sql("CREATE TABLE oath_refresh (id BIGINT PRIMARY KEY)")
    status(directory, env, 0, "pending")
    assert table_count() == 1
    command(directory, env, "migrate", success=False)
    assert table_count() == 1
    status(directory, env, 0, "pending")
    sql("DROP TABLE oath_refresh")
    apply()
    apply()
    status(directory, env, 2, "current")
    assert sql("SELECT version FROM schema_migrations") == "987"
    assert sql("SELECT COUNT(*) FROM oath_schema_migrations") == "2"

    # Recreate a database at the first recorded step and exercise a partial upgrade.
    sql("DROP TABLE oath_refresh")
    sql("DROP TABLE oath_openid")
    sql("DROP TABLE oath_grants")
    sql("DELETE FROM oath_schema_migrations WHERE version=2")
    status(directory, env, 1, "pending")
    apply()
    assert sql("SELECT COUNT(*) FROM oath_grants") == "0"
    sql("INSERT INTO oath_schema_migrations VALUES (3,'future','unknown')")
    status(directory, env, 3, "newer")
    refuse()
    assert sql("SELECT COUNT(*) FROM oath_services") == "0"
    sql("DELETE FROM oath_schema_migrations WHERE version=3")
    sql("UPDATE oath_schema_migrations SET checksum='changed' WHERE version=1")
    status(directory, env, 2, "mismatch")
    refuse()
    assert sql("SELECT checksum FROM oath_schema_migrations WHERE version=1") == "changed"
    sql("DELETE FROM oath_schema_migrations WHERE version=1")
    status(directory, env, 2, "mismatch")
    refuse()
    print("Migration rollback, partial upgrade, idempotence, downgrade and history checks passed")


def sqlite_migrations():
    with tempfile.TemporaryDirectory() as directory:
        database = Path(directory, "oath.db")
        env = {k: v for k, v in os.environ.items() if not k.startswith("OATH_")}
        config = json.loads((ROOT / "apps/server/oath.example.json").read_text())
        config.update(database=str(database))
        Path(directory, "test.json").write_text(json.dumps(config))
        status(directory, env, 0, "pending")
        assert not database.exists()

        def sql(statement):
            with closing(sqlite3.connect(database, isolation_level=None)) as db:
                row = db.execute(statement).fetchone()
                return str(row[0]) if row else ""

        def count():
            return int(sql("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name LIKE 'oath_%'"))

        check_migrations(directory, env, sql, count)


if __name__ == "__main__":
    sqlite_migrations()
