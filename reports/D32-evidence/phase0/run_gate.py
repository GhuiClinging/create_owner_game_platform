#!/usr/bin/env python3
"""D32 阶段 0：pi RPC 冒烟门禁（只发 get_state / get_commands，不调用模型）。"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def write_text_atomic(path: str, text: str) -> None:
    fd, temporary = tempfile.mkstemp(
        prefix=f".{os.path.basename(path)}.tmp-", dir=os.path.dirname(path)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(temporary, path)
    except BaseException:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pi-bin", required=True)
    ap.add_argument("--agent-dir", required=True)
    ap.add_argument("--cwd", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--provider", default="openrouter")
    ap.add_argument("--model", default="deepseek/deepseek-v4.1-flash")
    ap.add_argument("--timeout", type=float, default=120.0)
    ap.add_argument("--ext", action="append", default=[])
    args = ap.parse_args()

    os.makedirs(args.out_dir, exist_ok=True)
    for name in ("rpc-stdout.jsonl", "rpc-stderr.log", "rpc-summary.json"):
        try:
            os.unlink(os.path.join(args.out_dir, name))
        except FileNotFoundError:
            pass
    payload = '{"id":"s","type":"get_state"}\n{"id":"c","type":"get_commands"}\n'
    env = dict(os.environ)
    env["PI_CODING_AGENT_DIR"] = args.agent_dir
    env["PI_OFFLINE"] = "1"
    env["NO_COLOR"] = "1"

    cmd = [args.pi_bin, "--mode", "rpc", "--no-session", "--no-context-files",
           "--no-extensions", "--provider", args.provider, "--model", args.model]
    for ext in args.ext:
        cmd += ["-e", str(Path(ext).resolve())]

    started = time.time()
    try:
        proc = subprocess.run(cmd, input=payload, text=True, cwd=args.cwd, env=env,
                              capture_output=True, timeout=args.timeout)
        timed_out = False
        stdout, stderr, code = proc.stdout, proc.stderr, proc.returncode
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        stdout = (exc.stdout or b"").decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        stderr = (exc.stderr or b"").decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        code = None
    elapsed = round(time.time() - started, 3)

    write_text_atomic(os.path.join(args.out_dir, "rpc-stdout.jsonl"), stdout)
    write_text_atomic(os.path.join(args.out_dir, "rpc-stderr.log"), stderr)

    responses, events, errors, bad_lines = {}, [], [], []
    for line in stdout.split("\n"):
        line = line.rstrip("\r").strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            bad_lines.append(line[:300])
            continue
        if not isinstance(obj, dict):
            bad_lines.append(line[:300])
            continue
        if obj.get("type") == "response":
            responses[obj.get("command")] = obj
        else:
            events.append(obj.get("type"))
        if "error" in str(obj.get("type", "")).lower():
            errors.append(obj)
        if obj.get("success") is False:
            errors.append(obj)

    state = (responses.get("get_state") or {}).get("data") or {}
    model = state.get("model") or {}
    commands = ((responses.get("get_commands") or {}).get("data") or {}).get("commands") or []
    names = sorted({c.get("name") for c in commands if isinstance(c, dict) and c.get("name")})
    expected = ["image-gen", "web-search", "websearch-auth", "websearch-order", "websearch-usage"]
    checks = {
        "get_state_success": (responses.get("get_state") or {}).get("success") is True,
        "model_id": model.get("id"),
        "model_matches": model.get("id") == args.model,
        "get_commands_success": (responses.get("get_commands") or {}).get("success") is True,
        "commands": names,
        "missing_commands": [c for c in expected if c not in names],
        "extension_error_events": [e for e in errors if "extension" in str(e.get("type", "")).lower()],
        "error_count": len(errors),
        "stdout_bad_lines": bad_lines,
        "exit_code": code,
        "timed_out": timed_out,
        "elapsed_seconds": elapsed,
        "stderr_extension_hits": [ln for ln in stderr.splitlines() if "extension" in ln.lower()][:20],
        "stderr_tail": stderr.splitlines()[-15:],
        "stdout_event_types": events[:40],
    }
    checks["ok"] = all([
        checks["get_state_success"], checks["model_matches"], checks["get_commands_success"],
        not checks["missing_commands"], not checks["extension_error_events"],
        not checks["stdout_bad_lines"], not timed_out,
        checks["exit_code"] == 0, checks["error_count"] == 0,
        not checks["stderr_extension_hits"],
    ])
    write_text_atomic(
        os.path.join(args.out_dir, "rpc-summary.json"),
        json.dumps(checks, ensure_ascii=False, indent=2) + "\n",
    )
    print(json.dumps(checks, ensure_ascii=False, indent=2))
    return 0 if checks["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
