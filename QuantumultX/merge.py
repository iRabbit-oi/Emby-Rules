"""Offline merge. Use an original, unmodified private profile outside the repository."""
import argparse
from pathlib import Path
import json
import os
import re
import tempfile
from urllib.parse import urlsplit

TYPES = {"filter_remote", "rewrite_remote"}
OPT = re.compile(r"(?i)(?:^|,)\s*opt-parser\s*=\s*(true|false)\s*(?=,|$)")
HEADER = re.compile(r"\s*\[([\w-]+)\]\s*")
URL = re.compile(r"https://[a-zA-Z0-9.-]+/[a-zA-Z0-9._/-]+")
PUBLIC_ORIGINS = {"ddgksf2013.top", "raw.githubusercontent.com", "github.com"}


def owner(url):
    if not URL.fullmatch(url) or ".." in url or "//" in url[8:]:
        raise ValueError("Invalid public URL")
    parsed = urlsplit(url)
    path = parsed.path.strip("/").split("/")
    if parsed.hostname not in PUBLIC_ORIGINS:
        raise ValueError("New provider requires manual review")
    if parsed.hostname == "ddgksf2013.top":
        if len(path) < 2 or path[0] not in {"filter", "scripts", "rewrite"}:
            raise ValueError("Unexpected resource path")
        return (parsed.hostname, path[0])
    if len(path) < 4 or (parsed.hostname == "github.com" and path[2] != "raw"):
        raise ValueError("Not a raw project file")
    return ("github", path[0].lower(), path[1].lower())


def validate(data):
    if not isinstance(data, dict) or data.keys() != {"schema", "fixes"} or data["schema"] != 1:
        raise ValueError("Unsupported patch format")
    if not isinstance(data["fixes"], list) or len(data["fixes"]) > 256:
        raise ValueError("Invalid patch count")
    seen = set()
    for patch in data["fixes"]:
        if patch.keys() != {"section", "old", "new", "old_parser", "new_parser"}:
            raise ValueError("Unexpected patch fields")
        section, old, new = patch["section"], patch["old"], patch["new"]
        if section not in TYPES or owner(old) != owner(new):
            raise ValueError("Section or provider changed")
        if any(type(patch[k]) is not bool for k in ("old_parser", "new_parser")):
            raise ValueError("Parser flags must be boolean")
        key = (section, old, patch["old_parser"])
        if key in seen or (section, new, patch["new_parser"]) in seen or key == (section, new, patch["new_parser"]):
            raise ValueError("Repeated or circular patch")
        seen.add(key)


def merge(blob, data):
    validate(data)
    lines = blob.decode("utf-8").splitlines(keepends=True)
    sections, active, idx = set(), None, {}
    for n, line in enumerate(lines):
        header = HEADER.fullmatch(line.lstrip("\ufeff"))
        if header:
            active = header[1].lower()
            if active in sections:
                raise ValueError("Repeated section")
            sections.add(active)
        elif active in TYPES:
            match = re.match(r"^(\s*)(https://[^,\s]+)\s*,", line)
            if match:
                idx.setdefault((active, match[2]), []).append(n)
    if not TYPES.issubset(sections) or "policy" not in sections or "filter_local" not in sections:
        raise ValueError("Missing profile sections")
    count = 0
    for patch in data["fixes"]:
        section, old, new = patch["section"], patch["old"], patch["new"]
        key, target = (section, old), (section, new)
        places = idx.get(key, [])
        if len(places) != 1 or (old != new and idx.get(target)):
            continue
        n = places[0]
        line = lines[n]
        options = list(OPT.finditer(line))
        if len(options) != 1 or (options[0][1].lower() == "true") != patch["old_parser"]:
            continue
        if patch["old_parser"] != patch["new_parser"]:
            i, j = options[0].span(1)
            line = line[:i] + str(patch["new_parser"]).lower() + line[j:]
        lines[n] = line.replace(old, new, 1)
        idx[target] = idx.pop(key)
        count += 1
    return "".join(lines).encode("utf-8"), count


def write_private(dest, blob):
    fd, tmp = tempfile.mkstemp(dir=dest.parent, prefix=".qx-")
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(blob)
            out.flush()
            os.fsync(out.fileno())
        os.replace(tmp, dest)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--patch", type=Path, default=Path(__file__).with_name("fixes.json"))
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    if root.name == "QuantumultX":
        root = root.parent
    if (args.source.resolve() == args.output.resolve() or args.output.is_symlink()
            or root in args.output.resolve().parents
            or any((p / ".git").exists() for p in args.output.resolve().parents)):
        raise ValueError("Choose a separate private output outside the repository")
    data = json.loads(args.patch.read_text(encoding="utf-8"))
    result, count = merge(args.source.read_bytes(), data)
    write_private(args.output, result)
    print(f"Applied {count} reviewed fixes. Input preserved.")


if __name__ == "__main__":
    try:
        main()
    except Exception as err:
        raise SystemExit("Merge aborted. " + type(err).__name__) from None
