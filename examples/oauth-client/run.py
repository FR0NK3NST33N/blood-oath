"""Run a disposable local JWT issuer and a server-side Node client."""
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "apps/server"))
from issuer_smoke import issuer_requests
from resilience import configure
from smoke import request, running


def check(port, issuer_port, origin):
    def visit(method, path, cookie="", expected=303):
        conn = HTTPConnection("127.0.0.1", port, timeout=8)
        try:
            conn.request(method, path, headers={"Host": f"localhost:{port}", "Origin": origin, "Cookie": cookie})
            response = conn.getresponse()
            body = response.read()
            assert response.status == expected and b"oath_rt_" not in body
            return response.getheader("Set-Cookie", "").split(";")[0], response.getheader("Location"), body
        finally:
            conn.close()

    pending, url, _ = visit("POST", "/login")
    cookie, body = request(issuer_port, "/api/auth/sign-up/email", 200, data={
        "name": "Ada", "email": "ada@example.org", "password": "sample password"})
    call = issuer_requests(issuer_port, cookie)
    query = urlsplit(url).query
    call("authorize?" + query, [303])
    callback = call("consent", [200], data=dict(query=query, decision="approve", user=json.loads(body)["user"]["id"],
                                                audience=origin))["url"]
    path = callback.removeprefix(origin)
    first, _, _ = visit("GET", path, pending)
    visit("GET", path, pending, 400)
    assert b"Hello, Ada" in visit("GET", "/", first, 200)[2]
    second, _, _ = visit("POST", "/refresh", first)
    assert second != first and b"Hello, Ada" in visit("GET", "/", second, 200)[2]
    visit("POST", "/logout", second)
    assert b"Sign in" in visit("GET", "/", second, 200)[2]
    print("Notes login, callback replay rejection, JWT verification, rotation and logout passed")


def main(folder):
    directory = folder / "server"
    issuer_port = configure(directory, folder / "oath.db")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    origin = f"http://localhost:{port}"
    settings = directory / "test.json"
    config = json.loads(settings.read_text())
    config.update(hostedUi=True, openidProvider=True, oauthClients=[
        dict(id="notes", name="Notes", redirectUri=origin + "/cb", accessTokens=dict(strategy="jwt", audience=origin))])
    settings.write_text(json.dumps(config))
    key = folder / "demo.pem"
    subprocess.run(["node", ROOT / "apps/server/oidc-keygen.mjs", key], check=True)
    env = dict(os.environ, OATH_MFA_KEY=secrets.token_hex(32), OATH_OIDC_KEY_FILE=str(key))
    with running(directory, issuer_port, env):
        with subprocess.Popen(["node", Path(__file__).with_name("app.mjs"), config["origin"], origin],
                              stdout=subprocess.PIPE, text=True) as app:
            try:
                if app.stdout.readline().strip() != origin:
                    raise RuntimeError("Notes did not start")
                if "--browser" in sys.argv:
                    subprocess.run(["node", Path(__file__).with_name("browser.cjs"), origin], check=True)
                elif "--check" in sys.argv:
                    check(port, issuer_port, origin)
                else:
                    print("Open Notes at", origin, flush=True)
                    app.wait()
            finally:
                if app.poll() is None:
                    app.terminate()


if __name__ == "__main__":
    try:
        with tempfile.TemporaryDirectory() as tmp:
            main(Path(tmp))
    except KeyboardInterrupt:
        pass
