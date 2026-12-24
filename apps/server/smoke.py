"""Exercise the compiled server with a fresh database and real HTTP requests."""
import argparse
import base64
import hmac
import json
import os
import secrets
import signal
import socket
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from queue import Queue
from threading import Barrier, Thread
from urllib.parse import parse_qs, urlsplit

from issuer_smoke import CLIENTS, check_issuer
from oidc_smoke import check_openid
from passkey_smoke import check_passkeys

ROOT = Path(__file__).resolve().parents[2]


def request(port, path, expected, cookie="", data=None, *, window=60, bearer=None, connection=None):
    conn = connection or HTTPConnection("127.0.0.1", port, timeout=3)
    headers = {"Host": f"localhost:{port}", "Origin": f"http://localhost:{port}",
               "Content-Type": "application/json", "Cookie": cookie}
    if bearer is not None:
        headers["Authorization"] = f"Bearer {bearer}"
    try:
        body = json.dumps(data) if data is not None else None
        conn.request("POST" if body else "GET", path, body, headers)
        response = conn.getresponse()
        if path in ("/api/auth/get-subject", "/api/auth/get-api-key", "/api/auth/get-identity"):
            assert response.getheader("Cache-Control") == "no-store"
            assert response.getheader("Set-Cookie") is None
        if response.status == 429:
            assert 1 <= int(response.getheader("Retry-After")) <= window
            assert response.getheader("Cache-Control") == "no-store"
            assert response.getheader("Set-Cookie") is None
        if expected is None:
            if response.status >= 400:
                assert response.getheader("Set-Cookie") is None
            response.read()
            return response.status
        assert response.status == expected, (path, response.status)
        return response.getheader("Set-Cookie", "").split(";")[0], response.read()
    finally:
        if connection is None:
            conn.close()


def compete(port, path, attempts):
    """Release distinct HTTP clients together and preserve the caller order."""
    start = Barrier(len(attempts), timeout=5)

    def send(attempt):
        cookie, data = attempt
        start.wait()
        return request(port, "/api/auth/" + path, None, cookie, data)

    with ThreadPoolExecutor(max_workers=len(attempts)) as pool:
        return list(pool.map(send, attempts))


@contextmanager
def running(directory, port, env, *, binary=ROOT / "bin/oath", crash=False):
    proc = subprocess.Popen([binary, "serve", "--config", "test.json"], cwd=directory, env=env)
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
        if crash:
            proc.kill()
        else:
            proc.terminate()
        try:
            code = proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise
        assert code == (-signal.SIGKILL if crash else 0), code


def totp(secret, offset=0):
    step = int(time.time()) // 30 + offset
    mac = hmac.digest(base64.b32decode(secret), step.to_bytes(8, "big"), "sha1")
    index = mac[-1] & 15
    value = int.from_bytes(mac[index:index + 4], "big") & 0x7fffffff
    return f"{value % 1000000:06d}"


