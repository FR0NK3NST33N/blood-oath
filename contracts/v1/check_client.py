"""Run a protected /me example against native Oath and controlled failure responses."""
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "apps/server"))
from smoke import request, running


def me(port, cookie, status):
    conn = HTTPConnection("127.0.0.1", port, timeout=6)
    try:
        conn.request("GET", "/me", headers={"Cookie": cookie, "Authorization": "Bearer unrelated"})
        response = conn.getresponse()
        body = response.read()
        assert response.status == status, (response.status, status)
        assert "no-store" in response.getheader("Cache-Control", "")
        if status == 200:
            return json.loads(body)
    finally:
        conn.close()


@contextmanager
def example(command, auth, port):
    env = dict(os.environ, PORT=str(port), OATH_ORIGIN=f"http://localhost:{auth}",
               OATH_ENDPOINT=f"http://127.0.0.1:{auth}")
    proc = subprocess.Popen(command, env=env)
    try:
        for _ in range(200):
            if proc.poll() is not None:
                raise RuntimeError("example exited")
            try:
                me(port, "", 401)
                break
            except ConnectionRefusedError:
                time.sleep(0.05)
        else:
            raise TimeoutError("example did not start")
        yield
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise


def failures(auth, port):
    cookie = "__Host-oath=" + "a" * 64
    user = dict(id="b" * 32, email="ada@example.org", name="Ada")
    session = dict(user=dict(user, private=True), expires_at=4102444800, extra=True)
    valid = json.dumps(session).encode()
    calls = []

    class Stub(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            calls.append(self.path)
            assert self.headers["Host"] == f"localhost:{auth}"
            assert self.headers.get_all("Cookie") == [cookie]
            assert "Authorization" not in self.headers
            assert self.headers["Cache-Control"] == "no-store"
            status, media, data, delay = reply
            self.send_response(status)
            self.send_header("Content-Type", media)
            if status == 302:
                self.send_header("Location", "/redirected")
            self.end_headers()
            time.sleep(delay)
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass

    with ThreadingHTTPServer(("127.0.0.1", auth), Stub) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            reply = (200, "application/json", valid, 0)
            for bad in [cookie + "; " + cookie, cookie + "; __Host-oath", "__Host-oath=" + "A" * 64, cookie[:-1]]:
                me(port, bad, 401)
            assert not calls
            assert me(port, "other=secret; " + cookie, 200) == user
            cases = [
                (200, b"null", 401), (200, json.dumps(dict(session, expires_at=1)).encode(), 401),
                (302, valid, 503), (500, valid, 503), (200, b"{}", 503),
                (200, valid + b" " * 16384, 503), (200, valid + b"null", 503),
                (200, valid.replace(b"Ada", b"\xff"), 503),
                (200, valid.replace(b"private", b"\xff"), 503),
                (200, valid.replace(b"expires_at", b"Expires_at"), 503),
                (200, valid.replace(b"Ada", b"x" * 129), 503),
                (200, valid.replace(b"ada@example.org", b"bad"), 503),
                (200, valid.replace(b"b" * 32, b"Z" * 32), 503),
                (200, valid.replace(b"Ada", b"  "), 503),
                (200, valid.replace(b"4102444800", b"9007199254740992"), 503),
            ]
            for status, data, expected in cases:
                reply = (status, "application/json", data, 0)
                me(port, cookie, expected)
            reply = (200, "text/plain", valid, 0)
            me(port, cookie, 503)
            reply = (200, "application/json", valid, 4)
            me(port, cookie, 503)
            assert calls == ["/api/auth/get-session"] * (len(cases) + 3)
        finally:
            server.shutdown()
            thread.join()


def check(command):
    with socket.socket() as a, socket.socket() as b:
        a.bind(("127.0.0.1", 0))
        b.bind(("127.0.0.1", 0))
        auth, port = a.getsockname()[1], b.getsockname()[1]
    with tempfile.TemporaryDirectory() as directory, example(command, auth, port):
        config = json.loads((ROOT / "apps/server/oath.example.json").read_text())
        config.update(port=auth, origin=f"http://localhost:{auth}")
        Path(directory, "test.json").write_text(json.dumps(config))
        with running(directory, auth, dict(os.environ, OATH_MFA_KEY=secrets.token_hex(32))):
            def login(name):
                cookie, data = request(auth, "/api/auth/sign-up/email", 200, data={
                    "name": name, "email": name + "@example.org", "password": "example password"})
                user = json.loads(data)["user"]
                assert me(port, cookie, 200) == user
                return cookie
            ada, grace = login("ada"), login("grace")
            request(auth, "/api/auth/revoke-sessions", 204, ada, {})
            me(port, ada, 401)
            me(port, grace, 200)
        me(port, grace, 503)
        failures(auth, port)
    print("Session v1 passed native identity, revocation, isolation, outage and response checks")


if __name__ == "__main__":
    check(sys.argv[1:])
