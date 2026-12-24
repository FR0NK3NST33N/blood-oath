"""Build local release candidates from committed files. Never publish or create tags."""
import argparse
from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MODULE = "github.com/FR0NK3NST33N/blood-oath/clients/go"


def run(*args, cwd=None, **env):
    subprocess.run(args, check=True, cwd=cwd, env={**os.environ, **env})


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def version():
    text = Path("packages/oath/package.blood").read_text()
    value = re.search(r'^    version: "(\d+\.\d+\.\d+)"$', text, re.M)[1]
    versions = {
        "npm": json.loads(Path("clients/typescript/package.json").read_text())["version"],
        "Cargo": tomllib.loads(Path("clients/rust/Cargo.toml").read_text())["package"]["version"],
        "NuGet": ET.parse("clients/dotnet/BloodOath.csproj").findtext(".//Version"),
    }
    if set(versions.values()) != {value}:
        raise SystemExit(f"Expected SDK versions to match Blood {value}, got {versions}")
    return value


def host():
    machine = {"aarch64": "arm64", "arm64": "arm64", "x86_64": "x86_64"}[platform.machine()]
    system = {"Darwin": "macos", "Linux": "linux"}[platform.system()]
    return f"{system}-{machine}"


def archive(destination, files):
    # Normalize timestamps, uid/gid, ordering and modes without relying on GNU tar.
    with destination.open("wb") as stream, gzip.GzipFile(filename="", fileobj=stream, mode="wb", mtime=0) as gz:
        with tarfile.open(fileobj=gz, mode="w|", format=tarfile.USTAR_FORMAT) as tar:
            for name, source in sorted(files.items()):
                info = tarfile.TarInfo(name)
                info.mode = 0o755 if name.endswith("/oath") else 0o644
                info.size = source.stat().st_size
                with source.open("rb") as reader:
                    tar.addfile(info, reader)


def server_package(dest, binary, notices, target, release):
    name = f"blood-oath-{release}-{target}"
    files = {"oath": binary, "LICENSE": Path("LICENSE"), "SECURITY.md": Path("SECURITY.md"),
             "oidc-keygen.mjs": Path("apps/server/oidc-keygen.mjs"), "openid-provider.md": Path("docs/openid-provider.md")}
    for example in ("oath.example.json", "oath.postgres.example.json"):
        files[example] = Path("apps/server", example)
    for notice in ("LICENSE", "THIRD-PARTY-NOTICES.md", "UNICODE-LICENSE.txt"):
        files["blood/" + notice] = notices / notice
    with tempfile.TemporaryDirectory() as tmp:
        files["VERSION"] = Path(tmp, "VERSION")
        files["VERSION"].write_text(release+"\n")
        artifact = dest / (name+".tar.gz")
        archive(artifact, {f"{name}/{key}": source for key, source in files.items()})
        with tarfile.open(artifact) as tar:
            if set(tar.getnames()) != {f"{name}/{key}" for key in files}:
                raise SystemExit("Unexpected archive contents")
            tar.extractall(tmp, filter="data")
        extracted = Path(tmp, name)
        for key, source in files.items():
            if (extracted / key).read_bytes() != source.read_bytes():
                raise SystemExit(f"Archive verification failed for {key}")
        if target == host():
            run(extracted / "oath", "--help")


def contract(*args):
    run(sys.executable, "-B", "contracts/v1/check_client.py", *args)


def node_package(dest, release):
    sdk = Path("clients/typescript")
    run("npm", "ci", "--ignore-scripts", cwd=sdk)
    run("npm", "test", cwd=sdk)
    run("npm", "pack", "--ignore-scripts", "--pack-destination", dest, cwd=sdk)
    package = dest / f"blood-oath-{release}.tgz"
    app = Path("examples/node-api")
    run("npm", "ci", "--ignore-scripts", cwd=app)
    # Replace the development symlink with the tarball, keeping locked test dependencies.
    run("npm", "install", "--ignore-scripts", "--no-save", "--package-lock=false", package, cwd=app)
    installed = app / "node_modules/blood-oath"
    if installed.is_symlink() or not (installed / "dist/src/index.d.ts").is_file():
        raise SystemExit("Node example did not install the packed client")
    run("npm", "test", cwd=app)


