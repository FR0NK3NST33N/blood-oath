"""Test pinned discovery and bounded key reloads against disposable local origins."""
import base64
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import subprocess
from threading import Thread
import time


def encoded(obj):
    return base64.urlsafe_b64encode(json.dumps(obj).encode()).decode().rstrip("=")


def probe(args, cwd, old, new):
    paths = []
    mode = "redirect"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            paths.append(self.path)
            if self.path == "/.well-known/openid-configuration":
                if mode == "redirect":
                    self.send_response(302)
                    self.send_header("Location", issuer + "/unexpected")
                    self.end_headers()
                    return
                body = json.dumps(dict(issuer=issuer if mode != "issuer" else "https://other.example.org",
                                       jwks_uri=issuer + ("/unexpected" if mode == "uri" else "/oauth/jwks"))).encode()
            elif self.path == "/oauth/jwks":
                body = Path(str(new if mode == "new" else old) + ".jwks.json").read_bytes()
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        issuer = f"http://localhost:{server.server_port}"
        config = dict(issuer=issuer, audience="https://api.example.org", clientId="notes",
                      redirectUri="https://notes.example.org/cb")
        Thread(target=server.serve_forever, daemon=True).start()

        def sign(key):
            kid = json.loads(Path(str(key)+".jwks.json").read_text())["keys"][0]["kid"]
            header = encoded(dict(alg="RS256", typ="at+jwt", kid=kid))
            now = int(time.time())
            body = encoded(dict(iss=issuer, aud=config["audience"], sub="ada", client_id="notes",
                                scope="profile", jti="test", iat=now, exp=now+300))
            data = (header + "." + body).encode()
            sig = subprocess.run(["/usr/bin/openssl", "dgst", "-sha256", "-sign", key],
                                 input=data, check=True, capture_output=True).stdout
            return data.decode() + "." + base64.urlsafe_b64encode(sig).decode().rstrip("=")

        previous, current = sign(old), sign(new)
        with subprocess.Popen(args, cwd=cwd, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
            try:
                def send(data):
                    proc.stdin.write(json.dumps(data) + "\n")
                    proc.stdin.flush()
                    return proc.stdout.readline().strip()
                for mode in ["redirect", "issuer", "uri", "old"]:
                    paths.clear()
                    result = send(dict(config, probe=previous))
                    assert result == ("yes" if mode == "old" else "no"), (mode, result)
                    expected = ["/.well-known/openid-configuration"]
                    if mode == "old":
                        expected.append("/oauth/jwks")
                    assert paths == expected, (mode, paths)
                mode = "new"
                paths.clear()
                assert send(previous) == "yes"
                assert send(current) == "no"
                assert not paths
                time.sleep(5.1)
                assert send(current) == "yes"
                assert paths == ["/.well-known/openid-configuration", "/oauth/jwks"]
                proc.stdin.close()
                assert proc.wait(5) == 0
            finally:
                if proc.poll() is None:
                    proc.kill()
                server.shutdown()


def check_discovery(drivers, key):
    next_key = key.with_name("next.pem")
    subprocess.run(["node", Path(__file__).resolve().parents[2] / "apps/server/oidc-keygen.mjs", next_key], check=True)
    with ThreadPoolExecutor(max_workers=len(drivers)) as pool:
        checks = {label: pool.submit(probe, args, cwd, key, next_key) for label, (cwd, args) in drivers.items()}
        for label, check in checks.items():
            check.result()
            print(label, "discovery pinning, redirect rejection, cache and key rotation passed")
