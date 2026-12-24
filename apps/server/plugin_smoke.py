"""Check plugin lifecycle on a disposable installation across restarts."""
import json
import os
from pathlib import Path
import tempfile

from migrations import command, status
from resilience import configure
from smoke import request, running


def check_plugins(directory, env, postgres=False):
    folder = Path(directory, "plugins")
    port = configure(folder, Path(directory, "plugins.db"))
    path = folder / "test.json"
    config = json.loads(path.read_text())
    del config["google"], config["github"]
    if postgres:
        del config["database"]
        config["databaseDriver"] = "postgres"

    def select(**plugins):
        path.write_text(json.dumps(dict(config, plugins=plugins)))

    def admin(*args, success=True):
        return command(folder, env, *args, success=success).stdout.strip()

    def disabled(*args):
        assert "PluginDisabled" in command(folder, env, *args, success=False).stderr

    select()
    disabled("service", "create", "blocked")
    with running(folder, port, env):
        request(port, "/api/auth/get-api-key", 404)
        request(port, "/api/auth/get-subject", 404)
        request(port, "/api/auth/get-session", 200)

    status(folder, env, 2, "current")
    select(services=True)
    status(folder, env, 2, "pending")
    disposable = admin("service", "create", "Disposable")
    admin("service", "disable", disposable)
    owner = admin("service", "create", "Indexer")
    disabled("key", "create", owner, "reports:read")
    with running(folder, port, env):
        request(port, "/api/auth/get-subject", 200)
        request(port, "/api/auth/get-api-key", 404)

    select(apiKeys=True)
    status(folder, env, 2, "pending")
    revoked_id, revoked = admin("key", "create", owner, "reports:read").split()
    admin("key", "revoke", revoked_id)
    _, token = admin("key", "create", owner, "reports:read").split()
    status(folder, env, 2, "current")
    with running(folder, port, env):
        assert json.loads(request(port, "/api/auth/get-api-key", 200, bearer=token)[1])
        assert json.loads(request(port, "/api/auth/get-api-key", 200, bearer=revoked)[1]) is None
    select()
    with running(folder, port, env):
        request(port, "/api/auth/get-api-key", 404, bearer=token)
    select(apiKeys=True)
    with running(folder, port, env):
        assert json.loads(request(port, "/api/auth/get-api-key", 200, bearer=token)[1])
        assert json.loads(request(port, "/api/auth/get-api-key", 200, bearer=revoked)[1]) is None
    select(services=True)
    admin("service", "disable", owner)
    select(apiKeys=True)
    with running(folder, port, env):
        assert json.loads(request(port, "/api/auth/get-api-key", 200, bearer=token)[1]) is None
    schema = {"kind": "employee", "fields": [{"name": "teamId"}, {"name": "level", "kind": "integer"},
                                             {"name": "active", "kind": "boolean", "required": False}]}
    machine = {"kind": "worker", "source": "service", "fields": [{"name": "region"}]}
    select(subjects=[schema, machine])
    payload = folder / "attributes.json"
    route = "/api/auth/get-identity"
    with running(folder, port, env):
        request(port, route, 401)
        cookie, body = request(port, "/api/auth/sign-up/email", 200, data={
            "name": "Ada", "email": "ada@example.org", "password": "example password"})
        uid = json.loads(body)["user"]["id"]
        assert json.loads(request(port, route, 200, cookie)[1])["attributes"] is None
        attrs = {"kind": "employee", "properties": {"teamId": "T1", "level": 3, "active": False}}
        def assign(data, ok):
            payload.write_text(json.dumps(data))
            admin("subject", "set", "user", uid, payload.name, success=ok)
        assign(attrs, True)
        for bad in [{"teamId": "T1"}, {"level": "3", "teamId": "T1"},
                    {"teamId": "T1", "level": 3, "admin": True}]:
            assign({"kind": "employee", "properties": bad}, False)
        assign({"kind": "worker", "properties": {"region": "EU"}}, False)
        assert json.loads(request(port, route, 200, cookie)[1]) == {
            "subject": {"kind": "user", "id": uid, "name": "Ada"}, "attributes": attrs}
        assert "attributes" not in json.loads(request(port, "/api/auth/get-subject", 200, cookie)[1])
        worker = admin("service", "create", "Queue")
        bearer = admin("service", "issue", worker)
        worker_attrs = {"kind": "worker", "properties": {"region": "EU"}}
        payload.write_text(json.dumps(worker_attrs))
        admin("subject", "set", "service", worker, payload.name)
        assert json.loads(request(port, route, 200, bearer=bearer)[1])["attributes"] == worker_attrs
        request(port, route, 401, cookie, bearer=bearer)
        admin("service", "disable", worker)
        request(port, route, 401, bearer=bearer)
    select(subjects=[machine])
    with running(folder, port, env):
        request(port, route, 503, cookie)
        admin("subject", "clear", "user", uid)
        assert json.loads(request(port, route, 200, cookie)[1])["attributes"] is None
    select()
    with running(folder, port, env):
        request(port, route, 404)
    print("Subject provisioning, isolation, schema changes, disable and clearing passed")
    print("Plugin dependencies, CLI, routes, retained records and revocation passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        check_plugins(directory, {k: v for k, v in os.environ.items() if not k.startswith("OATH_")})
