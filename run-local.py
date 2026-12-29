#!/usr/bin/env python3
"""run-local.py - run one local Ollama /api/generate request with GPU readings.

Pure Python 3 standard library; no venv or third-party dependencies.

Output:
  stdout: if --out is omitted, the model response text, then the one-line summary.
          if --out is given, only the one-line summary (response is written to the file).
  stderr: errors.
Exit code: 0 on success, non-zero on error.
"""
import argparse
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

API_URL = "http://localhost:11434/api/generate"
NVIDIA_SMI = [
    "nvidia-smi",
    "--query-gpu=name,temperature.gpu,memory.used,memory.free,utilization.gpu",
    "--format=csv,noheader",
]


def now_ct() -> str:
    # Laptop clock is set to Central Time; astimezone() records the local offset.
    return datetime.now().astimezone().isoformat(timespec="seconds")


def gpu_status() -> str:
    try:
        proc = subprocess.run(NVIDIA_SMI, capture_output=True, text=True, timeout=15)
    except FileNotFoundError:
        return "unavailable (nvidia-smi not found)"
    except subprocess.TimeoutExpired:
        return "unavailable (nvidia-smi timed out)"
    except OSError as exc:
        return f"unavailable (nvidia-smi failed: {exc})"
    if proc.returncode != 0:
        reason = (proc.stderr or proc.stdout or "").strip().splitlines()
        return "unavailable (nvidia-smi exit %d%s)" % (
            proc.returncode,
            ": " + reason[0] if reason else "",
        )
    out = " | ".join(line.strip() for line in proc.stdout.splitlines() if line.strip())
    return out or "unavailable (nvidia-smi returned no output)"


def read_text(path: str) -> str:
    # utf-8-sig strips a BOM if the file has one.
    return Path(path).read_text(encoding="utf-8-sig")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)



def _log_workspace_activity(action: str, path, model=None) -> None:
    """Best-effort activity log; never changes run-local.py behavior."""
    try:
        import importlib.util
        helper = Path(__file__).resolve().parent / "log-activity.py"
        spec = importlib.util.spec_from_file_location("log_activity", helper)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.log_activity(agent="ollama", action=action, path=str(path), model=model)
    except Exception:
        pass

def parse_keep_alive(value):
    if value is None:
        return None
    v = value.strip()
    try:
        return int(v)  # "0" -> 0
    except ValueError:
        pass
    try:
        return float(v)
    except ValueError:
        return v  # duration strings such as "5m"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="run-local.py",
        description="Run one local Ollama /api/generate request (stream: false) with "
        "before/after nvidia-smi readings. Standard library only.",
        epilog="Without --out, stdout gets the response text followed by the one-line "
        "summary. With --out, the response is written to that file (UTF-8, no BOM) and "
        "stdout gets only the one-line summary. Errors go to stderr with a non-zero exit.",
    )
    p.add_argument("--model", required=True, help="Ollama model name, e.g. qwen3.5:9b")
    pg = p.add_mutually_exclusive_group(required=True)
    pg.add_argument("--prompt", help="Prompt text")
    pg.add_argument("--prompt-file", help="Path to a UTF-8 prompt file")
    sg = p.add_mutually_exclusive_group()
    sg.add_argument("--system", help="Optional system prompt text")
    sg.add_argument("--system-file", help="Path to a UTF-8 system prompt file")
    p.add_argument("--out", help="Write the response text to this file (UTF-8, no BOM)")
    p.add_argument("--log", help="Append a run record (timestamp, model, timings, GPU) here")
    p.add_argument("--think", action="store_true", default=False,
                   help="Send think: true (default: think: false)")
    p.add_argument("--timeout", type=float, default=300.0,
                   help="HTTP timeout in seconds (default: 300)")
    p.add_argument("--keep-alive", default=None,
                   help="Optional keep_alive, e.g. 0 to unload right after the run, or 5m")
    p.add_argument("--url", default=API_URL, help=argparse.SUPPRESS)
    return p