def dotnet_package(dest, release):
    run("dotnet", "pack", "clients/dotnet", "-c", "Release", "-o", dest, "-warnaserror")
    app = Path("examples/aspnet-api")
    project = app / "Example.csproj"
    xml = ET.parse(project)
    ref = xml.find(".//ProjectReference")
    ref.tag = "PackageReference"
    ref.attrib = {"Include": "BloodOath", "Version": f"[{release}]"}
    xml.write(project)
    run("dotnet", "restore", project, "--source", dest, "--packages", dest.parent / "nuget-cache")
    run("dotnet", "build", project, "-c", "Release", "--no-restore", "-warnaserror")
    contract("dotnet", app / "bin/Release/net10.0/Example.dll")


def rust_package(dest, release):
    run("cargo", "package", "--locked", "-p", "blood-oath", "--no-verify")
    crate = f"blood-oath-{release}.crate"
    shutil.copyfile(Path("target/package", crate), dest / crate)
    # Rebuild the locked example with the crate's normalized manifest and packaged files only.
    Path("clients/rust").rename("rust-source")
    with tarfile.open(dest / crate) as tar:
        tar.extractall("clients", filter="data")
    Path("clients", crate.removesuffix(".crate")).rename("clients/rust")
    run("cargo", "build", "--locked", "-p", "oath-example")
    contract("target/debug/oath-example")


def go_package(dest, release, timestamp):
    sdk = Path("clients/go")
    if (sdk / "go.mod").read_text().splitlines()[0] != "module " + MODULE:
        raise SystemExit("Unexpected Go module path")
    tag = "v" + release
    # GOPROXY paths escape uppercase letters. Inside the module zip the path is literal.
    escaped = re.sub("[A-Z]", lambda m: "!" + m[0].lower(), MODULE)
    proxy = dest.parent / "go-proxy"
    directory = proxy / escaped / "@v"
    directory.mkdir(parents=True)
    (directory / "list").write_text(tag+"\n")
    (directory / (tag+".info")).write_text(json.dumps({"Version": tag, "Time": timestamp}))
    shutil.copyfile(sdk / "go.mod", directory / (tag+".mod"))
    with zipfile.ZipFile(directory / (tag+".zip"), "w") as z:
        for file in sorted(sdk.iterdir()):
            if file.name in {"LICENSE", "README.md", "go.mod", "go.sum"} or file.suffix == ".go":
                z.writestr(zipfile.ZipInfo(f"{MODULE}@{tag}/{file.name}"), file.read_bytes())
    artifact = dest / f"blood-oath-go-{release}.tar.gz"
    archive(artifact, {str(p.relative_to(proxy)): p for p in directory.iterdir()})
    with tarfile.open(artifact) as tar:
        tar.extractall("test-proxy", filter="data")
    app = Path("examples/go-api")
    run("go", "mod", "edit", "-dropreplace="+MODULE, f"-require={MODULE}@{tag}", cwd=app)
    env = dict(GOPROXY=Path("test-proxy").resolve().as_uri(), GONOSUMDB=MODULE,
               GONOPROXY="none", GOMODCACHE=str(dest.parent / "go-cache"), GOWORK="off")
    run("go", "mod", "download", MODULE, cwd=app, **env)
    run("go", "build", "-mod=readonly", "-o", "../../bin/oath-go", ".", cwd=app, **env)
    contract("bin/oath-go")


