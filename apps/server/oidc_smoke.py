"""OpenID issuer rollover, scope isolation and failed signing checks."""
import base64
import hashlib
import json
import secrets
import subprocess
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from issuer_smoke import CLIENTS, issuer_requests

HERE = Path(__file__).resolve().parent


def verify_signature(token, keys):
    # Verify with an independent runtime using only the advertised public keys.
    subprocess.run(["node", "-e", """
        const {createPublicKey, verify} = require('node:crypto')
        const {token, keys} = JSON.parse(require('node:fs').readFileSync(0))
        const [head, payload, signature] = token.split('.')
        const {alg, kid} = JSON.parse(Buffer.from(head,'base64url'))
        const key = createPublicKey({key:keys.find(k=>k.kid===kid),format:'jwk'})
        if(alg!=='RS256'||!verify('sha256',Buffer.from(head+'.'+payload),key,Buffer.from(signature,'base64url'))) process.exit(1)
    """], input=json.dumps({"token": token, "keys": keys}), text=True, check=True)
    return tuple(json.loads(base64.urlsafe_b64decode(part + "==")) for part in token.split(".")[:2])


def verify_token(pair, keys, origin, user, nonce):
    header, claims = verify_signature(pair["id_token"], keys)
    assert header["typ"] == "JWT"
    assert "oath_attributes" not in claims
    assert claims["iss"] == origin and claims["sub"] == user["id"] and claims["aud"] == "notes"
    assert claims.get("nonce") == nonce and 0 < claims["exp"] - claims["iat"] <= 300
    digest = hashlib.sha256(pair["access_token"].encode()).digest()[:16]
    assert claims["at_hash"] == base64.urlsafe_b64encode(digest).decode().rstrip("=")