def append_log(path: str, rec: dict) -> None:
    lp = Path(path)
    lp.parent.mkdir(parents=True, exist_ok=True)
    line = " ".join(f"{k}={v}" for k, v in rec.items())
    with open(lp, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(line + "\n")


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)

    try:
        prompt = args.prompt if args.prompt is not None else read_text(args.prompt_file)
        if args.prompt is None:
            _log_workspace_activity("read", args.prompt_file, args.model)
        system = args.system
        if args.system_file is not None:
            system = read_text(args.system_file)
            _log_workspace_activity("read", args.system_file, args.model)
    except (OSError, UnicodeDecodeError) as exc:
        print(f"error: could not read prompt/system file: {exc}", file=sys.stderr)
        return 2

    payload = {
        "model": args.model,
        "prompt": prompt,
        "stream": False,
        "think": bool(args.think),
    }
    if system is not None:
        payload["system"] = system
    ka = parse_keep_alive(args.keep_alive)
    if ka is not None:
        payload["keep_alive"] = ka

    gpu_before = gpu_status()
    started = now_ct()
    t0 = time.perf_counter()
    resp = None
    error = None
    try:
        req = urllib.request.Request(
            args.url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=args.timeout) as r:
            body = r.read().decode("utf-8")
        resp = json.loads(body)
        if isinstance(resp, dict) and resp.get("error"):
            error = f"Ollama error: {resp.get('error')}"
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", "replace").strip()
        except Exception:
            pass
        error = f"HTTP {exc.code} from {args.url}{': ' + detail if detail else ''}"
    except urllib.error.URLError as exc:
        error = f"could not reach Ollama at {args.url}: {exc.reason}"
    except TimeoutError:
        error = f"request to {args.url} timed out after {args.timeout:g}s"
    except (OSError, ValueError) as exc:
        error = f"request failed: {exc}"
    total_s = time.perf_counter() - t0
    gpu_after = gpu_status()

    resp = resp if isinstance(resp, dict) else {}
    load_s = (resp.get("load_duration", 0) or 0) / 1e9
    eval_s = (resp.get("eval_duration", 0) or 0) / 1e9
    eval_tokens = resp.get("eval_count", 0) or 0
    text = resp.get("response", "") or ""

    out_label = "-"
    if error is None and args.out:
        try:
            write_text(Path(args.out), text)
            out_label = args.out
            _log_workspace_activity("write", args.out, args.model)
        except OSError as exc:
            error = f"could not write --out file {args.out}: {exc}"

    status = "ok" if error is None else "error"
    summary = (
        f"{status} model={args.model} load_s={load_s:.2f} eval_s={eval_s:.2f} "
        f"total_s={total_s:.2f} eval_tokens={eval_tokens} "
        f"gpu_before=[{gpu_before}] gpu_after=[{gpu_after}] out={out_label}"
    )

    if args.log:
        rec = {
            "ts": started,
            "status": status,
            "model": args.model,
            "load_s": f"{load_s:.2f}",
            "eval_s": f"{eval_s:.2f}",
            "total_s": f"{total_s:.2f}",
            "eval_tokens": eval_tokens,
            "think": bool(args.think),
            "keep_alive": ka if ka is not None else "default",
            "out": out_label,
            "gpu_before": f"[{gpu_before}]",
            "gpu_after": f"[{gpu_after}]",
        }
        if error:
            rec["error"] = json.dumps(error)
        try:
            append_log(args.log, rec)
        except OSError as exc:
            print(f"warning: could not write --log file {args.log}: {exc}", file=sys.stderr)

    if error is not None:
        print(f"error: {error}", file=sys.stderr)
        print(summary)
        return 1

    if not args.out:
        sys.stdout.write(text if text.endswith("\n") or text == "" else text + "\n")
    print(summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
