#!/usr/bin/env python3
"""scrub-check.py - scan a folder for personal data and secrets before publishing.

Pure Python 3 standard library.

Usage:
  scrub-check.py <folder> [--ignore <file>] [--private-terms <file>]

Prints one line per hit:  file:line:pattern
Exit 1 on any hit, 0 if the folder is clean, 2 on a usage error.

An optional private terms file, kept outside the scanned folder, lists extra
literal text to flag, one term per line (matches are case-insensitive).

Skips .git folders and binary files. An optional .scrubignore in <folder>
(or --ignore <file>) lists path globs to skip, one per line (# comments ok).
A line "path:pattern" or "path:line:pattern" allows only that pattern in that
file (optionally only on that line), e.g. README.md:3:email.
"""
import fnmatch
import os
import sys

SKIP_DIRS = {".git", "__pycache__", ".venv", "node_modules"}
BINARY_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip",
              ".7z", ".exe", ".dll", ".pyc", ".pdb", ".uasset", ".umap", ".blend",
              ".wav", ".mp3", ".mp4", ".woff", ".woff2", ".ttf"}

UUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"

import re

# (pattern name, compiled regex). Order is the report order.
PATTERNS = [
    ("windows-user-path", re.compile(r"[A-Za-z]:[\\/]+Users[\\/]+[^\\/\s\"'<>|]+", re.I)),
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("uuid", re.compile(r"\b" + UUID + r"\b")),
    ("cursor-store-path", re.compile("/" + "cursor/stores/", re.I)),
    ("cloud-agent-id", re.compile(r"\bbc" + r"-[A-Za-z0-9][A-Za-z0-9-]{5,}\b")),
    ("github-token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}|\bgithub_pat_[A-Za-z0-9_]{20,}")),
    ("sk-key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}")),
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("secret-assignment", re.compile(r"(?i)\b(?:api[_-]?key|token|secret|password)\b\s*[:=]\s*[\"']?([A-Za-z0-9_\-./+]{16,})")),
]


def load_ignore(folder, extra):
    globs = []
    paths = [os.path.join(folder, ".scrubignore")] + ([extra] if extra else [])
    for p in paths:
        if os.path.isfile(p):
            with open(p, encoding="utf-8", errors="replace") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#"):
                        globs.append(line.replace("\\", "/"))
    return globs


def split_rules(entries):
    """Split ignore entries into path globs and narrow (path, line, pattern) allows."""
    globs, allows = [], []
    names = {p for p, _ in PATTERNS} | {"env-file"}
    for e in entries:
        parts = e.split(":")
        if len(parts) >= 2 and parts[-1] in names:
            path = parts[0]
            line = None
            if len(parts) == 3 and parts[1].isdigit():
                line = int(parts[1])
            elif len(parts) != 2:
                globs.append(e)
                continue
            allows.append((path.replace("\\", "/"), line, parts[-1]))
        else:
            globs.append(e)
    return globs, allows


def allowed(rel, n, pname, allows):
    for path, line, pat in allows:
        if pat == pname and (rel == path or rel.split("/")[-1] == path) and (line is None or line == n):
            return True
    return False


def ignored(rel, globs):
    parts = rel.split("/")
    for g in globs:
        if fnmatch.fnmatch(rel, g) or fnmatch.fnmatch(parts[-1], g):
            return True
        if g.endswith("/") and (rel + "/").startswith(g):
            return True
    return False


def read_text(path):
    with open(path, "rb") as f:
        data = f.read()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    if b"\x00" in data[:8192]:
        return None
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def is_env_file(name):
    return name == ".env" or name.startswith(".env.")


def scan(folder, globs, allows=()):
    hits = []
    for root, dirs, files in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            full = os.path.join(root, name)
            rel = os.path.relpath(full, folder).replace("\\", "/")
            if ignored(rel, globs):
                continue
            if is_env_file(name):
                if not allowed(rel, 0, "env-file", allows):
                    hits.append((rel, 0, "env-file"))
            if os.path.splitext(name)[1].lower() in BINARY_EXT:
                continue
            try:
                text = read_text(full)
            except OSError:
                continue
            if text is None:
                continue
            for n, line in enumerate(text.splitlines(), 1):
                for pname, rx in PATTERNS:
                    for m in rx.finditer(line):
                        if allowed(rel, n, pname, allows):
                            continue
                        hits.append((rel, n, pname))
    return hits


def main(argv):
    import argparse
    from pathlib import Path

    p = argparse.ArgumentParser(description="Scan a folder for personal data and secrets before publishing.")
    p.add_argument("folder")
    p.add_argument("--ignore", help="Additional ignore file")
    p.add_argument("--private-terms", help="Text file outside the scanned folder, one private term per line")
    args = p.parse_args(argv[1:])
    if not os.path.isdir(args.folder):
        p.error(f"not a folder: {args.folder}")
    if args.private_terms:
        terms_path = Path(args.private_terms).resolve()
        folder_path = Path(args.folder).resolve()
        if terms_path == folder_path or folder_path in terms_path.parents:
            p.error("--private-terms must be outside the scanned folder")
        try:
            terms = terms_path.read_text(encoding="utf-8-sig").splitlines()
        except (OSError, UnicodeError) as exc:
            p.error(f"cannot read private terms file: {exc}")
        for term in terms:
            term = term.strip()
            if term and not term.startswith("#"):
                PATTERNS.append(("personal", re.compile(re.escape(term), re.I)))
        PATTERNS.append(("personal", re.compile(r"(?!)")))
    globs, allows = split_rules(load_ignore(args.folder, args.ignore))
    hits = scan(args.folder, globs, allows)
    for rel, n, pname in hits:
        print(f"{rel}:{n}:{pname}")
    files = len({h[0] for h in hits})
    print(f"# {len(hits)} hits in {files} files" if hits else "# clean: 0 hits", file=sys.stderr)
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
