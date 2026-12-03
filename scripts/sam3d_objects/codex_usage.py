#!/usr/bin/env python3
"""Capture one fresh Codex CLI task and retain its task-level usage and latency.

This is not per-API-call usage and is not imported as a fake single API call into
costs.py. A resumed/cumulative multi-turn stream needs a different adapter.
"""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time


def checksum(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def extract(path):
    completed, failed = [], []
    with Path(path).open(encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("type") == "turn.completed":
                completed.append(row)
            elif row.get("type") == "turn.failed":
                failed.append(row)
    if failed or len(completed) != 1:
        raise ValueError("Expected exactly one successful turn from a fresh CLI task; never sum cumulative turns")
    raw = completed[0].get("usage")
    if not isinstance(raw, dict):
        raise ValueError("Completed CLI turn has no usage object")
    tokens = {}
    for field in ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens"):
        value = raw.get(field)
        if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
            raise ValueError("Invalid token count: " + field)
        tokens[field] = value
    inp, out = tokens["input_tokens"], tokens["output_tokens"]
    if inp is None or out is None:
        raise ValueError("CLI usage lacks inclusive input/output totals")
    if tokens["cached_input_tokens"] is not None and tokens["cached_input_tokens"] > inp:
        raise ValueError("Cached input exceeds inclusive input")
    if tokens["reasoning_output_tokens"] is not None and tokens["reasoning_output_tokens"] > out:
        raise ValueError("Reasoning output exceeds inclusive output")
    tokens["total_tokens"] = inp + out
    if raw.get("total_tokens") is not None and raw["total_tokens"] != inp + out:
        raise ValueError("CLI total disagrees with input + output")
    return dict(unit="codex_cli_turn_summary", raw_usage=raw, tokens=tokens,
                source_sha256=checksum(path), api_call_count=None,
                aggregation="One terminal task summary, not the sum of streaming/cumulative records")


def capture(out, prompt, phase, command, timeout=300):
    if not command or "--json" not in command or "exec" not in command or "resume" in command:
        raise ValueError("Use one fresh codex exec --json invocation, without resume")
    prompt = Path(prompt).resolve()
    prompt_data = prompt.read_bytes()
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=False)
    (out / "prompt.md").write_bytes(prompt_data)
    (out / "capture_snapshot.py").write_bytes(Path(__file__).read_bytes())
    result = dict(schema_version=1, phase=phase, command=command,
                  fresh_session_asserted=True, status="running", usage=None,
                  scope="This CLI phase only; GPU inference, later review, human work and other phases are separate",
                  prompt_sha256=checksum(prompt), api_call_count=None)
    started = time.perf_counter()
    pending = None
    try:
        with (out / "events.jsonl").open("wb") as stdout, (out / "stderr.log").open("wb") as stderr:
            process = subprocess.run(command, input=prompt_data, stdout=stdout, stderr=stderr,
                                     timeout=timeout, check=False)
        result["exit_code"] = process.returncode
        result["status"] = "completed" if process.returncode == 0 else "command_failed"
    except BaseException as error:
        result.update(status="interrupted_or_failed", error_type=type(error).__name__)
        pending = error
    finally:
        result["wall_seconds"] = time.perf_counter() - started
        try:
            result["usage"] = extract(out / "events.jsonl")
        except (ValueError, OSError) as error:
            result["usage_error"] = str(error)
        if result["status"] == "completed" and result["usage"] is None:
            result["status"] = "usage_unavailable"
        result["artifacts"] = {name: checksum(out / name) for name in
                               ("events.jsonl", "stderr.log", "prompt.md", "capture_snapshot.py") if (out / name).is_file()}
        (out / "usage-receipt.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    if pending:
        raise pending
    if result["status"] != "completed":
        raise ValueError("CLI task or usage capture failed; inspect the preserved receipt and stderr")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    run = sub.add_parser("capture")
    run.add_argument("--out", type=Path, required=True)
    run.add_argument("--prompt", type=Path, required=True)
    run.add_argument("--phase", required=True)
    run.add_argument("--timeout-seconds", type=float, default=300)
    run.add_argument("--fresh-session", action="store_true", required=True)
    run.add_argument("command", nargs=argparse.REMAINDER)
    parse = sub.add_parser("extract")
    parse.add_argument("--events", type=Path, required=True)
    parse.add_argument("--out", type=Path, required=True)
    parse.add_argument("--fresh-session", action="store_true", required=True)
    args = parser.parse_args()
    if args.mode == "capture":
        command = args.command[1:] if args.command[:1] == ["--"] else args.command
        if args.timeout_seconds <= 0:
            raise ValueError("Timeout must be positive")
        result = capture(args.out, args.prompt, args.phase, command, args.timeout_seconds)
        print("CODEX_TASK_USAGE_CAPTURED", result["usage"]["tokens"]["total_tokens"], "tokens")
    else:
        result = extract(args.events)
        with args.out.open("x", encoding="utf-8") as stream:
            stream.write(json.dumps(result, indent=2, allow_nan=False) + "\n")
        print("CODEX_TASK_USAGE_EXTRACTED", args.out)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.TimeoutExpired) as error:
        print("CODEX_USAGE_FAILED:", error, file=sys.stderr)
        raise SystemExit(1)
