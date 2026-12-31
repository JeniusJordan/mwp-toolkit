#!/usr/bin/env python3
"""read-and-log.py - print a workspace file and record that it was read.

Pure Python 3 standard library.
"""
import argparse
import json
import os
import re
import sys
import tempfile
import traceback
from datetime import datetime
from pathlib import Path


_root = None


def show(value):
    """Shorten paths for terminal messages only; stored logs are unchanged."""
    text = str(value)
    home = os.environ.get("USERPROFILE") or str(Path.home())
    root = _root or Path(os.environ.get("MWP_SRC_ROOT", "").strip() or Path.cwd())
    roots = [(root, None)]
    temp = os.environ.get("TEMP") or os.environ.get("TMP")
    if os.name != "nt":
        temp = temp or tempfile.gettempdir()
    if temp:
        roots.append((Path(temp), "%TEMP%"))
    roots.append((Path(home), "%USERPROFILE%"))

    rules = []
    for base, label in roots:
        for variant in dict.fromkeys([os.path.abspath(str(base)), str(Path(base).resolve())]):
            parts = [p for p in re.split(r"[\\/]+", variant) if p]
            if not parts:
                continue
            pattern = r"[\\/]+".join(re.escape(p) for p in parts)
            if variant.startswith("/"):
                pattern = "/" + pattern
            rules.append((pattern, label))
    if not rules:
        return text
    choices = "|".join("(?P<p%d>%s)" % (i, p) for i, (p, _) in enumerate(rules))
    pattern = r"(?:" + choices + r")(?![\w-]|\.\w)"

    def replace_in(segment, stop):
        rx = re.compile(pattern + r"(?P<tail>[\\/][^" + stop + r"]*)?", re.I)

        def replace(match):
            label = next(label for i, (_, label) in enumerate(rules) if match.group("p%d" % i) is not None)
            tail = re.sub(r"[\\/]+", "/", match.group("tail") or "").lstrip("/")
            if label is None:
                return tail or "."
            return label + ("/" + tail if tail else "")

        return rx.sub(replace, segment)

    # Quoted paths, such as those in traceback frames, can contain spaces.
    output = []
    for i, segment in enumerate(re.split(r'("[^"\r\n]*"|\'[^\'\r\n]*\')', text)):
        stop = re.escape(segment[0]) if i % 2 else r"""\s'"<>|"""
        output.append(replace_in(segment, stop))
    return "".join(output)


def main(argv=None):
    global _root
    p = argparse.ArgumentParser(description="Print a workspace file and log the read.")
    p.add_argument("path", help="File to read (relative paths: current directory first, then root)")
    p.add_argument("--agent", required=True, help="Name of the agent reading the file")
    p.add_argument("--task", default="", help="Optional task id")
    p.add_argument("--model", default=None, help="Optional model name")
    p.add_argument("--root", default=None,
                   help="Workspace root (default: MWP_SRC_ROOT or the current directory)")
    p.add_argument("--log-file", default=None,
                   help="JSONL log path (default: <root>/.mwp/agent-reads.log)")
    args = p.parse_args(argv)

    root = Path(args.root or os.environ.get("MWP_SRC_ROOT", "").strip() or Path.cwd()).resolve()
    _root = root
    target = Path(args.path.strip().strip('"'))
    if not target.is_absolute():
        cwd_target = Path.cwd() / target
        target = cwd_target if cwd_target.exists() else root / target
    try:
        data = target.read_bytes()
    except OSError as exc:
        print(f"error: cannot read {show(os.path.abspath(target))}: {exc.strerror or show(exc)}", file=sys.stderr)
        return 2

    full = target.resolve()
    try:
        logged_path = full.relative_to(root).as_posix()
    except ValueError:
        logged_path = full.as_posix()
    event = {
        "ts": datetime.now().astimezone().isoformat(timespec="seconds"),
        "agent": args.agent,
        "action": "read",
        "path": logged_path,
        "task": args.task,
    }
    if args.model:
        event["model"] = args.model
    log = Path(args.log_file) if args.log_file else root / ".mwp" / "agent-reads.log"
    try:
        log.parent.mkdir(parents=True, exist_ok=True)
        with open(log, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n")
    except OSError as exc:
        detail = f"{exc.strerror}: {show(os.path.abspath(log))}" if exc.strerror else show(exc)
        print(f"warning: could not log read: {detail}", file=sys.stderr)

    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        sys.stderr.write(show(traceback.format_exc()))
        sys.exit(1)
