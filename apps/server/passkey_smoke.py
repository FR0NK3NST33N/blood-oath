"""Exercise the native server with an independent software ES256 authenticator."""
import base64
import hashlib
import json
import secrets
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory


def encoded(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def check_passkeys(request, port, owner, totp):
    prefix = "/api/auth/passkeys/"
    origin = f"http://localhost:{port}"
    rp_hash = hashlib.sha256(b"localhost").digest()
    credential = secrets.token_bytes(32)
    key_id = encoded(credential)

    def options(kind, cookie=""):
        flow, raw = request(port, prefix + kind + "/options", 200, cookie, {})
        assert flow.startswith("__Host-oath-passkey=")
        data = json.loads(raw)
        assert data["rpId"] == "localhost"
        return flow, data

    def client(kind, challenge, site=origin):
        return json.dumps({"type": "webauthn." + kind, "origin": site,
                           "challenge": challenge, "crossOrigin": False}).encode()

    with TemporaryDirectory() as folder:
        pem = str(Path(folder, "credential.pem"))
        subprocess.run(["openssl", "ecparam", "-name", "prime256v1", "-genkey", "-noout",
                        "-out", pem], check=True, timeout=5)
        public = subprocess.check_output(["openssl", "pkey", "-in", pem, "-pubout",
                                          "-outform", "DER"], timeout=5)[-65:]
        assert public[0] == 4
        cose = bytes.fromhex("a5010203262001215820") + public[1:33] + bytes.fromhex("225820") + public[33:]
        auth = rp_hash + b"\x45" + bytes(20) + len(credential).to_bytes(2, "big") + credential + cose
        obj = b"\xa3\x63fmt\x64none\x67attStmt\xa0\x68authData\x58" + bytes([len(auth)]) + auth
        flow, data = options("register", owner)
        user = data["user"]
        registration = dict(id=key_id, label="Test key", attestationObject=encoded(obj),
                            clientDataJSON=encoded(client("create", data["challenge"])))
        register = prefix + "register/verify"
        request(port, register, 401, flow, registration)
        request(port, register, 204, owner + "; " + flow, registration)
        request(port, register, 401, owner + "; " + flow, registration)
        flow, data = options("register", owner)
        assert data["exclude"][0]["id"] == key_id
        registration["clientDataJSON"] = encoded(client("create", data["challenge"]))
        request(port, register, 409, owner + "; " + flow, registration)

        def assertion(counter, flags=5, site=origin, rp=rp_hash):
            flow, data = options("sign-in")
            assert data["user"] is None and not data["exclude"]
            raw = client("get", data["challenge"], site)
            auth = rp + bytes([flags]) + counter.to_bytes(4, "big")
            sig = subprocess.check_output(["openssl", "dgst", "-sha256", "-sign", pem],
                                          input=auth + hashlib.sha256(raw).digest(), timeout=5)
            return flow, dict(id=key_id, userHandle=user["id"], authenticatorData=encoded(auth),
                              clientDataJSON=encoded(raw), signature=encoded(sig))

        verify = prefix + "sign-in/verify"
        for bad in [{"flags": 1}, {"flags": 4}, {"flags": 13}, {"site": "https://wrong.example"},
                    {"rp": bytes(32)}]:
            flow, proof = assertion(1, **bad)
            request(port, verify, 401, flow, proof)
        flow, proof = assertion(1)
        request(port, verify, 401, flow, dict(proof, userHandle="wrong"))
        flow, proof = assertion(1)
        request(port, verify, 401, flow, dict(proof, signature=encoded(bytes(72))))
        request(port, verify, 401, flow, proof)
        # A real signature from a different challenge cannot validate a new one.
        previous = proof
        flow, proof = assertion(0)
        request(port, verify, 401, flow, dict(proof, signature=previous["signature"]))
        # Some synced authenticators never increment a counter.
        for _ in range(2):
            flow, proof = assertion(0)
            request(port, verify, 200, flow, proof)
        flow, proof = assertion(1)
        login, raw = request(port, verify, 200, flow, proof)
        assert login.startswith("__Host-oath=") and json.loads(raw)["user"] == user
        request(port, verify, 401, flow, proof)
        flow, proof = assertion(1)
        request(port, verify, 401, flow, proof)
        listed = json.loads(request(port, prefix + "list", 200, owner)[1])
        assert listed[0]["last_used"] > 0 and "point" not in listed[0]
        _, setup = request(port, "/api/auth/mfa/setup", 200, owner, {"code": ""})
        _, recovery = request(port, "/api/auth/mfa/confirm", 200, owner, {"code": totp(json.loads(setup)["secret"])})
        codes = json.loads(recovery)["codes"]
        flow, proof = assertion(2)
        mfa, raw = request(port, verify, 202, flow, proof)
        assert mfa.startswith("__Host-oath-mfa=") and json.loads(raw)["mfaRequired"]
        device, _ = request(port, "/api/auth/mfa/verify", 200, mfa, {"code": codes[0]})
        flow, proof = assertion(3)
        pending, _ = request(port, verify, 202, flow, proof)
        flow, proof = assertion(4)
        request(port, prefix + "remove", 204, owner, {"id": key_id})
        request(port, verify, 401, flow, proof)
        request(port, "/api/auth/mfa/verify", 401, pending, {"code": codes[1]})
        assert json.loads(request(port, "/api/auth/get-session", 200, device)[1]) is None
        assert json.loads(request(port, prefix + "list", 200, owner)[1]) == []
        assert json.loads(request(port, "/api/auth/get-session", 200, login)[1]) is None
    print("Passkey registration, signed assertions, rejection, replay, MFA and removal passed")
