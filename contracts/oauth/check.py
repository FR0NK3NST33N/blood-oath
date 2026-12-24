"""A real browser-session consent step between each SDK's authorize and exchange."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "apps/server"))
from discovery import check_discovery
from issuer_smoke import CLIENTS, issuer_requests
from migrations import command
from resilience import configure
from smoke import request, running

DRIVERS = {
    "rust": (ROOT, [ROOT / "target/debug/examples/oauth_contract"]),
    "dotnet": (ROOT, ["dotnet", HERE / "dotnet/bin/Debug/net10.0/Check.dll"]),
    "go": (ROOT / "clients/go", ["go", "run", HERE / "check.go"]),
    "typescript": (ROOT, ["node", HERE / "check.mjs"]),
}


def exercise(label, cwd, args, issuer, client, user, call):
    options = dict(issuer=issuer, clientId=client["id"], redirectUri=client["redirectUri"], subject=user)
    audience = client.get("accessTokens", {}).get("audience", "")
    options["attributes"] = bool(client.get("subjectFields"))
    if audience:
        options["audience"] = audience
    with subprocess.Popen(args, cwd=cwd, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as driver:
        try:
            driver.stdin.write(json.dumps(options) + "\n")
            driver.stdin.flush()
            url = driver.stdout.readline().strip()
            assert url.startswith(issuer + "/oauth/authorize?"), label
            query = urlsplit(url).query
            params = parse_qs(query, strict_parsing=True)
            assert params["scope"] == ["profile oath:attributes" if options["attributes"] else "profile"] and params["code_challenge_method"] == ["S256"]
            assert len(params["state"][0]) >= 32 and "code_verifier" not in params
            call("authorize?" + query, [303])
            body = dict(query=query, user=user, decision="approve", audience=audience)
            if options["attributes"]:
                preview = call("consent", [200], data=dict(body, decision="preview"))
                assert preview["fields"] == client["subjectFields"] and preview["snapshot"]
                body.update(fields=preview["fields"], snapshot=True)
            callback = call("consent", [200], data=body)["url"]
            invalid = [callback + "&state=extra", callback + "&code=x", callback + "#ignored",
                       callback.replace("state=", "state=wrong"), callback.replace("iss=", "iss=wrong"),
                       callback.replace("code=", "error="), callback.replace("/cb?", "/other?")]
            driver.stdin.write(json.dumps(dict(callback=callback, invalid=invalid)) + "\n")
            driver.stdin.close()
            assert driver.wait(30) == 0, label
        finally:
            if driver.poll() is None:
                driver.kill()
    print(label, client["id"], "JWT" if audience else "opaque", "PKCE, callback checks, rotation and revocation passed", flush=True)


def main(folder):
    directory = folder / "server"
    port = configure(directory, folder / "oath.db")
    path = directory / "test.json"
    config = json.loads(path.read_text())
    clients = [dict(CLIENTS[0], accessTokens=dict(strategy="jwt", audience="https://api.example.org")), CLIENTS[1]]
    clients.append(dict(clients[0], id="reports", name="Reports", jwtAttributes=True,
                        subjectFields=["employee.level", "employee.active", "employee.team"]))
    schema = dict(kind="employee", fields=[dict(name="team"), dict(name="level", kind="integer"),
                                           dict(name="active", kind="boolean"), dict(name="private")])
    config.update(hostedUi=True, openidProvider=True, oauthClients=clients, plugins=dict(subjects=[schema]))
    path.write_text(json.dumps(config))
    key = folder / "key.pem"
    subprocess.run(["node", ROOT / "apps/server/oidc-keygen.mjs", key], check=True)
    env = dict(os.environ, OATH_MFA_KEY=secrets.token_hex(32), OATH_OIDC_KEY_FILE=str(key))
    with running(directory, port, env):
        cookie, body = request(port, "/api/auth/sign-up/email", 200, data={
            "name": "Ada", "email": "ada@example.org", "password": "sample password"})
        user = json.loads(body)["user"]["id"]
        data = dict(kind="employee", properties=dict(team="A", level=3, active=True, private="hidden"))
        (directory / "fields.json").write_text(json.dumps(data))
        command(directory, env, "subject", "set", "user", user, "fields.json")
        for label, (cwd, args) in DRIVERS.items():
            for client in clients:
                exercise(label, cwd, args, config["origin"], client, user, issuer_requests(port, cookie))

    check_discovery(DRIVERS, key)

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        main(Path(folder))