def container_package(dest, release, revision):
    import http.client
    import time

    tag = f"blood-oath:{release}-{revision[:12]}"
    run("docker", "build", "--label", "org.opencontainers.image.version="+release,
        "--label", "org.opencontainers.image.revision="+revision, "-t", tag, ".")
    arch = output("docker", "image", "inspect", "--format", "{{.Architecture}}", tag)
    target = "linux-" + {"amd64": "x86_64", "arm64": "arm64"}[arch]
    cid = output("docker", "run", "-d", "--rm", "-p", "127.0.0.1::8787",
                 "--tmpfs", "/data:uid=10001,gid=10001,mode=0700", tag)
    try:
        port = int(output("docker", "port", cid, "8787/tcp").rsplit(":", 1)[1])
        for _ in range(50):
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
            try:
                conn.request("GET", "/readyz")
                if conn.getresponse().status == 204:
                    break
            except (OSError, http.client.HTTPException):
                pass
            finally:
                conn.close()
            time.sleep(0.2)
        else:
            raise SystemExit("Image failed readiness check")
        if target != host():
            binary = dest.parent / "linux-oath"
            notices = dest.parent / "notices"
            run("docker", "cp", cid+":/usr/local/bin/oath", binary)
            run("docker", "cp", cid+":/usr/share/doc/blood-oath/blood", notices)
            server_package(dest, binary, notices, target, release)
    finally:
        subprocess.run(["docker", "stop", "--time", "3", cid])

    artifact = dest / f"blood-oath-{release}-image-{target}.tar.gz"
    with artifact.open("wb") as stream, gzip.GzipFile(filename="", fileobj=stream, mode="wb", mtime=0) as gz:
        with subprocess.Popen(["docker", "save", tag], stdout=subprocess.PIPE) as process:
            shutil.copyfileobj(process.stdout, gz)
            if process.wait():
                raise SystemExit("Docker export failed")
    with tarfile.open(artifact) as tar:
        manifest = json.load(tar.extractfile("manifest.json"))
        if not any(tag in entry["RepoTags"] for entry in manifest):
            raise SystemExit("Missing image tag in Docker export")
    return {"tag": tag, "platform": "linux/"+arch}


def build(dest, revision, timestamp, image):
    release = version()
    metadata = {"version": release, "commit": revision, "host": host(), "commitTime": timestamp}
    Path("bin").mkdir(exist_ok=True)
    run("blood", "pkg", "fetch")
    run("blood", "pkg", "fetch", "--frozen")
    run("blood", "build", "oathserver.main", "--release", "-o", "bin/oath", BLOOD_CPU="generic")
    run(sys.executable, "-B", "apps/server/smoke.py")
    server_package(dest, Path("bin/oath"), Path(shutil.which("blood")).resolve().parent, host(), release)
    if image:
        metadata["image"] = container_package(dest, release, revision)
    node_package(dest, release)
    dotnet_package(dest, release)
    go_package(dest, release, timestamp)
    rust_package(dest, release)
    (dest / "release.json").write_text(json.dumps(metadata, indent=2)+"\n")
    with (dest / "SHA256SUMS").open("w") as checksums:
        for file in sorted(dest.iterdir()):
            if file.name != "SHA256SUMS":
                with file.open("rb") as reader:
                    digest = hashlib.file_digest(reader, "sha256").hexdigest()
                checksums.write(f"{digest}  {file.name}\n")
    return release


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--no-image", action="store_true", help="Skip Docker and its Linux binary")
    mode.add_argument("--package-server", type=Path, metavar="BLOOD_NOTICES")
    args = parser.parse_args()
    os.chdir(ROOT)
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    if args.package_server:
        server_package(dist, Path("bin/oath"), args.package_server, host(), version())
        return

    revision = output("git", "rev-parse", "HEAD")
    epoch = int(output("git", "show", "-s", "--format=%ct", revision))
    timestamp = datetime.fromtimestamp(epoch, timezone.utc).isoformat().replace("+00:00", "Z")
    print(f"Packaging committed files at {revision}", flush=True)
    with tempfile.TemporaryDirectory(dir=dist) as tmp:
        snapshot = Path(tmp, "source")
        dest = Path(tmp, "artifacts")
        dest.mkdir()
        source = Path(tmp, "source.tar")
        run("git", "archive", "-o", source, revision)
        with tarfile.open(source) as tar:
            tar.extractall(snapshot, filter="data")
        try:
            os.chdir(snapshot)
            release = build(dest, revision, timestamp, not args.no_image)
        finally:
            os.chdir(ROOT)
        run("shasum", "-a", "256", "-c", "SHA256SUMS", cwd=dest)
        suffix = "-host" if args.no_image else ""
        result = dist / f"{release}-{revision[:12]}{suffix}"
        if result.exists():
            result = Path(tempfile.mkdtemp(prefix=result.name+"-", dir=dist))
        dest.rename(result)
        print(f"Verified local candidate in {result}")


if __name__ == "__main__":
    main()
