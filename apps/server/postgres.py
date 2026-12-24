"""Run only against a fresh disposable PostgreSQL cluster created here."""
import os
import secrets
import subprocess
import time
from contextlib import contextmanager

from smoke import smoke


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


if __name__ == "__main__":
    with postgres() as (container, url):
        smoke(postgres_url=url)
