"""Audit staged source and reachable Git history, then create reproducible release ZIPs."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
VERSION = json.loads((ROOT / "plugin/plugin.json").read_text())["version"]
PREFIX = "HaGemDex-" + VERSION
PATTERNS = {
    "home": rb"(?i)(?:/(?:home|users)/[^/\s]+/|[a-z]:[\\/]+users[\\/]+[^/\\\s]+[\\/])",
    "key": rb"(?:sk-[A-Za-z0-9_-]{24,}|gh[pousr]_[A-Za-z0-9]{32,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|AKIA[A-Z0-9]{16})",
    "session": rb"(?i)\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b",
    "credential": rb"(?i)(?:bearer\s+[A-Za-z0-9._-]{30,}|(?:password|api_key|access_token)\s*[:=]\s*['\"][^'\"]{12,})",
    "email": rb"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}\b",
}
BLOCKED = {".db", ".log", ".sqlite3", ".sqlite", ".map", ".jsonl", ".pyc", ".zip", ".pem", ".key", ".lock"}
TOP = {"assets", "docs", "frontend", "licenses", "plugin", "scripts", "tests", ".github"}
FILES = {
    "README.md",
    "README.zh-CN.md",
    "LICENSE",
    "PRIVACY.md",
    "THIRD_PARTY_NOTICES.md",
    "AGENTS.md",
    "SECURITY.md",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
    "install.sh",
    "install.py",
    "install.ps1",
    ".gitignore",
    ".gitattributes",
}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def check(name, data):
    path = Path(name)
    if (name not in FILES and path.parts[0] not in TOP) or path.is_absolute() or ".." in path.parts:
        raise ValueError("Unlisted path: " + name)
    if path.suffix.lower() in BLOCKED or any(
        x in {".git", "node_modules", "__pycache__", "auth.json", "config.toml"} or x.startswith(".env")
        for x in path.parts
    ):
        raise ValueError("Local artifact: " + name)
    for token in os.getenv("HGD_PRIVATE_MARKERS", "").split("|"):
        if token and token.lower() in name.lower():
            raise ValueError("Private marker in filename")
    if path.suffix == ".png":
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Invalid PNG: " + name)
        i = 8
        while i < len(data):
            kind = data[i + 4 : i + 8]
            if kind in (b"tEXt", b"zTXt", b"iTXt", b"eXIf", b"tIME"):
                raise ValueError("Image metadata: " + name)
            i += 12 + int.from_bytes(data[i : i + 4], "big")
        return
    data.decode("utf-8")
    # Zod includes the nil and max UUID constants in its validation regex.
    if name == "plugin/board.html":
        for digit in (b"0", b"f"):
            data = data.replace(b"-".join(digit * n for n in (8, 4, 4, 4, 12)), b"")
    data = re.sub(rb"[\w.+-]+@users\.noreply\.github\.com\b", b"noreply", data)
    data = data.replace(b"contributors" + b"@hagemdex.invalid", b"anonymous")
    for reason, pattern in PATTERNS.items():
        if reason == "email" and (name.startswith("licenses/") or "LICENSE" in path.name):
            continue
        if re.search(pattern, data):
            raise ValueError(reason + " match in " + name)
    for token in os.getenv("HGD_PRIVATE_MARKERS", "").split("|"):
        if token and token.lower().encode() in data.lower():
            raise ValueError("Private marker in " + name)


def audit():
    if not (ROOT / ".git").exists():
        raise ValueError("Run inside a standalone HaGemDex Git checkout.")
    names = git("ls-files", "-z").decode().strip("\0").split("\0")
    source = {}
    for name in names:
        p = ROOT / name
        if p.is_symlink():
            raise ValueError("Symlink: " + name)
        source[name] = p.read_bytes()
        check(name, source[name])
        indexed = git("show", ":" + name)
        if indexed != source[name]:
            raise ValueError("Unstaged changes: " + name)
    seen = set()
    commits = git("rev-list", "--all").decode().splitlines()
    for rev in commits:
        data = git("cat-file", "commit", rev)
        check("README.md", data)
        for entry in git("ls-tree", "-rz", rev).split(b"\0"):
            if not entry:
                continue
            meta, name = entry.split(b"\t", 1)
            key = (meta.split()[-1], name)
            if key not in seen:
                check(name.decode(), git("cat-file", "blob", key[0].decode()))
                seen.add(key)
    print(
        "Privacy scan passed:",
        len(source),
        "files,",
        len(commits),
        "commits,",
        len(seen),
        "historical entries",
    )
    return source


def bundle(source, kind):
    target = DIST / (PREFIX + "-" + kind + ".zip")
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for name, data in sorted(source.items()):
            if kind == "install" and (
                name.startswith(("tests/", "scripts/", ".github/", "frontend/"))
                or name in {".gitignore", ".gitattributes"}
            ):
                continue
            info = zipfile.ZipInfo(PREFIX + "/" + name, (2026, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (0o100755 if name == "install.sh" else 0o100644) << 16
            z.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(target) as z:
        for entry in z.namelist():
            name = entry.split("/", 1)[1]
            data = z.read(entry)
            check(name, data)
            if data != source[name]:
                raise ValueError("Archive mismatch")
    print(target.name, len(z.namelist()), "entries verified")
    return hashlib.sha256(target.read_bytes()).hexdigest() + "  " + target.name


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    source = audit()
    if not args.check:
        DIST.mkdir(exist_ok=True)
        checksums = [bundle(source, k) for k in ("install", "source")]
        (DIST / "SHA256SUMS").write_bytes(("\n".join(checksums) + "\n").encode())
