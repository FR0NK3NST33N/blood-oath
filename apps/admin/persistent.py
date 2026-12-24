"""Two-process integration check. Only uses a newly created temporary database."""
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
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))
from smoke import request, running

server, operator = (Path(arg).resolve() for arg in sys.argv[1:])
keys = {role: secrets.token_hex(32) for role in ("READER", "RESPONDER", "OWNER", "APPROVAL")}
env = {f"OATH_ADMIN_{role}_KEY": key for role, key in keys.items()}


def admin(role, expected, change=None, approval=True):
    headers = {"Authorization": "Bearer " + keys[role], "Origin": "http://127.0.0.1:14319",
               "Content-Type": "application/json"}
    if approval and change:
        headers["X-Oath-Approval"] = keys["APPROVAL"]
    conn = HTTPConnection("127.0.0.1", 14319, timeout=3)
    try:
        if change:
            conn.request("POST", "/change", json.dumps(change), headers)
        else:
            conn.request("GET", "/snapshot", headers=headers)
        response = conn.getresponse()
        assert response.status == expected, (role, response.status)
        body = response.read()
        assert all(key.encode() not in body for key in keys.values())
        return json.loads(body) if body else None
    finally:
        conn.close()


@contextmanager
def console(config):
    proc = subprocess.Popen([operator, "api", config], env=env)
    try:
        for _ in range(100):
            assert proc.poll() is None, "operator failed to start"
            try:
                admin("READER", 200)
                break
            except ConnectionRefusedError:
                time.sleep(.05)
        else:
            raise TimeoutError("operator not ready")
        yield
    finally:
        proc.terminate()
        proc.wait(timeout=5)


with tempfile.TemporaryDirectory() as directory:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    config = Path(directory, "test.json")
    settings = dict(origin=f"http://localhost:{port}", port=port, bind="127.0.0.1",
                    database=str(Path(directory, "test.db")), plugins={"admin": True})
    config.write_text(json.dumps(settings))
    credentials = {"email": "ada@example.test", "password": secrets.token_hex(16)}
    with running(directory, port, os.environ, binary=server):
        request(port, "/snapshot", 404)
        cookie, body = request(port, "/api/auth/sign-up/email", 200, data=dict(credentials, name="Ada"))
        uid = json.loads(body)["user"]["id"]
        with console(config):
            change = dict(user_id=uid, action="suspend", reason="incident")
            admin("READER", 403, change)
            admin("RESPONDER", 403, change, approval=False)
            admin("RESPONDER", 204, change)
            assert json.loads(request(port, "/api/auth/get-session", 200, cookie)[1]) is None
    settings["plugins"]["admin"] = False
    config.write_text(json.dumps(settings))
    assert subprocess.run([operator, "api", config], env=env, timeout=5).returncode == 2
    with running(directory, port, os.environ, binary=server):
        request(port, "/api/auth/sign-in/email", 401, data=credentials)
    settings["plugins"]["admin"] = True
    config.write_text(json.dumps(settings))
    with running(directory, port, os.environ, binary=server), console(config):
        admin("RESPONDER", 204, dict(change, action="restore"))
        request(port, "/api/auth/sign-in/email", 200, data=credentials)
        admin("RESPONDER", 204, change)
        admin("OWNER", 204, dict(change, action="delete", confirmation=uid))
        data = admin("READER", 200)
        assert not data["accounts"] and not data["sessions"]
        assert data["events"][0]["action"] == "admin.account.deleted"
        assert data["events"][0]["role"] == "owner"
        request(port, "/api/auth/sign-in/email", 401, data=credentials)
print("Persistent admin lifecycle passed")
