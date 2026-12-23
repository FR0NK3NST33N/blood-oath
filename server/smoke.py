"""Exercise the compiled server with a fresh database and real HTTP requests."""
import json
import socket
import subprocess
import tempfile
import time
from contextlib import contextmanager
from http.client import HTTPConnection
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def request(port, path, expected, cookie="", data=None):
    conn = HTTPConnection("127.0.0.1", port, timeout=3)
    headers = {"Host": f"localhost:{port}", "Origin": f"http://localhost:{port}",
               "Content-Type": "application/json", "Cookie": cookie}
    try:
        body = json.dumps(data) if data is not None else None
        conn.request("POST" if body else "GET", path, body, headers)
        response = conn.getresponse()
        assert response.status == expected, (path, response.status)
        return response.getheader("Set-Cookie", "").split(";")[0], response.read()
    finally:
        conn.close()


@contextmanager
def running(directory, port):
    proc = subprocess.Popen([ROOT / "bin/oath", "serve", "--config", "test.json"], cwd=directory)
    try:
        for _ in range(100):
            if proc.poll() is not None:
                raise RuntimeError("server exited during startup")
            try:
                request(port, "/readyz", 204)
                break
            except ConnectionRefusedError:
                time.sleep(0.05)
        else:
            raise TimeoutError("server not ready")
        yield
    finally:
        proc.terminate()
        try:
            code = proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise
        assert code == 0, code


def smoke():
    with tempfile.TemporaryDirectory() as directory:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        config = json.loads((ROOT / "server/oath.example.json").read_text())
        config.update(port=port, origin=f"http://localhost:{port}")
        Path(directory, "test.json").write_text(json.dumps(config))
        with running(directory, port):
            cookie, body = request(port, "/api/auth/sign-up/email", 200, data={
                "name": "Ada", "email": "ada@example.org", "password": "sample password"})
            assert cookie.startswith("__Host-oath=")
            user = json.loads(body)["user"]
        with running(directory, port):
            _, body = request(port, "/api/auth/get-session", 200, cookie)
            assert json.loads(body)["user"] == user
            request(port, "/api/auth/revoke-sessions", 204, cookie, {})
        with running(directory, port):
            _, body = request(port, "/api/auth/get-session", 200, cookie)
            assert json.loads(body) is None
    print("Session persistence, revocation and graceful shutdown passed")


if __name__ == "__main__":
    smoke()
