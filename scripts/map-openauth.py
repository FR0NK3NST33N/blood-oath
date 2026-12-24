"""Prepare reviewable subject files for one trusted OpenAuth issuer and one Oath deployment."""
import argparse
import json
from pathlib import Path
import re
import shutil


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "Duplicate JSON key")
    return obj


def load(path):
    rows = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    require(isinstance(rows, list) and rows, "Expected a nonempty array")
    return rows


def identifier(value):
    require(isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.~-]{1,256}", value),
            "Expected a stable userID")
    return value


def prepare(args):
    names = [args.kind, *args.fields]
    require(all(re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,63}", n) for n in names)
            and args.kind not in ("user", "service") and "userID" not in args.fields
            and len(set(args.fields)) == len(args.fields) <= 32, "Invalid kind or field selection")
    links = {}
    targets = set()
    for row in load(args.links):
        require(isinstance(row, dict) and set(row) == {"userID", "oathUserId"}, "Invalid link")
        old, new = identifier(row["userID"]), row["oathUserId"]
        require(isinstance(new, str) and re.fullmatch("[a-f0-9]{32}", new), "Invalid Oath ID")
        require(old not in links and new not in targets, "Links must be one-to-one")
        links[old] = new
        targets.add(new)

    files = {}
    for row in load(args.subjects):
        require(isinstance(row, dict) and row.get("type") == "user" and
                isinstance(row.get("properties"), dict), "Expected user subjects")
        props = row["properties"]
        old = identifier(props.get("userID"))
        require(old in links, "Duplicate or unapproved subject")
        values = {}
        for field in args.fields:
            value = props.get(field)
            require((isinstance(value, str) and len(value.encode()) <= 512)
                    or isinstance(value, bool) or (type(value) is int and abs(value) < 2**53),
                    "Expected a string, boolean or safe integer for " + field)
            values[field] = value
        files[links.pop(old) + ".json"] = dict(kind=args.kind, properties=values)
    require(not links, "Missing subject for an approved link")
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("subjects", "links", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("kind")
    parser.add_argument("fields", nargs="+")
    args = parser.parse_args()
    try:
        files = prepare(args)
        args.output.mkdir(mode=0o700)
        try:
            for name, payload in files.items():
                with (args.output / name).open("x", encoding="utf-8") as out:
                    (args.output / name).chmod(0o600)
                    json.dump(payload, out)
        except BaseException:
            shutil.rmtree(args.output)
            raise
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Prepared {len(files)} subject files for review. No database changes.")


if __name__ == "__main__":
    main()
