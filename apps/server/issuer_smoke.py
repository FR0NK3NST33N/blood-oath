"""Exercise the public-client issuer over HTTP against both database adapters."""
import base64
import hashlib
import json
import secrets
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from urllib.parse import parse_qs, urlencode, urlsplit

CLIENTS = [{"id": name, "name": name.title(), "redirectUri": f"https://{name}.example.org/cb"}
           for name in ("notes", "calendar")]


def issuer_requests(port, cookie):
    origin = f"http://localhost:{port}"

    def call(path, expected, *, form=None, data=None, bearer=None, source=origin):
        headers = {"Host": f"localhost:{port}"}
        body = None
        if data is not None:
            headers.update({"Cookie": cookie, "Origin": source, "Content-Type": "application/json"})
            body = json.dumps(data)
        if form is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
            body = urlencode(form)
        if bearer:
            headers["Authorization"] = "Bearer " + bearer
        conn = HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.request("GET" if body is None else "POST", "/oauth/" + path, body, headers)
            res = conn.getresponse()
            raw = res.read()
            assert res.status in expected, (path.split("?")[0], res.status, expected)
            assert res.getheader("Cache-Control") == "no-store"
            if res.status == 303:
                return res.getheader("Location")
            assert not res.getheader("Location")
            return json.loads(raw) if raw else None
        finally:
            conn.close()

    return call


def check_issuer(port, cookie, user):
    origin = f"http://localhost:{port}"
    redirect = CLIENTS[0]["redirectUri"]
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    params = dict(response_type="code", client_id="notes", redirect_uri=redirect, scope="profile",
                  state="saved & state", code_challenge=challenge, code_challenge_method="S256")
    query = urlencode(params)

    call = issuer_requests(port, cookie)
    location = call("authorize?" + query, [303])
    assert location.startswith("/auth#oauth=") and parse_qs(urlsplit(location).fragment)["oauth"] == [query]
    for change in [dict(redirect_uri=redirect + "/"), dict(client_id="unknown"), dict(scope="openid"),
                   dict(code_challenge_method="plain"), dict(code_challenge=""), dict(state="")]:
        call("authorize?" + urlencode({**params, **change}), [400])
    call("authorize?" + query + "&client_id=notes", [400])
    approval = dict(query=query, user=user["id"], decision="approve")
    call("consent", [403], data=approval, source="https://other.example.org")
    call("consent", [403], data=dict(approval, user="someone-else"))
    denied = call("consent", [200], data=dict(approval, decision="deny"))
    assert parse_qs(urlsplit(denied["url"]).query)["error"] == ["access_denied"]

    def grant():
        target = call("consent", [200], data=approval)["url"]
        assert target.startswith(redirect + "?")
        values = parse_qs(urlsplit(target).query)
        assert values["state"] == [params["state"]] and values["iss"] == [origin]
        return dict(grant_type="authorization_code", client_id="notes", code=values["code"][0],
                    code_verifier=verifier, redirect_uri=redirect)

    def refresh(pair):
        return dict(grant_type="refresh_token", client_id="notes", refresh_token=pair["refresh_token"])

    def profile(pair, status):
        return call("profile", [status], bearer=pair["access_token"])

    exchange = grant()
    for change in [dict(code_verifier="z"*64), dict(redirect_uri=redirect+"/"),
                   dict(client_id="calendar", redirect_uri=CLIENTS[1]["redirectUri"])]:
        assert call("token", [400], form={**exchange, **change})["error"] == "invalid_grant"
    first = call("token", [200], form=exchange)
    assert first["expires_in"] == 300 and first["token_type"] == "Bearer"
    assert profile(first, 200) == dict(sub=user["id"], name=user["name"], client_id="notes", iss=origin)
    call("token", [400], form=exchange)
    profile(first, 401)
    call("token", [400], form=refresh(first))

    first = call("token", [200], form=grant())
    second = call("token", [200], form=refresh(first))
    profile(first, 401)
    profile(second, 200)
    call("token", [400], form=refresh(first))
    profile(second, 401)
    call("token", [400], form=refresh(second))

    first = call("token", [200], form=grant())
    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = list(pool.map(lambda _: call("token", [200, 400], form=refresh(first)), range(2)))
    winner, = [r for r in attempts if "access_token" in r]
    profile(winner, 401)
    for field in ("access_token", "refresh_token"):
        pair = call("token", [200], form=grant())
        call("revoke", [200], form=dict(client_id="calendar", token=pair[field]))
        profile(pair, 200)
        for _ in range(2):
            call("revoke", [200], form=dict(client_id="notes", token=pair[field]))
        profile(pair, 401)
        call("token", [400], form=refresh(pair))
    active = call("token", [200], form=grant())

    def after_logout():
        profile(active, 401)
        call("token", [400], form=refresh(active))
        print("OAuth PKCE, consent, grant binding, concurrent rotation, replay, revocation and logout passed")
    return after_logout
