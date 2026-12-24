"""Issue genuine tokens, stop the issuer, then check each SDK offline via stdin."""
import base64
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time
from urllib.parse import parse_qs, urlencode, urlsplit

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "apps/server"))
from issuer_smoke import CLIENTS, issuer_requests
from resilience import configure
from smoke import request, running


def b64(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def suite(folder):
    server = folder / "server"
    port = configure(server, folder / "oath.db")
    settings = server / "test.json"
    config = json.loads(settings.read_text())
    audience = "https://api.example.org"
    client = dict(CLIENTS[0], accessTokens=dict(strategy="jwt", audience=audience))
    config.update(hostedUi=True, openidProvider=True, oauthClients=[client])
    settings.write_text(json.dumps(config))
    key = folder / "signer.pem"
    subprocess.run(["node", ROOT / "apps/server/oidc-keygen.mjs", key], check=True)
    env = dict(os.environ, OATH_MFA_KEY=secrets.token_hex(32), OATH_OIDC_KEY_FILE=str(key))
    with running(server, port, env):
        cookie, body = request(port, "/api/auth/sign-up/email", 200, data={
            "name": "Ada", "email": "ada@example.org", "password": "sample password"})
        user = json.loads(body)["user"]["id"]
        call = issuer_requests(port, cookie)
        jwk, = call("jwks", [200])["keys"]
        verifier = secrets.token_urlsafe(48)
        query = urlencode(dict(response_type="code", client_id=client["id"], redirect_uri=client["redirectUri"],
                               scope="openid profile", state="contract", code_challenge_method="S256",
                               code_challenge=b64(hashlib.sha256(verifier.encode()).digest())))
        url = call("consent", [200], data=dict(query=query, decision="approve", user=user, audience=audience))["url"]
        code, = parse_qs(urlsplit(url).query)["code"]
        pair = call("token", [200], form=dict(grant_type="authorization_code", code=code, client_id=client["id"],
                                              redirect_uri=client["redirectUri"], code_verifier=verifier))
        fresh = call("token", [200], form=dict(grant_type="refresh_token", client_id=client["id"],
                                               refresh_token=pair["refresh_token"]))
        call("revoke", [200], form=dict(client_id=client["id"], token=fresh["access_token"]))
        call("userinfo", [401], bearer=fresh["access_token"])

    def keys(*items):
        return json.dumps(dict(keys=items))

    cases = []

    def case(name, token, subject="", public=keys(jwk)):
        cases.append(dict(name=name, token=token, subject=subject, keys=public))

    token = pair["access_token"]
    head, payload, signature = token.split(".")
    header = json.loads(base64.urlsafe_b64decode(head + "=="))
    claims = json.loads(base64.urlsafe_b64decode(payload + "=="))
    next_key = folder / "next.pem"
    subprocess.run(["node", ROOT / "apps/server/oidc-keygen.mjs", next_key, str(key)+".jwks.json"], check=True)
    rotated = Path(str(next_key)+".jwks.json").read_text()
    current = json.loads(rotated)["keys"][0]
    case("exchanged", token, user)
    case("previous key during rollover", token, user, rotated)
    case("retired key", token, public=keys(current))
    case("wrong key with matching identifier", token, public=keys(dict(current, kid=jwk["kid"])))
    case("revoked online but unexpired", fresh["access_token"], user)
    case("ID token", pair["id_token"])
    case("refresh token", pair["refresh_token"])
    case("unknown key", token, public=keys(dict(jwk, kid="new")))
    case("signature mismatch", head + "." + payload + "." + ("A" if signature[0] != "A" else "B") + signature[1:])
    case("padded", token + "=")
    case("extra segment", token + ".")
    case("oversized", "a" * 3501)
    case("malformed", "e30.e30.e30")
    case("empty", "")

    # Signed variants isolate validation of individual claims from signature checks.
    def signed(h, p):
        data = (b64(json.dumps(h).encode()) + "." + b64(p.encode())).encode()
        sig = subprocess.run(["/usr/bin/openssl", "dgst", "-sha256", "-sign", key],
                             input=data, capture_output=True, check=True).stdout
        return data.decode() + "." + b64(sig)

    now = int(time.time())
    for name, change in [("expired", dict(iat=now-60, exp=now)), ("future", dict(iat=now+60, exp=now+120)),
                         ("long", dict(iat=now, exp=now+301)), ("issuer", dict(iss=audience)),
                         ("audience", dict(aud=config["origin"])), ("client", dict(client_id="calendar")),
                         ("missing subject", dict(sub="")), ("empty scope", dict(scope="")),
                         ("missing token ID", dict(jti="")), ("null issued time", dict(iat=None)),
                         ("extra claim", dict(extra=True))]:
        case(name, signed(header, json.dumps(dict(claims, **change))))
    for name, change in [("type", dict(typ="JWT")), ("algorithm", dict(alg="HS256")), ("critical", dict(crit=["test"]))]:
        case(name, signed(dict(header, **change), json.dumps(claims)))
    case("unscoped fields", signed(header, json.dumps(dict(claims, oath_attributes={"employee.team": "X"}))))
    for bad in [["a"], {"team": 1}, {"employee.level": 1.25}, {"employee.obj": {}}, {"employee.note": None}]:
        case("malformed fields", signed(header, json.dumps(dict(claims, scope="profile oath:attributes", oath_attributes=bad))))
    scoped = json.dumps(dict(claims, scope="profile oath:attributes"))
    case("duplicate field", signed(header, scoped[:-1] + ',"oath_attributes":{"a.b":1,"a.b":2}}'))
    case("duplicate", signed(header, '{"sub":"wrong",' + json.dumps(claims)[1:]))
    case("array", signed(header, json.dumps([claims[k] for k in ("iss","aud","client_id","sub","scope","jti","iat","exp")])))
    return dict(issuer=config["origin"], audience=audience, client=client["id"], cases=cases,
                invalidKeys=[keys(), keys(jwk, jwk), keys(dict(jwk, use="enc")), keys(dict(jwk, e="Aw"))])


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        data = suite(Path(directory))
    # Only public keys and disposable test tokens survive outside the temporary directory.
    for label, cwd, args in [
        ("TypeScript", ROOT, ["node", HERE / "check.mjs"]),
        ("Go", ROOT / "clients/go", ["go", "run", HERE / "check.go"]),
        (".NET", ROOT, ["dotnet", HERE / "dotnet/bin/Debug/net10.0/Check.dll"]),
        ("Rust", ROOT, [ROOT / "target/debug/examples/verify_access"]),
    ]:
        subprocess.run(args, cwd=cwd, input=json.dumps(data), text=True, check=True, timeout=90)
        print(f"{label} passed {len(data['cases'])} offline token cases and {len(data['invalidKeys'])} key checks", flush=True)
