"""Run the documented library quick start outside the Oath workspace."""
import argparse
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def check(ref):
    guide = (ROOT / "docs/embedded.md").read_text()
    files = dict(re.findall(r"^```blood ([\w.]+)\n(.*?)^```$", guide, re.M | re.S))
    expected = re.search(r"^```text Output\n(.*?)^```$", guide, re.M | re.S)[1]
    command = re.search(r"^```sh\n(blood pkg add .*?)\n```$", guide, re.M | re.S)
    if not command or command[1] not in (ROOT / "README.md").read_text():
        raise SystemExit("The README and embedded guide must show the same installation command")
    args = shlex.split(command[1].replace("\\\n", " "))
    if ref:
        args[3] = args[3].split("@")[0] + "@" + ref

    with tempfile.TemporaryDirectory() as root:
        subprocess.run(["blood", "new", "hello"], cwd=root, check=True)
        app = Path(root) / "hello"
        (app / "package.blood").write_text(files["package.blood"])
        subprocess.run(args, cwd=app, check=True)
        (app / "main.blood").write_text(files["main.blood"])
        (app / "main_tests.blood").write_text(files["main_tests.blood"])

        if subprocess.check_output(["blood", "run"], cwd=app, text=True) != expected:
            raise SystemExit("blood run did not match the documented output")

        # Simulate a second checkout without the installer's .blood directory.
        clean = Path(root) / "restored"
        clean.mkdir()
        for name in ("package.blood", "package.lock", "main.blood", "main_tests.blood"):
            shutil.copyfile(app / name, clean / name)
        for step in (
            "pkg fetch",
            "pkg fetch --frozen",
            "check",
            "lint main.blood main_tests.blood",
            "test --engine native",
            "build -o ./hello",
        ):
            subprocess.run(["blood", *step.split()], cwd=clean, check=True)
        if (clean / "package.lock").read_bytes() != (app / "package.lock").read_bytes():
            raise SystemExit("Restoring the example changed its lockfile")
        output = subprocess.check_output(["./hello"], cwd=clean, text=True)
        if output != expected:
            raise SystemExit(f"Unexpected consumer output: {output!r}")
        print(output, end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ref", help="Test a public tag or full SHA instead of the documented pin")
    check(parser.parse_args().ref)
