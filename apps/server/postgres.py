"""Run only against a fresh disposable PostgreSQL cluster created here."""
import json
import os
import secrets
import select
import socket
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from pathlib import Path
from threading import Barrier

from migrations import check_migrations
from plugin_smoke import check_plugins
from smoke import ROOT, request, running, smoke, totp


def docker(*args, **kwargs):
    return subprocess.check_output(["docker", *args], text=True, timeout=120, **kwargs).strip()


@contextmanager
def postgres():
    password = secrets.token_hex(24)
    env = dict(os.environ, POSTGRES_PASSWORD=password)
    container = docker("run", "--rm", "-d", "-p", "127.0.0.1::5432",
                       "-e", "POSTGRES_PASSWORD", "-e", "POSTGRES_USER=oath",
                       "--tmpfs", "/var/lib/postgresql/data", "postgres:16-alpine", env=env)
    try:
        port = docker("port", container, "5432/tcp").split(":")[-1]
        for _ in range(100):
            if not subprocess.run(["docker", "exec", container, "pg_isready", "-q",
                                   "-h", "127.0.0.1", "-U", "oath"], timeout=5).returncode:
                break
            time.sleep(0.1)
        else:
            raise TimeoutError("PostgreSQL did not become ready")
        yield container, f"postgres://oath:{password}@127.0.0.1:{port}/oath?sslmode=disable"
    finally:
        docker("rm", "-f", container)


def postgres_migrations(container, url):
    docker("exec", container, "createdb", "-U", "oath", "oath_upgrade")
    env = dict(os.environ, OATH_DATABASE_URL=url.replace("/oath?", "/oath_upgrade?"))

    def sql(statement):
        return docker("exec", container, "psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1",
                      "-U", "oath", "-d", "oath_upgrade", "-c", statement)

    def count():
        return int(sql("SELECT COUNT(*) FROM pg_tables WHERE schemaname='public' AND tablename LIKE 'oath_%'"))

    with tempfile.TemporaryDirectory() as directory:
        Path(directory, "test.json").write_bytes((ROOT / "apps/server/oath.postgres.example.json").read_bytes())
        check_migrations(directory, env, sql, count)