def check_mail(directory, port, config, env):
    messages = Queue()
    token = secrets.token_hex(24)
    sender = "accounts@example.org"

    class Receiver(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            assert self.path == "/deliver"
            assert self.headers["Authorization"] == "Bearer " + token
            assert self.headers.get_content_type() == "application/json"
            data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            messages.put(data)
            self.send_response(202)
            self.end_headers()

    def read_token(purpose):
        message = messages.get(timeout=7)
        assert message["from"] == sender and message["to"] == "test@example.org"
        assert "North Wind" in message["subject"]
        link = config["origin"] + "/auth#" + purpose + "="
        value = message["text"].split(link)[1].split()[0]
        assert len(value) == 64
        return value

    config.update(mail=True, hostedUi=True, passkeys=True, password={"requireEmailVerification": True})
    Path(directory, "test.json").write_text(json.dumps(config))
    with HTTPServer(("127.0.0.1", 0), Receiver) as relay:
        thread = Thread(target=relay.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{relay.server_port}/deliver"
            environment = dict(env, OATH_MAIL_TOKEN=token, OATH_MAIL_FROM=sender, OATH_MAIL_URL=url)
            with running(directory, port, environment):
                credentials = {"email": "test@example.org", "password": "sample password"}
                pending, body = request(port, "/api/auth/sign-up/email", 202,
                                        data=dict(credentials, name="Test"))
                assert json.loads(body)["verificationRequired"]
                assert json.loads(request(port, "/api/auth/get-session", 200, pending)[1]) is None
                request(port, "/api/auth/send-verification-email", 204, pending, {})
                proof = {"token": read_token("verify-email")}
                assert sorted(compete(port, "verify-email", [(pending, proof)] * 2)) == [204, 401]
                cookie, _ = request(port, "/api/auth/sign-in/email", 200, data=credentials)
                for address in ["unknown@example.org", credentials["email"]]:
                    request(port, "/api/auth/request-password-reset", 204, data={"email": address})
                reset_token = read_token("reset-password")
                choices = [{"token": reset_token, "newPassword": f"replacement password {i}"} for i in range(2)]
                results = compete(port, "reset-password", [("", choice) for choice in choices])
                assert sorted(results) == [204, 400]
                reset = choices[results.index(204)]
                rejected = choices[results.index(400)]
                request(port, "/api/auth/reset-password", 400, data=reset)
                request(port, "/api/auth/sign-in/email", 401, data=dict(credentials, password=rejected["newPassword"]))
                assert json.loads(request(port, "/api/auth/get-session", 200, cookie)[1]) is None
                owner, _ = request(port, "/api/auth/sign-in/email", 200, data=dict(credentials, password=reset["newPassword"]))
                check_passkeys(request, port, owner, totp)
                assert messages.empty()
        finally:
            relay.shutdown()
            thread.join()
    print("Local mail relay, required verification, reset and replay checks passed")


def check_providers(directory, port, config, env):
    # Stop at the authorization URL. No live provider account or network is needed.
    for provider, host in [("discord", "discord.com"), ("microsoft", "login.microsoftonline.com")]:
        settings = dict(config, **{provider: True})
        Path(directory, "test.json").write_text(json.dumps(settings))
        credentials = {provider.upper() + "_CLIENT_ID": "test-id",
                       provider.upper() + "_CLIENT_SECRET": "test-secret"}
        with running(directory, port, dict(env, **credentials)):
            cookie, body = request(port, "/api/auth/sign-in/social", 200, data={"provider": provider})
            assert cookie.startswith("__Host-oath-oauth=")
            url = urlsplit(json.loads(body)["url"])
            assert url.scheme == "https" and url.hostname == host and b"test-secret" not in body
            query = parse_qs(url.query)
            assert query["redirect_uri"] == [config["origin"] + "/api/auth/callback/" + provider]
            assert query["client_id"] == ["test-id"] and query["code_challenge_method"] == ["S256"]
            assert len(query["state"][0]) == 64
    print("Standalone Discord and Microsoft authorization starts passed")


def check_qr(port, setup):
    # Optional test-only dependencies. Render at the demo's actual CSS width.
    import io
    import resvg_py
    import zxingcpp
    from PIL import Image

    def scan(enrollment):
        png = resvg_py.svg_to_bytes(svg_string=enrollment["qr_svg"], width=228, height=228)
        with Image.open(io.BytesIO(png)) as image:
            result = zxingcpp.read_barcode(image.convert("L"))
            assert result and result.text == enrollment["uri"], "QR round trip failed"

    scan(setup)
    # Exercise the two larger symbols with long and percent-escaped labels.
    for email in ["x" * 62 + "@example.org", "%" * 64 + "@" + ".".join(["b" * 60] * 3) + ".org"]:
        cookie, _ = request(port, "/api/auth/sign-up/email", 200, data={
            "name": "Ada", "email": email, "password": "sample password"})
        _, body = request(port, "/api/auth/mfa/setup", 200, cookie, {"code": ""})
        scan(json.loads(body))
    print("All three QR sizes decoded to their provisioning URIs")


def check_subjects(directory, port, env, cookie, user):
    def admin(action, value, success=True):
        result = subprocess.run([ROOT / "bin/oath", "service", action, value, "--config", "test.json"],
                                cwd=directory, env=env, capture_output=True, timeout=5, text=True)
        assert (result.returncode == 0) == success, (action, result.stderr)
        return result.stdout.strip()

    def subject(cookie="", token=None):
        return json.loads(request(port, "/api/auth/get-subject", 200, cookie, bearer=token)[1])

    assert subject() is None
    assert subject(cookie) == {"kind": "user", "id": user["id"], "name": user["name"]}
    service = admin("create", "Indexer")
    token = admin("issue", service)
    assert subject(token=token) == {"kind": "service", "id": service, "name": "Indexer"}
    assert subject(cookie, token) is None
    assert subject(token=service) is None
    assert json.loads(request(port, "/api/auth/get-session", 200, bearer=token)[1]) is None
    def key(*args, success=True):
        result = subprocess.run([ROOT / "bin/oath", "key", *args, "--config", "test.json"],
                                cwd=directory, env=env, capture_output=True, timeout=10, text=True)
        assert (result.returncode == 0) == success, (args[0], result.stderr)
        return result.stdout.strip()

    def lookup(secret, session=""):
        return json.loads(request(port, "/api/auth/get-api-key", 200, session, bearer=secret)[1])

    assert not key("create", service, "*", success=False)
    old, secret = key("create", service, "reports:read,logs:write").split()
    assert subject(token=secret) is None
    assert lookup(token) is None and lookup(secret, cookie) is None
    assert lookup(old) is None and lookup(None, cookie) is None
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lookup, [secret] * 8))
    for info in results:
        assert info["id"] == old and info["service_id"] == service
        assert info["scopes"] == ["reports:read", "logs:write"]
        assert set(info) == {"id", "service_id", "scopes", "expires_at"}
    listing = key("list", service)
    assert secret not in listing and "digest" not in listing
    status, = json.loads(listing)
    assert status["uses"] == 8 and status["last_used_at"] >= status["created_at"]
    replacement, fresh = key("rotate", old).split()
    assert replacement != old and fresh != secret and lookup(secret) is None
    assert lookup(fresh)["scopes"] == info["scopes"]
    assert not key("rotate", old, success=False)
    _, sibling = key("create", service, "logs:read").split()
    key("revoke", replacement)
    assert lookup(fresh) is None and lookup(sibling) is not None
    admin("disable", service)
    assert lookup(sibling) is None
    assert not key("create", service, "logs:read", success=False)
    print("API key isolation, concurrent usage, rotation, revocation and disable passed")
    assert subject(token=token) is None
    assert not admin("issue", service, success=False)