def check_openid(directory, port, config, env, running, cookie, user):
    call = issuer_requests(port, cookie)
    origin = config["origin"]
    settings = Path(directory, "test.json")
    first = Path(directory, "first.pem")
    second = Path(directory, "second.pem")
    for key, previous in [(first, []), (second, [str(first)+".jwks.json"])]:
        subprocess.run(["node", HERE / "oidc-keygen.mjs", key, *previous], check=True, capture_output=True)
    settings.write_text(json.dumps(dict(config, openidProvider=True)))

    def grant(scope, nonce=None, fields=None, client=CLIENTS[0]):
        redirect = client["redirectUri"]
        verifier = secrets.token_urlsafe(48)
        digest = hashlib.sha256(verifier.encode()).digest()
        params = dict(response_type="code", client_id=client["id"], redirect_uri=redirect, scope=scope,
                      state="state", code_challenge=base64.urlsafe_b64encode(digest).decode().rstrip("="),
                      code_challenge_method="S256")
        if nonce is not None:
            params["nonce"] = nonce
        silent = call("authorize?" + urlencode(dict(params, prompt="none")), [303])
        assert silent.startswith(redirect + "?") and parse_qs(urlsplit(silent).query)["error"] == ["interaction_required"]
        approval = dict(query=urlencode(params), user=user["id"], decision="approve")
        preview = call("consent", [200], data=dict(approval, decision="preview"))
        if preview.get("audience"):
            assert preview["audience"] == policy["audience"]
            call("consent", [400], data=approval)
            call("consent", [400], data=dict(approval, audience="https://wrong.example.org"))
            approval["audience"] = preview["audience"]
        if fields:
            assert preview["fields"] == fields
            call("consent", [400], data=approval)
            call("consent", [400], data=dict(approval, fields=["employee.secret"]))
            for invalid in ["openid oath:attributes", scope + " oath:attributes"]:
                call("authorize?" + urlencode(dict(params, scope=invalid)), [400])
            call("authorize?" + urlencode(dict(params, client_id="calendar", redirect_uri=CLIENTS[1]["redirectUri"])), [400])
            approval["fields"] = fields
            if preview.get("snapshot"):
                call("consent", [400], data=approval)
                approval["snapshot"] = True
        target = call("consent", [200], data=approval)["url"]
        code, = parse_qs(urlsplit(target).query)["code"]
        return dict(grant_type="authorization_code", client_id=client["id"], code=code,
                    code_verifier=verifier, redirect_uri=redirect)

    nonce = secrets.token_urlsafe(32)
    with running(directory, port, dict(env, OATH_OIDC_KEY_FILE=str(first))):
        keys = call("jwks", [200])["keys"]
        assert len(keys) == 1 and set(keys[0]) == {"kid", "use", "alg", "kty", "n", "e"}
        form = grant("openid", nonce)
        # Signing failure must roll back the exchange, including code consumption.
        hidden = first.with_suffix(".hidden")
        first.rename(hidden)
        call("token", [503], form=form)
        hidden.rename(first)
        old = call("token", [200], form=form)
        verify_token(old, keys, origin, user, nonce)
        assert call("userinfo", [200], bearer=old["access_token"]) == {"sub": user["id"]}
        call("profile", [401], bearer=old["access_token"])
        call("userinfo", [401], bearer=old["id_token"])
        call("userinfo", [401], bearer=old["refresh_token"])
        refresh = dict(grant_type="refresh_token", client_id="notes", refresh_token=old["refresh_token"])
        call("token", [400], form=dict(refresh, scope="openid profile"))
        pending = grant("profile openid")

    with running(directory, port, dict(env, OATH_OIDC_KEY_FILE=str(second))):
        rotated = call("jwks", [200])["keys"]
        assert len(rotated) == 2 and rotated[1] == keys[0] and rotated[0]["kid"] != keys[0]["kid"]
        verify_token(old, rotated, origin, user, nonce)
        new = call("token", [200], form=pending)
        verify_token(new, rotated[:1], origin, user, None)
        assert call("userinfo", [200], bearer=new["access_token"]) == {"sub": user["id"], "name": user["name"]}
        refreshed = call("token", [200], form=refresh)
        assert refreshed["scope"] == "openid" and "id_token" not in refreshed
        call("userinfo", [401], bearer=old["access_token"])
        call("userinfo", [200], bearer=refreshed["access_token"])

    from migrations import command
    fields = ["employee.level"]
    schema = dict(kind="employee", fields=[dict(name="level", kind="integer"), dict(name="secret")])
    custom = dict(config, plugins=dict(subjects=[schema]),
                  oauthClients=[dict(CLIENTS[0], subjectFields=fields), CLIENTS[1]])
    payload = Path(directory, "claims.json")
    payload.write_text(json.dumps(dict(kind="employee", properties=dict(level=3, secret="private"))))
    for invalid in [fields * 2, ["employee.missing"]]:
        settings.write_text(json.dumps(dict(custom, oauthClients=[dict(CLIENTS[0], subjectFields=invalid)])))
        command(directory, env, "migrate", success=False)
    settings.write_text(json.dumps(custom))
    command(directory, env, "subject", "set", "user", user["id"], payload.name)
    with running(directory, port, env):
        plain = call("token", [200], form=grant("profile"))
        assert "oath_attributes" not in call("profile", [200], bearer=plain["access_token"])
        oauth = call("token", [200], form=grant("profile oath:attributes", fields=fields))
        assert "id_token" not in oauth
        assert call("profile", [200], bearer=oauth["access_token"])["oath_attributes"] == {"employee.level": 3}
    settings.write_text(json.dumps(dict(custom, openidProvider=True)))
    with running(directory, port, dict(env, OATH_OIDC_KEY_FILE=str(second))):
        extended = call("token", [200], form=grant("oath:attributes profile openid", nonce, fields))
        verify_token(extended, rotated, origin, user, nonce)
        assert extended["scope"] == "openid profile oath:attributes"
        call("profile", [401], bearer=extended["access_token"])
        assert call("userinfo", [200], bearer=extended["access_token"])["oath_attributes"] == {"employee.level": 3}
        pair = call("token", [200], form=dict(grant_type="refresh_token", client_id="notes", refresh_token=extended["refresh_token"]))
        assert call("userinfo", [200], bearer=pair["access_token"])["oath_attributes"] == {"employee.level": 3}
        command(directory, env, "subject", "clear", "user", user["id"])
        assert call("userinfo", [200], bearer=pair["access_token"])["oath_attributes"] == {}
    settings.write_text(json.dumps(dict(custom, oauthClients=[dict(CLIENTS[0], subjectFields=["employee.secret"])])))
    with running(directory, port, env):
        call("profile", [401], bearer=oauth["access_token"])
        call("token", [400], form=dict(grant_type="refresh_token", client_id="notes", refresh_token=oauth["refresh_token"]))
    print("OAuth and OpenID attribute consent, live filtering and policy changes passed")
    settings.write_text(json.dumps(dict(config, openidProvider=True)))
    policy = dict(strategy="jwt", audience="https://api.example.org", lifetime="2m")
    clients = [dict(CLIENTS[0], accessTokens=policy, subjectFields=fields, jwtAttributes=True),
               dict(CLIENTS[1], accessTokens=dict(strategy="opaque", lifetime="90s"))]
    jwt_config = dict(custom, openidProvider=True, oauthClients=clients)
    settings.write_text(json.dumps(dict(jwt_config, openidProvider=False)))
    command(directory, env, "migrate", success=False)
    settings.write_text(json.dumps(jwt_config))

    command(directory, env, "subject", "set", "user", user["id"], payload.name)

    def check_access(pair, public):
        header, claims = verify_signature(pair["access_token"], public)
        assert header["typ"] == "at+jwt"
        assert claims["iss"] == origin and claims["aud"] == policy["audience"]
        assert claims["sub"] == user["id"] and claims["client_id"] == "notes"
        assert claims["scope"] == pair["scope"] and claims["exp"] - claims["iat"] == pair["expires_in"] == 120
        assert set(claims) == {"iss", "aud", "sub", "client_id", "scope", "iat", "exp", "jti"}
        assert pair["refresh_token"].startswith("oath_rt_")
        return claims["jti"]

    with running(directory, port, dict(env, OATH_OIDC_KEY_FILE=str(first))):
        opaque = call("token", [200], form=grant("profile", client=CLIENTS[1]))
        assert opaque["access_token"].startswith("oath_at_") and opaque["expires_in"] == 90
        assert call("profile", [200], bearer=opaque["access_token"])["client_id"] == "calendar"
        call("token", [400], form=dict(grant_type="refresh_token", client_id="notes", refresh_token=opaque["refresh_token"]))
        jwt = call("token", [200], form=grant("openid profile", nonce))
        verify_token(jwt, keys, origin, user, nonce)
        before = check_access(jwt, keys)
        call("userinfo", [401], bearer=jwt["id_token"])
        call("userinfo", [401], bearer=jwt["access_token"] + "x")
        assert call("userinfo", [200], bearer=jwt["access_token"])["sub"] == user["id"]
        snapshot = call("token", [200], form=grant("profile oath:attributes", fields=fields))
        _, data = verify_signature(snapshot["access_token"], keys)
        assert data["oath_attributes"] == {"employee.level": 3}
        command(directory, env, "subject", "clear", "user", user["id"])
        assert call("profile", [200], bearer=snapshot["access_token"])["oath_attributes"] == {}
        changed = call("token", [200], form=dict(grant_type="refresh_token", client_id="notes", refresh_token=snapshot["refresh_token"]))
        _, data = verify_signature(changed["access_token"], keys)
        assert data["oath_attributes"] == {}
        pending = grant("profile")
    with running(directory, port, dict(env, OATH_OIDC_KEY_FILE=str(second))):
        check_access(jwt, rotated)
        request = dict(grant_type="refresh_token", client_id="notes", refresh_token=jwt["refresh_token"])
        second.rename(hidden)
        try:
            call("token", [503], form=request)
        finally:
            hidden.rename(second)
        call("userinfo", [200], bearer=jwt["access_token"])
        fresh = call("token", [200], form=request)
        assert "id_token" not in fresh and fresh["refresh_token"] != jwt["refresh_token"]
        assert check_access(fresh, rotated[:1]) != before
        call("userinfo", [401], bearer=jwt["access_token"])
        call("userinfo", [200], bearer=fresh["access_token"])
        call("token", [400], form=request)
        call("userinfo", [401], bearer=fresh["access_token"])
        # Offline verification still succeeds after online replay revocation.
        check_access(fresh, rotated)
        plain = call("token", [200], form=pending)
        check_access(plain, rotated[:1])
        assert "id_token" not in plain
        call("profile", [200], bearer=plain["access_token"])
        call("revoke", [200], form=dict(client_id="notes", token=plain["access_token"]))
        call("profile", [401], bearer=plain["access_token"])
        stale = grant("profile")
    settings.write_text(json.dumps(dict(config, openidProvider=True)))
    with running(directory, port, dict(env, OATH_OIDC_KEY_FILE=str(second))):
        call("token", [400], form=stale)
    print("JWT access, independent signatures, key rollover, rollback, revocation and replay passed")
    Path(str(first)+".jwks.json").write_bytes(Path(str(second)+".jwks.json").read_bytes())
    rejected = subprocess.run([HERE.parents[1] / "bin/oath", "serve", "--config", "test.json"],
                              cwd=directory, env=dict(env, OATH_OIDC_KEY_FILE=str(first)), timeout=5, capture_output=True)
    assert rejected.returncode != 0 and b"InvalidSigningKey" in rejected.stderr + rejected.stdout
    settings.write_text(json.dumps(config))
    print("OpenID rollover, independent signatures, scope isolation and signing failure rollback passed")
