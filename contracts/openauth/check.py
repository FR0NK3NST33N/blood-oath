"""Test the official SDK against a disposable, loopback-only Blood Oath installation."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "apps/server"))
from migrations import command
from resilience import configure
from smoke import running, request


def check(folder):
    server = folder / "server"
    port = configure(server, folder / "oath.db")
    path = server / "test.json"
    config = json.loads(path.read_text())
    env = dict(os.environ, OATH_MFA_KEY=secrets.token_hex(32))
    with running(server, port, env):
        for route in ["/authorize", "/.well-known/jwks.json", "/.well-known/oauth-authorization-server"]:
            request(port, route, 404)
        request(port, "/token", 404, data={})
        cookie, body = request(port, "/api/auth/sign-up/email", 200, data={
            "name": "Ada", "email": "ada@example.org", "password": "sample password"})
        user = json.loads(body)["user"]["id"]
    client = dict(id="notes", name="Notes", redirectUri="https://notes.example.org/cb",
                  compatibility="openauth", accessTokens=dict(strategy="jwt", audience="notes", lifetime="4s"),
                  subjectFields=["employee.team"], jwtAttributes=True)
    native = dict(id="native", name="Native", redirectUri="https://native.example.org/cb")
    schema = dict(kind="employee", fields=[dict(name="team"), dict(name="private")])
    config.update(hostedUi=True, openidProvider=True, plugins=dict(openAuth=dict(enabled=True), subjects=[schema]),
                  oauthClients=[client, native])
    if "--browser" in sys.argv:
        config.update(google=True, github=True)
        env.update(GOOGLE_CLIENT_ID="test", GOOGLE_CLIENT_SECRET="test",
                   GITHUB_CLIENT_ID="test", GITHUB_CLIENT_SECRET="test")
    path.write_text(json.dumps(config))
    subjects, links = folder / "users.json", folder / "links.json"
    output = server / "review"
    args = [sys.executable, ROOT / "scripts/map-openauth.py", subjects, links, output, "employee", "team", "private"]
    source = dict(type="user", properties=dict(userID="legacy", team="alpha", private="not shared", ignored="omit"))
    link = dict(userID="legacy", oathUserId=user)
    for rows, mapping in [([source, source], [link]), ([source], [link, dict(link, userID="other")]),
                          ([source], [dict(link, userID="unknown")]), ([source], [dict(link, oathUserId="../bad")])]:
        subjects.write_text(json.dumps(rows))
        links.write_text(json.dumps(mapping))
        assert subprocess.run(args, capture_output=True).returncode == 2 and not output.exists()
    subjects.write_text(json.dumps([source]))
    links.write_text(json.dumps([link]))
    subprocess.run(args, check=True)
    payload = output / (user + ".json")
    assert json.loads(payload.read_text()) == dict(kind="employee", properties=dict(team="alpha", private="not shared"))
    assert subprocess.run(args, capture_output=True).returncode == 2
    command(server, env, "subject", "set", "user", user, str(payload.relative_to(server)))
    first = folder / "first.pem"
    second = folder / "second.pem"
    for key, prior in [(first, []), (second, [str(first)+".jwks.json"])]:
        subprocess.run(["node", ROOT / "apps/server/oidc-keygen.mjs", key, *prior], check=True)
    previous = {}
    for key in (first, second):
        with running(server, port, dict(env, OATH_OIDC_KEY_FILE=str(key))):
            options = dict(issuer=config["origin"], user=user, cookie=cookie, redirect=client["redirectUri"])
            # Start both clients before the short expiry window begins.
            from concurrent.futures import ThreadPoolExecutor
            def run_sdk(local):
                args = ["node", HERE / "check.mjs"] + (["--local"] if local else [])
                return subprocess.run(args, text=True, input=json.dumps(dict(options, previous=previous.get(local))),
                                      stdout=subprocess.PIPE, timeout=30, check=True).stdout
            with ThreadPoolExecutor(max_workers=2) as pool:
                previous = dict(zip([False, True], pool.map(run_sdk, [False, True])))
            if key == second and "--browser" in sys.argv:
                subprocess.run(["node", HERE / "browser.mjs"], text=True, input=json.dumps(options), timeout=30, check=True)
    print("OpenAuth 0.4.3 and Blood Oath compatibility imports passed PKCE, consent, scoped properties, validation, refresh, replay, revocation and rollover")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        check(Path(folder))
