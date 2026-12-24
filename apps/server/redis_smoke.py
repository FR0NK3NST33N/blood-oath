"""Exercise shared fixed windows with a disposable loopback Redis instance."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import tempfile
from threading import Barrier
import time

from resilience import configure
from smoke import ROOT, request, running


def run(directory):
    secret = secrets.token_hex(32)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    config = directory / "redis.conf"
    config.write_text(f'bind 127.0.0.1\nport {port}\nsave ""\nappendonly no\nrequirepass {secret}\n')
    env = {k: v for k, v in os.environ.items() if not k.startswith("OATH_")}
    proc = subprocess.Popen(["redis-server", str(config)], cwd=directory, stdout=subprocess.DEVNULL)
    try:
        def redis(*args):
            return subprocess.check_output(["redis-cli", "-h", "127.0.0.1", "-p", str(port), "--raw", *args],
                                           env=dict(env, REDISCLI_AUTH=secret), timeout=3, text=True).strip()
        for _ in range(100):
            assert proc.poll() is None
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                    break
            except OSError:
                time.sleep(0.03)
        assert redis("PING") == "PONG"
        with ExitStack() as servers:
            ports = []
            for index, prefix in enumerate(["same", "same", "other"]):
                folder = directory / str(index)
                http = configure(folder, directory / f"{index}.db")
                path = folder / "test.json"
                settings = json.loads(path.read_text())
                settings.update(secondaryStorage=dict(driver="redis", port=port, prefix=prefix),
                                rateLimits=dict(signUp=3, windowSeconds=30))
                path.write_text(json.dumps(settings))
                if not index:
                    bad = subprocess.run([ROOT / "bin/oath", "serve", "--config", "test.json"],
                                         cwd=folder, env=env, capture_output=True, timeout=5)
                    assert bad.returncode and b"InvalidRateStore" in bad.stderr + bad.stdout
                servers.enter_context(running(folder, http, dict(env, OATH_REDIS_PASSWORD=secret)))
                ports.append(http)

            def hit(index):
                return request(ports[index], "/api/auth/sign-up/email", None, window=30,
                               data=dict(name="Ada", email="ada@example.org", password="short"))

            start = Barrier(12, timeout=5)
            def race(i):
                start.wait()
                return hit(i % 2)

            with ThreadPoolExecutor(12) as pool:
                results = sorted(pool.map(race, range(12)))
            assert results == [400]*3 + [429]*9, results
            key = redis("KEYS", "same:rate:*")
            assert key == "same:rate:" + hashlib.sha256(b"/api/auth/sign-up/email:ada@example.org").hexdigest()
            assert redis("GET", key) == "3"
            assert hit(2) == 400
            assert redis("PEXPIRE", key, "1000") == "1"
            assert hit(0) == 429
            assert 0 < int(redis("PTTL", key)) <= 1000
            time.sleep(1.05)
            assert hit(1) == 400
            proc.terminate()
            proc.wait(timeout=5)
            assert hit(0) == 503
            request(ports[0], "/api/auth/get-session", 200)
            # A stalled counter server must not leave the request waiting indefinitely.
            with socket.socket() as stalled:
                stalled.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                stalled.bind(("127.0.0.1", port))
                stalled.listen()
                before = time.monotonic()
                assert hit(0) == 503
                assert time.monotonic() - before < 2
            print("Redis shared limits, isolation, expiry and outage checks passed")
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp))