def smoke(scan_qr=False, *, postgres_url=None):
    with tempfile.TemporaryDirectory() as directory:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        env = dict(os.environ, OATH_MFA_KEY=secrets.token_hex(32))
        config = json.loads((ROOT / "apps/server/oath.example.json").read_text())
        config.update(hostedUi=True, oauthClients=CLIENTS, port=port, origin=f"http://localhost:{port}")
        if postgres_url:
            env["OATH_DATABASE_URL"] = postgres_url
            del config["database"]
            config["databaseDriver"] = "postgres"
        Path(directory, "test.json").write_text(json.dumps(config))
        with running(directory, port, env):
            cookie, body = request(port, "/api/auth/sign-up/email", 200, data={
                "name": "Ada", "email": "ada@example.org", "password": "sample password"})
            assert cookie.startswith("__Host-oath=")
            user = json.loads(body)["user"]
            _, body = request(port, "/api/auth/mfa/setup", 200, cookie, {"code": ""})
            setup = json.loads(body)
            secret = setup["secret"]
            assert setup["qr_svg"].startswith("<svg ") and secret not in setup["qr_svg"]
            assert "secret=" + secret in setup["uri"]
            _, body = request(port, "/api/auth/mfa/confirm", 200, cookie, {"code": totp(secret)})
            if scan_qr:
                check_qr(port, setup)
            codes = json.loads(body)["codes"]
            assert len(set(codes)) == 10
        check_openid(directory, port, config, env, running, cookie, user)
        for key in [None, secrets.token_hex(32)]:
            invalid = env.copy()
            if key is None:
                del invalid["OATH_MFA_KEY"]
            else:
                invalid["OATH_MFA_KEY"] = key
            rejected = subprocess.run([ROOT / "bin/oath", "serve", "--config", "test.json"],
                                      cwd=directory, env=invalid, timeout=5, capture_output=True)
            assert rejected.returncode != 0 and b"InvalidMfaKey" in rejected.stderr + rejected.stdout

        with running(directory, port, env):
            _, body = request(port, "/api/auth/get-session", 200, cookie)
            assert json.loads(body)["user"] == user
            check_subjects(directory, port, env, cookie, user)
            after_logout = check_issuer(port, cookie, user)
            request(port, "/api/auth/revoke-sessions", 204, cookie, {})
            after_logout()
            registration = {"name": "Grace", "email": "grace@example.org", "password": "short"}

            statuses = compete(port, "sign-up/email", [("", registration)] * 8)
            assert sorted(statuses) == [400] * 5 + [429] * 3
            valid = dict(registration, email="race@example.org", password="a strong example")
            assert sorted(compete(port, "sign-up/email", [("", valid)] * 2)) == [200, 409]
        with running(directory, port, env):
            _, body = request(port, "/api/auth/get-session", 200, cookie)
            assert json.loads(body) is None
            request(port, "/api/auth/sign-up/email", 429, data=registration)
            credentials = {"email": "ada@example.org", "password": "sample password"}
            for code in [totp(secret, 1), codes[0]]:
                challenge, body = request(port, "/api/auth/sign-in/email", 202, data=credentials)
                assert challenge.startswith("__Host-oath-mfa=") and json.loads(body)["mfaRequired"]
                assert json.loads(request(port, "/api/auth/get-session", 200, challenge)[1]) is None
                login, body = request(port, "/api/auth/mfa/verify", 200, challenge, {"code": code})
                assert login.startswith("__Host-oath=") and json.loads(body)["user"] == user
                request(port, "/api/auth/mfa/verify", 401, challenge, {"code": codes[1]})
            challenges = [request(port, "/api/auth/sign-in/email", 202, data=credentials)[0]
                          for _ in range(2)]
            assert challenges[0] != challenges[1]
            results = compete(port, "mfa/verify", [(c, {"code": codes[1]}) for c in challenges])
            assert sorted(results) == [200, 401]
            # A losing claim cannot burn the other challenge or grant a cookie.
            loser = challenges[results.index(401)]
            request(port, "/api/auth/mfa/verify", 200, loser, {"code": codes[2]})
            one = request(port, "/api/auth/sign-in/email", 202, data=credentials)[0]
            results = compete(port, "mfa/verify", [(one, {"code": c}) for c in codes[3:5]])
            assert sorted(results) == [200, 401]
            unused = codes[3 + results.index(401)]
            fresh = request(port, "/api/auth/sign-in/email", 202, data=credentials)[0]
            request(port, "/api/auth/mfa/verify", 200, fresh, {"code": unused})
        print("Concurrent registration, MFA challenge and recovery proof claims passed")
        config["rateLimits"] = {"windowSeconds": 120, "signUp": 1}
        Path(directory, "test.json").write_text(json.dumps(config))
        registration["email"] = "limits@example.org"
        with running(directory, port, env):
            request(port, "/api/auth/sign-up/email", 400, data=registration)
            request(port, "/api/auth/sign-up/email", 429, data=registration, window=120)
        config["rateLimits"]["enabled"] = False
        Path(directory, "test.json").write_text(json.dumps(config))
        with running(directory, port, env):
            request(port, "/api/auth/sign-up/email", 400, data=registration)
            challenge, _ = request(port, "/api/auth/sign-in/email", 202, data=credentials)
            assert challenge.startswith("__Host-oath-mfa=")
        config.update(appName="North Wind", session={"expiresIn": 7200},
                      password={"minLength": 16}, mfa={"recoveryCodeCount": 6})
        Path(directory, "test.json").write_text(json.dumps(config))
        with running(directory, port, env):
            registration["password"] = "twelve chars"
            request(port, "/api/auth/sign-up/email", 400, data=registration)
            registration["password"] = "a longer test password"
            start = int(time.time())
            cookie, body = request(port, "/api/auth/sign-up/email", 200, data=registration)
            assert start + 7200 <= json.loads(body)["expires_at"] <= int(time.time()) + 7200
            _, body = request(port, "/api/auth/mfa/setup", 200, cookie, {"code": ""})
            setup = json.loads(body)
            assert "issuer=North%20Wind&" in setup["uri"]
            _, body = request(port, "/api/auth/mfa/confirm", 200, cookie, {"code": totp(setup["secret"])})
            assert len(json.loads(body)["codes"]) == 6
        config["password"]["allowRegistration"] = False
        Path(directory, "test.json").write_text(json.dumps(config))
        with running(directory, port, env):
            request(port, "/api/auth/sign-up/email", 403, data=registration)
            assert json.loads(request(port, "/api/auth/get-session", 200, cookie)[1]) is not None
        check_providers(directory, port, config, env)
        check_mail(directory, port, config, env)
    print("Persistence, policy overrides, rate limits, revocation, MFA, key checks and graceful shutdown passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check-qr", action="store_true", help="requires resvg-py, Pillow and zxing-cpp")
    smoke(parser.parse_args().check_qr)
