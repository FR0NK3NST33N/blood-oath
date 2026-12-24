"""Exercise SQLite upgrades, partial failures and session load over loopback HTTP."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import socket
import sqlite3
import statistics
import subprocess
import tarfile
import tempfile
from threading import Barrier
from time import perf_counter

from migrations import status
from smoke import ROOT, request, running

# Last hosted UI revision before the grant, refresh and OpenID tables.
BASELINE = "2fc37285735747e34b08500dc8ced57ba76991f6"
NEW_TABLES = {"oath_grants", "oath_refresh", "oath_openid"}
REVOKE = "/api/auth/revoke-sessions"


def build_baseline(directory):
    archive = directory / "baseline.tar"
    subprocess.run(["git", "archive", "-o", archive, BASELINE], cwd=ROOT, check=True)
    source = directory / "baseline"
    with tarfile.open(archive) as tar:
        tar.extractall(source, filter="data")
    subprocess.run(["blood", "pkg", "fetch"], cwd=source, check=True)
    binary = source / "oath"
    subprocess.run(["blood", "build", "oathserver.main", "--release", "-o", binary],
                   cwd=source, check=True)
    return binary


def configure(directory, database):
    directory.mkdir()
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    config = dict(port=port, bind="127.0.0.1", origin=f"http://localhost:{port}",
                  database=str(database), google=False, github=False)
    (directory / "test.json").write_text(json.dumps(config))
    return port


def session(port, cookie, expected, connection=None):
    header, body = request(port, "/api/auth/get-session", 200, cookie, connection=connection)
    current = json.loads(body)
    assert not header
    assert (current is None if expected is None else current["user"] == expected)


def load(ports, cases, workers, count):
    start = Barrier(workers, timeout=10)

    def client(index):
        start.wait()
        times = []
        port = ports[index % len(ports)]
        with closing(HTTPConnection("127.0.0.1", port, timeout=3)) as conn:
            for step, _ in enumerate(range(index, count, workers)):
                before = perf_counter()
                session(port, *cases[(index + step) % len(cases)], connection=conn)
                times.append((perf_counter() - before) * 1000)
        return times

    with ThreadPoolExecutor(max_workers=workers) as pool:
        before = perf_counter()
        times = [ms for batch in pool.map(client, range(workers)) for ms in batch]
        elapsed = perf_counter() - before
    assert len(times) == count
    p95 = statistics.quantiles(times, n=100, method="inclusive")[94]
    print(f"{workers} clients, {count} checked reads, {count/elapsed:.0f} req/s, p95 {p95:.2f} ms")


def tables(db):
    return {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def events(db):
    return db.execute("SELECT count(*) FROM oath_events WHERE action='sessions.revoked'").fetchone()[0]


def faults(db, port, cookie, user):
    # Fail after the audit insert, before the session removal can commit.
    before = events(db)
    db.execute("""CREATE TRIGGER reject_delete BEFORE DELETE ON oath_sessions
                  BEGIN SELECT RAISE(ABORT, 'injected delete failure'); END""")
    try:
        assert request(port, REVOKE, None, cookie, {}) == 500
        assert events(db) == before
        session(port, cookie, user)
    finally:
        db.execute("DROP TRIGGER reject_delete")

    db.execute("ALTER TABLE oath_users RENAME TO unavailable_users")
    try:
        request(port, "/healthz", 204)
        request(port, "/readyz", 503)
        assert request(port, "/api/auth/get-session", None, cookie) == 500
    finally:
        db.execute("ALTER TABLE unavailable_users RENAME TO oath_users")
    request(port, "/readyz", 204)
    session(port, cookie, user)
    print("Failed writes rolled back and failed reads recovered without a restart")


def exercise(directory, workers, count):
    previous = build_baseline(directory)
    database = directory / "upgrade.db"
    primary, peer = directory / "first", directory / "second"
    port = configure(primary, database)
    env = {k: v for k, v in os.environ.items() if not k.startswith("OATH_")}
    credentials = dict(email="ada@example.org", password="test passphrase")
    with running(primary, port, env, binary=previous):
        cookie, body = request(port, "/api/auth/sign-up/email", 200, data=dict(credentials, name="Ada"))
        user = json.loads(body)["user"]
        signed_out, _ = request(port, "/api/auth/sign-in/email", 200, data=credentials)
        request(port, "/api/auth/sign-out", 204, signed_out, {})
        other, body = request(port, "/api/auth/sign-up/email", 200,
                              data=dict(credentials, email="grace@example.org", name="Grace"))
        grace = json.loads(body)["user"]
        assert grace["id"] != user["id"]
    with closing(sqlite3.connect(database, isolation_level=None)) as db:
        assert "oath_users" in tables(db) and not tables(db) & NEW_TABLES
        status(primary, env, 0, "pending")
        assert "oath_schema_migrations" not in tables(db)
        with running(primary, port, env):
            status(primary, env, 2, "current")
            assert NEW_TABLES <= tables(db)
            session(port, cookie, user)
            session(port, signed_out, None)
            fresh, _ = request(port, "/api/auth/sign-in/email", 200, data=credentials)
            faults(db, port, cookie, user)
            second = configure(peer, database)
            with running(peer, second, env):
                ports = (port, second)
                load(ports, [(cookie, user), (other, grace), (signed_out, None)], workers, count)
                barrier = Barrier(2, timeout=5)

                def revoke(pair):
                    barrier.wait()
                    return request(pair[0], REVOKE, None, pair[1], {})

                before = events(db)
                with ThreadPoolExecutor(max_workers=2) as pool:
                    results = list(pool.map(revoke, zip(ports, (cookie, fresh))))
                assert sorted(results) == [204, 401], results
                assert events(db) == before + 1
                load(ports, [(cookie, None), (fresh, None), (other, grace)], workers, count)
    # Kill the sole database owner after the HTTP responses acknowledge both writes.
    with running(primary, port, env, crash=True):
        survivor, _ = request(port, "/api/auth/sign-in/email", 200, data=credentials)
        request(port, "/api/auth/sign-out", 204, other, {})
    with running(primary, port, env):
        for token in (cookie, fresh, signed_out, other):
            session(port, token, None)
        session(port, survivor, user)
    with closing(sqlite3.connect(database)) as db:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    print("Upgrade, cross-process revocation, crash recovery and SQLite integrity checks passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=12)
    parser.add_argument("--reads", type=int, default=1200, help="Session reads per phase")
    args = parser.parse_args()
    if not __debug__ or not 2 <= args.workers <= args.reads or args.reads < 6:
        parser.error("Enable assertions and use at least 6 reads and 2 workers, with workers <= reads")
    with tempfile.TemporaryDirectory() as tmp:
        exercise(Path(tmp), args.workers, args.reads)