def check_writers(container, url):
    docker("exec", container, "createdb", "-U", "oath", "oath_races")
    env = dict(os.environ, OATH_MFA_KEY=secrets.token_hex(32),
               OATH_DATABASE_URL=url.replace("/oath?", "/oath_races?"))

    psql = ["exec", "-i", container, "psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1",
            "-U", "oath", "-d", "oath_races"]

    def sql(statement):
        return docker(*psql, "-c", statement, stdin=subprocess.DEVNULL)

    with ExitStack() as cleanup:
        with socket.socket() as first, socket.socket() as second:
            ports = []
            for sock in (first, second):
                sock.bind(("127.0.0.1", 0))
                ports.append(sock.getsockname()[1])
        directories = {}
        instances = []
        for port in ports:
            directory = cleanup.enter_context(tempfile.TemporaryDirectory())
            directories[port] = directory
            config = json.loads((ROOT / "apps/server/oath.postgres.example.json").read_text())
            config.update(port=port, origin=f"http://localhost:{port}")
            Path(directory, "test.json").write_text(json.dumps(config))
            stack = cleanup.enter_context(ExitStack())
            instances.append((stack, running(directory, port, env)))

        with ThreadPoolExecutor(2) as pool:
            # Both processes install their schema against the same empty database.
            list(pool.map(lambda pair: pair[0].enter_context(pair[1]), instances))

            def race(route, attempts):
                start = Barrier(2, timeout=5)

                def send(port, attempt):
                    start.wait()
                    return request(port, "/api/auth/" + route, None, *attempt)

                return list(pool.map(send, ports, attempts))

            a, b = ports
            credentials = {"email": "race@example.org", "password": "example password"}
            registration = dict(credentials, name="Ada")
            assert sorted(race("sign-up/email", [("", registration)] * 2)) == [200, 409]
            cookie, _ = request(a, "/api/auth/sign-in/email", 200, data=credentials)
            sessions = json.loads(request(b, "/api/auth/list-sessions", 200, cookie)[1])
            target, = [row["id"] for row in sessions if not row["current"]]
            assert sorted(race("revoke-session", [(cookie, {"id": target})] * 2)) == [204, 404]

            _, setup = request(a, "/api/auth/mfa/setup", 200, cookie, {"code": ""})
            proof = {"code": totp(json.loads(setup)["secret"])}
            _, body = request(b, "/api/auth/mfa/confirm", 200, cookie, proof)
            codes = json.loads(body)["codes"]
            challenges = [request(port, "/api/auth/sign-in/email", 202, data=credentials)[0]
                          for port in ports]
            results = race("mfa/verify", [(c, {"code": codes[0]}) for c in challenges])
            assert sorted(results) == [200, 401], results
            remaining = challenges[results.index(401)]

            def counts():
                return sql("""SELECT (SELECT count(*) FROM oath_sessions),
                              count(*) FILTER (WHERE action='mfa.recovery_used'),
                              count(*) FILTER (WHERE action='session.created') FROM oath_events""")

            assert counts() == "2|1|3"
            # Fail the final audit insert after consuming the proof and issuing a session.
            sql("ALTER TABLE oath_events ADD CONSTRAINT fail_issue CHECK (action <> 'session.created') NOT VALID")
            try:
                status = request(a, "/api/auth/mfa/verify", None, remaining, {"code": codes[1]})
                assert status == 500, status
                assert counts() == "2|1|3"
            finally:
                sql("ALTER TABLE oath_events DROP CONSTRAINT fail_issue")
            # Hold a lower event ID open. A cursor reader must never observe
            # a higher committed ID while this one is still invisible.
            cursor = int(sql("SELECT max(id) FROM oath_events"))
            with subprocess.Popen(["docker", *psql], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True) as writer:
                writer.stdin.write("BEGIN; INSERT INTO oath_events(occurred_at,action,user_id) "
                                   "VALUES (0,'test.marker','test') RETURNING id;\n")
                writer.stdin.flush()
                try:
                    if not select.select([writer.stdout], [], [], 5)[0]:
                        raise TimeoutError("marker insert did not complete")
                    marker = int(writer.stdout.readline())
                    retry = pool.submit(request, b, "/api/auth/mfa/verify", 200,
                                        remaining, {"code": codes[1]})
                    for _ in range(20):
                        if sql("SELECT count(*) FROM pg_locks WHERE relation='oath_events'::regclass "
                               "AND NOT granted") == "1":
                            break
                        time.sleep(0.02)
                    else:
                        raise AssertionError("second writer did not wait for the first")
                    assert int(sql("SELECT max(id) FROM oath_events")) == cursor
                finally:
                    writer.communicate("COMMIT;\n", timeout=5)
                assert writer.returncode == 0
            retry.result()
            assert counts() == "3|2|4"
            assert sql(f"SELECT action FROM oath_events WHERE id >= {marker} ORDER BY id").splitlines() == [
                "test.marker", "mfa.recovery_used", "mfa.verified", "session.created"]
            request(a, "/api/auth/mfa/verify", 401, remaining, {"code": codes[1]})

        for stack, _ in instances:
            stack.close()
        # Simulate sessions created before creation times were recorded.
        sql("DROP TABLE oath_schema_migrations")
        sql("DROP TABLE oath_session_times")
        with running(directories[a], a, env):
            sessions = json.loads(request(a, "/api/auth/list-sessions", 200, cookie)[1])
            assert len(sessions) == 3 and sum(row["current"] for row in sessions) == 1
            assert all(row["expires_at"] - row["created_at"] == 604800 for row in sessions)
    print("Two PostgreSQL writers passed startup, registration, revocation, recovery, rollback, event ordering and upgrade checks")


if __name__ == "__main__":
    with postgres() as (container, url):
        docker("exec", container, "createdb", "-U", "oath", "oath_plugins")
        with tempfile.TemporaryDirectory() as directory:
            env = dict(os.environ, OATH_DATABASE_URL=url.replace("/oath?", "/oath_plugins?"))
            check_plugins(directory, env, postgres=True)
        postgres_migrations(container, url)
        check_writers(container, url)
        smoke(postgres_url=url)
