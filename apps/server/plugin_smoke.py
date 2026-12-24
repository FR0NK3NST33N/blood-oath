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
    _, token = admin("key", "create", owner, "reports:read").split()
    status(folder, env, 2, "current")
    with running(folder, port, env):
        assert json.loads(request(port, "/api/auth/get-api-key", 200, bearer=token)[1])
    select()
    with running(folder, port, env):
        request(port, "/api/auth/get-api-key", 404, bearer=token)
    select(apiKeys=True)
    with running(folder, port, env):
        assert json.loads(request(port, "/api/auth/get-api-key", 200, bearer=token)[1])
    select(services=True)
    admin("service", "disable", owner)
    select(apiKeys=True)
    with running(folder, port, env):
        assert json.loads(request(port, "/api/auth/get-api-key", 200, bearer=token)[1]) is None
    print("Plugin dependencies, CLI, routes, retained records and revocation passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        check_plugins(directory, {k: v for k, v in os.environ.items() if not k.startswith("OATH_")})
