#!/usr/bin/env python3
"""Collect prospective A/B workflow clocks, provider usage and SAM batch receipts.

No GPU, model, network or provider SDK is needed. See COST_COLLECTION.md.
"""

import argparse
from contextlib import contextmanager
import csv
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

PROTOCOL = "static-fresh-procedural-ab-v1"
ROOT_KINDS = {"asset", "post", "overhead", "preparation", "setup", "evaluation", "queue"}
TOKEN_FIELDS = {"input_tokens", "output_tokens", "total_tokens",
                "cached_input_tokens", "reasoning_output_tokens"}


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def receipt(path):
    path = Path(path).resolve()
    data = path.read_bytes()
    return {"path": str(path), "sha256": sha(data), "bytes": len(data)}


def clock():
    boot = Path("/proc/sys/kernel/random/boot_id")
    return {"utc": datetime.now(timezone.utc).isoformat(),
            "monotonic_ns": time.monotonic_ns(), "hostname": socket.gethostname(),
            "boot_id": boot.read_text().strip() if boot.exists() else None,
            "pid": os.getpid()}


def duration(start, end):
    if (start["hostname"], start["boot_id"]) != (end["hostname"], end["boot_id"]):
        raise ValueError("Close a clock on the same coordinator host and boot that opened it")
    seconds = (end["monotonic_ns"] - start["monotonic_ns"]) / 1e9
    wall = (datetime.fromisoformat(end["utc"]) - datetime.fromisoformat(start["utc"])).total_seconds()
    if seconds < 0 or (start["boot_id"] is None and abs(wall - seconds) > 5):
        raise ValueError("Clock continuity is unknown; do not invent an elapsed duration")
    return seconds


def nonnegative(value, name, integer=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be finite and nonnegative")
    if integer and not isinstance(value, int):
        raise ValueError(f"{name} must be an integer")
    return value


def pointer(value, path):
    """Read an explicit JSON pointer; never guess provider field semantics."""
    if path == "":
        return value
    if not isinstance(path, str) or not path.startswith("/"):
        raise ValueError("Usage mappings must contain JSON pointers")
    for part in path[1:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value


def normalize_usage(raw, mapping):
    if not isinstance(mapping, dict) or set(mapping) - TOKEN_FIELDS:
        raise ValueError("Unknown canonical token field")
    result = {field: None for field in sorted(TOKEN_FIELDS)}
    for field, path in mapping.items():
        if not isinstance(path, str) or (path != "" and not path.startswith("/")):
            raise ValueError("Usage mappings must contain JSON pointers")
        try:
            value = pointer(raw, path)
        except (KeyError, IndexError, TypeError, ValueError):
            value = None
        if value is not None:
            result[field] = nonnegative(value, field, integer=True)
    inp, out, total = (result[k] for k in ("input_tokens", "output_tokens", "total_tokens"))
    if inp is not None and out is not None:
        if total is not None and total != inp + out:
            raise ValueError("Provider total differs from input + output; fix the declared mapping")
        result["total_tokens"] = inp + out
    for sub, whole in (("cached_input_tokens", "input_tokens"), ("reasoning_output_tokens", "output_tokens")):
        if result[sub] is not None and result[whole] is not None and result[sub] > result[whole]:
            raise ValueError(f"{sub} exceeds {whole}; fix the declared mapping")
    return result


class Ledger:
    """Hash-chained JSONL with an exclusive local/shared-filesystem writer lock."""

    def __init__(self, path):
        self.path = Path(path).resolve()

    @classmethod
    def create(cls, path, cases, metadata=None):
        if not cases or len(set(cases)) != len(cases) or any(not isinstance(c, str) or not c for c in cases):
            raise ValueError("Cases must be distinct nonempty physical-object IDs")
        ledger = cls(path)
        ledger.path.mkdir(parents=True, exist_ok=False)
        snapshot = Path(__file__).read_bytes()
        (ledger.path / "collector_snapshot.py").write_bytes(snapshot)
        ledger._append({"event": "contract", "schema_version": 1, "protocol_id": PROTOCOL,
                        "cases": cases, "metadata": metadata or {}, "clock": clock(),
                        "collector_sha256": sha(snapshot), "quality_margin": .02,
                        "time_win_ratio": 1.25,
                        "cost_scope": "asset + post; B startup and overhead divided by actual attempted requests"}, initial=True)
        return ledger

    def events(self):
        events = []
        previous = "0" * 64
        content = (self.path / "events.jsonl").read_text(encoding="utf-8")
        if not content.endswith("\n"):
            raise ValueError("Cost ledger has an incomplete trailing record; preserve it for recovery")
        for line in content.splitlines():
            row = json.loads(line)
            digest = row.pop("sha256")
            if row["sequence"] != len(events) or row["previous_sha256"] != previous or sha(encode(row).encode()) != digest:
                raise ValueError("Cost ledger chain is damaged")
            row["sha256"] = digest
            events.append(row)
            previous = digest
        if not events or events[0]["event"] != "contract":
            raise ValueError("Missing cost contract")
        snapshot = self.path / "collector_snapshot.py"
        if sha(snapshot.read_bytes()) != events[0]["collector_sha256"]:
            raise ValueError("Collector snapshot changed")
        return events

    def _append(self, event, initial=False, check=None):
        # Keep the lock through validation and fsync, including concurrent CLI callers.
        with (self.path / ".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            events = [] if initial else self.events()
            if check:
                check(events)
            row = dict(event, sequence=len(events), previous_sha256=events[-1]["sha256"] if events else "0" * 64)
            row["sha256"] = sha(encode(row).encode())
            with (self.path / "events.jsonl").open("a", encoding="utf-8") as stream:
                stream.write(encode(row) + "\n")
                stream.flush()
                os.fsync(stream.fileno())
        return row

    @staticmethod
    def spans(events):
        starts = {e["id"]: e for e in events if e["event"] == "start"}
        ends = {e["id"]: e for e in events if e["event"] == "stop"}
        return starts, ends

    def start(self, identity, kind, route, case=None, parent=None, metadata=None):
        event = dict(event="start", id=identity, kind=kind, route=route, case=case,
                     parent=parent, metadata=metadata or {}, clock=clock())

        def check(events):
            starts, ends = self.spans(events)
            if not identity or identity in starts:
                raise ValueError("Span ID already exists or is empty")
            if kind not in ROOT_KINDS | {"tool"} or route not in {"A", "B", "shared"}:
                raise ValueError("Unsupported span kind/route")
            if case is not None and case not in events[0]["cases"]:
                raise ValueError("Case is outside the frozen cohort")
            if kind in {"asset", "post"} and (case is None or route == "shared"):
                raise ValueError("Asset/post clocks require a case and A/B route")
            if kind == "overhead" and (route != "B" or case is not None):
                raise ValueError("Overhead is a separately measured shared B batch phase")
            if kind == "tool":
                if parent not in starts or parent in ends:
                    raise ValueError("Tool clock requires an open parent")
                if (starts[parent]["route"], starts[parent]["case"]) != (route, case):
                    raise ValueError("Tool scope differs from parent")
            elif parent is not None:
                raise ValueError("Only diagnostic tool clocks may be nested")
            if kind in {"asset", "post"}:
                if any(s["kind"] == kind and s["route"] == route and s["case"] == case for s in starts.values()):
                    raise ValueError("One inclusive clock per route/phase; retries belong inside it")
                if kind == "post":
                    assets = [s for s in starts.values() if s["kind"] == "asset" and s["route"] == route and s["case"] == case]
                    if len(assets) != 1 or assets[0]["id"] not in ends or ends[assets[0]["id"]]["status"] != "completed":
                        raise ValueError("Freeze the completed native asset before postprocessing")
            # Prevent shared overhead being counted again inside an inclusive B clock.
            if route == "B" and kind in {"asset", "post", "overhead"}:
                for key, s in starts.items():
                    if key not in ends and s["route"] == "B" and {kind, s["kind"]} & {"overhead"} and s["kind"] in {"asset", "post", "overhead"}:
                        raise ValueError("B overhead cannot overlap asset/post clocks")

        return self._append(event, check=check)

    def stop(self, identity, status="completed", llm_calls=None, evidence=None):
        if status not in {"completed", "failed", "interrupted"}:
            raise ValueError("Unknown terminal status")
        if llm_calls is not None:
            nonnegative(llm_calls, "llm_calls", integer=True)
        event = dict(event="stop", id=identity, status=status, llm_calls=llm_calls,
                     evidence=receipt(evidence) if evidence else None, clock=clock())

        def check(events):
            starts, ends = self.spans(events)
            if identity not in starts or identity in ends:
                raise ValueError("Span is absent or already closed")
            if any(s["parent"] == identity and key not in ends for key, s in starts.items()):
                raise ValueError("Close child clocks before their parent")
            duration(starts[identity]["clock"], event["clock"])
            if status == "completed" and starts[identity]["kind"] in {"asset", "post"} and not evidence:
                raise ValueError("Completed asset/post clock requires its native/scene freeze receipt")
            calls = [e for e in events if e["event"] == "usage" and e["span"] == identity]
            if llm_calls is not None and len(calls) != llm_calls:
                raise ValueError("Declared LLM call count differs from recorded calls, including failures")
            finished = {(e["provider"], e["call_id"]) for e in calls}
            if llm_calls is not None and any(e["event"] == "call_start" and e["span"] == identity and (e["provider"], e["call_id"]) not in finished for e in events):
                raise ValueError("An LLM call is still open; usage cannot be attested complete")

        return self._append(event, check=check)

    def usage(self, span, call_id, provider, model, raw, mapping, status="completed", started_clock=None, metadata=None):
        if not provider or not model or not call_id or status not in {"completed", "failed", "interrupted"}:
            raise ValueError("Usage requires provider, configured model, distinct call ID and terminal status")
        normalized = normalize_usage(raw, mapping)
        finished = clock()
        event = dict(event="usage", span=span, call_id=call_id, provider=provider, model=model,
                     raw=raw, raw_sha256=sha(encode(raw).encode()), mapping=mapping,
                     tokens=normalized, status=status, clock=finished, metadata=metadata or {},
                     started_clock=started_clock,
                     call_wall_seconds=duration(started_clock, finished) if started_clock else None)

        def check(events):
            starts, ends = self.spans(events)
            if span not in starts or span in ends or starts[span]["kind"] == "tool":
                raise ValueError("Attach each call once to its open inclusive phase, not a nested tool")
            if any(e["event"] == "usage" and e["provider"] == provider and e["call_id"] == call_id for e in events):
                raise ValueError("Provider call already recorded; do not add streaming/cumulative usage twice")
            if any(e["event"] == "call_start" and e["provider"] == provider and e["call_id"] == call_id and e["span"] != span for e in events):
                raise ValueError("Call was dispatched in a different phase")

        return self._append(event, check=check)

    def llm_call(self, span, call_id, provider, model, action, extract_usage, mapping):
        """Wrap an actual provider call without guessing its SDK or usage layout.

        The caller supplies the existing API action and a raw-usage extractor.
        A provider exception remains an exception, with unknown usage retained.
        """
        normalize_usage(None, mapping)  # Validate the mapping before API dispatch.
        def check(events):
            starts, ends = self.spans(events)
            if span not in starts or span in ends or starts[span]["kind"] == "tool":
                raise ValueError("LLM call requires an open inclusive phase")
            if not provider or not model or not call_id or any(e["event"] in {"usage", "call_start"} and e["provider"] == provider and e["call_id"] == call_id for e in events):
                raise ValueError("LLM provider/model/call ID is empty or already recorded")
        started = clock()
        self._append(dict(event="call_start", span=span, call_id=call_id, provider=provider,
                          model=model, clock=started), check=check)
        try:
            response = action()
        except BaseException as error:
            self.usage(span, call_id, provider, model, None, mapping,
                       "interrupted" if isinstance(error, KeyboardInterrupt) else "failed",
                       started, {"error_type": type(error).__name__})
            raise
        try:
            raw = extract_usage(response)
            normalize_usage(raw, mapping)
        except Exception as error:
            # A missing/broken extractor is not zero usage and must not lose the call.
            self.usage(span, call_id, provider, model, None, mapping, started_clock=started,
                       metadata={"usage_extraction_error": type(error).__name__})
        else:
            self.usage(span, call_id, provider, model, raw, mapping, started_clock=started)
        return response

    def resource(self, span, values):
        def check(events):
            starts, _ = self.spans(events)
            if span not in starts:
                raise ValueError("Unknown resource span")
        return self._append(dict(event="resource", span=span, values=values, clock=clock()), check=check)

    @contextmanager
    def measure_tool(self, identity, parent, metadata=None):
        starts, _ = self.spans(self.events())
        scope = starts[parent]
        self.start(identity, "tool", scope["route"], scope["case"], parent, metadata)
        try:
            yield
        except BaseException:
            self.stop(identity, "failed")
            raise
        else:
            self.stop(identity)


def stage_seconds(report, events, name):
    value = report.get("timings_seconds", {}).get(name)
    if value is not None:
        return nonnegative(value, name)
    starts = [e for e in events if e["stage"] == name and e["event"] == "start"]
    ends = [e for e in events if e["stage"] == name and e["event"] == "end"]
    if len(starts) == len(ends) == 1:
        return nonnegative(ends[0]["elapsed_seconds"] - starts[0]["elapsed_seconds"], name)
    # A preparation failure before this stage spent no time in this stage.
    if events and not starts and report.get("stage") in {"preflight", "prepare_inputs"}:
        return 0.0
    return None


def import_sam_batch(ledger, batch_path):
    """Import runtime evidence only; this never supplies a missing workflow clock."""
    batch_path = Path(batch_path).resolve()
    batch = read(batch_path)
    if batch.get("mode") != "resident_reuse":
        raise ValueError("Only real resident-reuse generation receipts are accepted")
    requests, receipts = [], [receipt(batch_path)]
    for row in batch["requests"]:
        if row["status"] == "not_started":
            continue
        if row["status"] not in {"running", "completed", "failed_or_interrupted"}:
            raise ValueError("Unknown SAM request status")
        case = row["case"]
        if Path(case).name != case or case in {".", ".."}:
            raise ValueError("SAM case must be a direct child directory")
        folder = batch_path.parent / case
        rp, ep = folder / "report.json", folder / "events.jsonl"
        report = read(rp) if rp.exists() else {}
        events = [json.loads(line) for line in ep.read_text().splitlines()] if ep.exists() else []
        receipts.extend(receipt(p) for p in (rp, ep) if p.exists())
        reused = report.get("session", {}).get("reused")
        if row["status"] == "completed" and report.get("status") != "completed":
            raise ValueError("SAM runner/wrapper completion receipts disagree")
        if reused is True:
            startup = 0.0
        elif reused is False or report.get("stage") in {"preflight", "prepare_inputs"}:
            pieces = [stage_seconds(report, events, name) for name in ("runtime_import", "model_init")]
            # A failed runtime import cannot have begun model initialization.
            if report.get("stage") == "runtime_import" and not any(e["stage"] == "model_init" for e in events):
                pieces[1] = 0.0
            startup = sum(pieces) if all(p is not None for p in pieces) else None
        else:
            startup = None
        requests.append(dict(case=case, status=row["status"], reused=reused, startup_seconds=startup,
                             wrapper_wall_seconds=report.get("timings_seconds", {}).get("end_to_end"),
                             wall_with_cleanup_seconds=row.get("wall_with_cleanup_seconds"),
                             started_at=report.get("started_at"), finished_at=report.get("finished_at"),
                             gpu=report.get("gpu"), memory=report.get("memory"), seed=row["seed"]))
    event = dict(event="sam_batch", clock=clock(), batch=receipt(batch_path), receipts=receipts,
                 status=batch["status"], requests=requests, attempted_requests=len(requests),
                 batch_wall_seconds=batch.get("total_wall_seconds"),
                 pid=batch.get("pid"), session_object_id=batch.get("session_object_id"),
                 scope="Runtime diagnostics only; agent orchestration, review and postprocessing require prospective clocks")

    def check(events):
        if any(e["event"] == "sam_batch" for e in events):
            raise ValueError("One frozen SAM batch per ledger; corrections/restarts need a separately identified run")
        if not requests or any(r["case"] not in events[0]["cases"] for r in requests):
            raise ValueError("SAM batch has no attempts or includes cases outside the cohort")
        if len({r["case"] for r in requests}) != len(requests):
            raise ValueError("Repeated SAM requests violate the one-candidate main protocol")
        if any(r["seed"] != 42 for r in requests):
            raise ValueError("Main-protocol SAM seed must be 42")
        if any(r["status"] == "running" for r in requests) or batch["status"] == "running":
            raise ValueError("Import a terminal batch; retain open requests until their status is resolved")

    return ledger._append(event, check=check)


def phase_summary(start, end, events):
    if start is None:
        return {"status": "not_started", "wall_seconds": None, "total_tokens": None,
                "tokens_complete": False, "evidence_sha256": None}
    calls = [e for e in events if e["event"] == "usage" and e["span"] == start["id"]]
    complete = end is not None and end["llm_calls"] is not None and end["llm_calls"] == len(calls)
    tokens = {}
    for field in sorted(TOKEN_FIELDS):
        values = [c["tokens"][field] for c in calls]
        tokens[field] = sum(values) if complete and all(v is not None for v in values) else None
    return dict(id=start["id"], status=end["status"] if end else "open",
                wall_seconds=duration(start["clock"], end["clock"]) if end else None,
                total_tokens=tokens["total_tokens"], tokens=tokens,
                tokens_complete=complete and tokens["total_tokens"] is not None,
                recorded_calls=len(calls), declared_calls=end["llm_calls"] if end else None,
                evidence_sha256=end["evidence"]["sha256"] if end and end["evidence"] else None)


def quality_gate(row, routes):
    if row is None:
        return {"eligible": None, "status": "not_measured"}
    if any(row[route].get(field) is None for route in ("A", "B") for field in ("mask_iou", "boundary_iou")):
        return {"eligible": None, "status": "undefined_quality_metric", "scores": row}
    passed, bound = True, True
    for route in ("A", "B"):
        q = row[route]
        for field in ("mask_iou", "boundary_iou"):
            value = nonnegative(q[field], field)
            if value > 1:
                raise ValueError("IoU must be in [0, 1]")
        if not isinstance(q["completed"], bool):
            raise ValueError("Quality completion must be a boolean")
        for field in ("error", "warning"):
            nonnegative(q["static_counts"][field], field, integer=True)
        passed &= q["completed"] and q["static_counts"]["error"] == q["static_counts"]["warning"] == 0
        for phase, field in (("asset", "asset_freeze_sha256"), ("post", "scene_freeze_sha256")):
            bound &= q.get(field) is not None and q[field] == routes[route]["phases"][phase]["evidence_sha256"]
    mask = row["B"]["mask_iou"] >= row["A"]["mask_iou"] - .02
    boundary = row["B"]["boundary_iou"] >= row["A"]["boundary_iou"] - .02
    return {"eligible": bool(passed and mask and boundary) if bound else None,
            "status": "bound" if bound else "candidate_binding_missing_or_mismatched",
            "mask_margin_pass": mask, "boundary_margin_pass": boundary,
            "static_and_completion_pass": bool(passed), "scores": row}


def ratio(a, b):
    return a / b if a is not None and b is not None and b > 0 else None


def summarize(ledger, quality=None):
    events = ledger.events()
    contract = events[0]
    starts, ends = ledger.spans(events)
    batches = [e for e in events if e["event"] == "sam_batch"]
    batch = batches[0] if batches else None
    n = batch["attempted_requests"] if batch else 0
    startup = ([r["startup_seconds"] for r in batch["requests"]] if batch else [None])
    startup_total = sum(startup) if all(s is not None for s in startup) else None
    overhead_spans = [s for s in starts.values() if s["kind"] == "overhead"]
    overhead = [phase_summary(s, ends.get(s["id"]), events) for s in overhead_spans]
    overhead_wall = sum(s["wall_seconds"] for s in overhead) if all(s["status"] == "completed" for s in overhead) else None
    # Even a zero-overhead batch needs an explicit observation/usage attestation.
    overhead_complete = bool(overhead) and all(s["tokens_complete"] and s["status"] == "completed" for s in overhead)
    overhead_tokens = sum(s["total_tokens"] for s in overhead) if overhead_complete else None
    quality_rows = quality.get("pairs", []) if quality else []
    quality_by_case = {row["case"]: row for row in quality_rows}
    if len(quality_by_case) != len(quality_rows) or set(quality_by_case) - set(contract["cases"]):
        raise ValueError("Quality cases are duplicated or outside the frozen cohort")
    pairs = []
    for case in contract["cases"]:
        routes = {}
        request = next((r for r in batch["requests"] if r["case"] == case), None) if batch else None
        for route in ("A", "B"):
            phases = {}
            for kind in ("asset", "post"):
                s = next((s for s in starts.values() if s["case"] == case and s["route"] == route and s["kind"] == kind), None)
                phases[kind] = phase_summary(s, ends.get(s["id"]) if s else None, events)
            completed = all(p["status"] == "completed" for p in phases.values())
            wall = sum(p["wall_seconds"] for p in phases.values()) if completed else None
            tokens = sum(p["total_tokens"] for p in phases.values()) if completed and all(p["tokens_complete"] for p in phases.values()) else None
            reasons = []
            if not completed:
                reasons.append("asset_or_post_clock_missing_open_or_failed")
            if route == "B":
                # A completed B clock must actually enclose its model request.
                asset = next((s for s in starts.values() if s["case"] == case and s["route"] == "B" and s["kind"] == "asset"), None)
                encloses = False
                if completed and request and request["started_at"] and request["finished_at"]:
                    encloses = (datetime.fromisoformat(asset["clock"]["utc"]) <= datetime.fromisoformat(request["started_at"])
                                <= datetime.fromisoformat(request["finished_at"])
                                <= datetime.fromisoformat(ends[asset["id"]]["clock"]["utc"]))
                if not encloses:
                    reasons.append("prospective_asset_clock_does_not_enclose_SAM_request")
                if request is None or request["status"] != "completed" or startup_total is None or overhead_wall is None or not overhead:
                    reasons.append("SAM_batch_startup_or_shared_overhead_incomplete")
                variable = wall - request["startup_seconds"] if wall is not None and request and request["startup_seconds"] is not None and encloses else None
                if variable is not None and variable < 0:
                    raise ValueError("Imported startup exceeds inclusive workflow clock")
                resident = variable + (startup_total + overhead_wall) / n if not reasons else None
                cold = variable + startup_total + overhead_wall if not reasons else None
                tokens = tokens + overhead_tokens / n if tokens is not None and overhead_tokens is not None and request and n and encloses and request["status"] == "completed" else None
                routes[route] = dict(phases=phases, inclusive_wall_seconds=wall,
                                     variable_workflow_seconds=variable, resident_wall_seconds=resident,
                                     cold_wall_seconds_estimate=cold,
                                     cold_scope="Derived using observed batch startup/restarts and shared overhead; not a separately measured cold trial",
                                     total_tokens=tokens, missing_reasons=reasons)
            else:
                routes[route] = dict(phases=phases, inclusive_wall_seconds=wall,
                                     resident_wall_seconds=wall, total_tokens=tokens, missing_reasons=reasons)
        gate = quality_gate(quality_by_case.get(case), routes)
        a, b = routes["A"], routes["B"]
        tr = ratio(a["resident_wall_seconds"], b["resident_wall_seconds"])
        tok = ratio(a["total_tokens"], b["total_tokens"])
        qualified_time = (tr >= 1.25 if tr is not None else None) if gate["eligible"] is True else (False if gate["eligible"] is False else None)
        token_delta = a["total_tokens"] - b["total_tokens"] if a["total_tokens"] is not None and b["total_tokens"] is not None else None
        pairs.append(dict(case=case, routes=routes, quality_gate=gate, resident_time_ratio_A_over_B=tr,
                          cold_time_ratio_A_over_B=ratio(a["resident_wall_seconds"], b.get("cold_wall_seconds_estimate")),
                          token_ratio_A_over_B=tok, token_savings_A_minus_B=token_delta,
                          token_ratio_status="not_measured" if token_delta is None else ("zero_denominator" if b["total_tokens"] == 0 else "measured"),
                          quality_qualified_time_win=qualified_time,
                          quality_qualified_token_reduction=(token_delta > 0 if token_delta is not None else None) if gate["eligible"] is True else (False if gate["eligible"] is False else None)))
    auxiliary = [dict(kind=s["kind"], route=s["route"], case=s["case"], **phase_summary(s, ends.get(s["id"]), events))
                 for s in starts.values() if s["kind"] not in {"asset", "post"}]
    attempted_cases = {s["case"] for s in starts.values() if s["kind"] in {"asset", "post"}}
    if batch:
        attempted_cases.update(r["case"] for r in batch["requests"])
    return dict(schema_version=1, protocol_id=contract["protocol_id"], contract=contract,
                report_collector_sha256=sha(Path(__file__).read_bytes()),
                ledger_head_sha256=events[-1]["sha256"], pairs=pairs, enrolled_pairs=len(pairs),
                attempted_pairs=len(attempted_cases), not_started_cases=[c for c in contract["cases"] if c not in attempted_cases],
                quality_qualified_time_wins=sum(row["quality_qualified_time_win"] is True for row in pairs),
                unmeasured_time_win_pairs=sum(row["quality_qualified_time_win"] is None for row in pairs),
                sam_runtime=dict(attempted_requests=n, startup_total_seconds=startup_total,
                                 startup_share_seconds=startup_total/n if n and startup_total is not None else None,
                                 shared_overhead_seconds=overhead_wall if overhead else None,
                                 batch_receipt=batch), auxiliary_phases=auxiliary,
                resource_records=[e for e in events if e["event"] == "resource"],
                call_records=[e for e in events if e["event"] in {"usage", "call_start"}],
                limits=["This collector does not dispatch isolated authoring agents or certify their information permissions.",
                        "Root clocks require coordinator start before source inspection and stop after actual freeze/review.",
                        "Usage completeness is an explicit call-count attestation, not automatic discovery of unlogged API calls.",
                        "Tokens, wall time, manual effort, GPU resources and money are separate; no monetary conversion is inferred.",
                        "No binary token-win threshold or statistical noninferiority claim is introduced."])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init")
    init.add_argument("--cases", nargs="+", required=True)
    init.add_argument("--metadata", type=Path)
    start = sub.add_parser("start")
    start.add_argument("--id", required=True)
    start.add_argument("--kind", choices=sorted(ROOT_KINDS | {"tool"}), required=True)
    start.add_argument("--route", choices=["A", "B", "shared"], required=True)
    start.add_argument("--case")
    start.add_argument("--parent")
    start.add_argument("--metadata", type=Path)
    stop = sub.add_parser("stop")
    stop.add_argument("--id", required=True)
    stop.add_argument("--status", choices=["completed", "failed", "interrupted"], default="completed")
    stop.add_argument("--llm-calls", type=int)
    stop.add_argument("--evidence", type=Path)
    usage = sub.add_parser("usage")
    for name in ("span", "call-id", "provider", "model"):
        usage.add_argument("--" + name, required=True)
    usage.add_argument("--raw", type=Path, required=True)
    usage.add_argument("--mapping", type=Path, required=True)
    usage.add_argument("--status", choices=["completed", "failed", "interrupted"], default="completed")
    resource = sub.add_parser("resource")
    resource.add_argument("--span", required=True)
    resource.add_argument("--values", type=Path, required=True)
    sam = sub.add_parser("import-sam-batch")
    sam.add_argument("--batch", type=Path, required=True)
    run = sub.add_parser("run")
    run.add_argument("--id", required=True)
    run.add_argument("--parent", required=True)
    run.add_argument("argv", nargs=argparse.REMAINDER)
    report = sub.add_parser("report")
    report.add_argument("--out", type=Path, required=True)
    report.add_argument("--quality", type=Path)
    for command in sub.choices.values():
        command.add_argument("--ledger", type=Path, required=True)
    args = parser.parse_args(argv)
    ledger = Ledger(args.ledger)
    if args.command == "init":
        Ledger.create(args.ledger, args.cases, read(args.metadata) if args.metadata else None)
    elif args.command == "start":
        ledger.start(args.id, args.kind, args.route, args.case, args.parent, read(args.metadata) if args.metadata else None)
    elif args.command == "stop":
        ledger.stop(args.id, args.status, args.llm_calls, args.evidence)
    elif args.command == "usage":
        ledger.usage(args.span, args.call_id, args.provider, args.model, read(args.raw), read(args.mapping), args.status)
    elif args.command == "resource":
        ledger.resource(args.span, read(args.values))
    elif args.command == "import-sam-batch":
        import_sam_batch(ledger, args.batch)
    elif args.command == "run":
        command = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
        if not command:
            raise ValueError("A tool command is required after --")
        with ledger.measure_tool(args.id, args.parent, {"argv": command}):
            result = subprocess.run(command, check=False)
            if result.returncode:
                raise subprocess.CalledProcessError(result.returncode, command)
    elif args.command == "report":
        report_value = summarize(ledger, read(args.quality) if args.quality else None)
        if args.quality:
            report_value["quality_receipt"] = receipt(args.quality)
        args.out.mkdir(parents=True, exist_ok=False)
        (args.out / "cost-summary.json").write_text(json.dumps(report_value, indent=2, allow_nan=False) + "\n")
        with (args.out / "comparison.csv").open("w", newline="") as stream:
            fields = ["case", "quality_eligible", "A_wall_seconds", "B_resident_wall_seconds", "B_cold_wall_seconds_estimate",
                      "resident_time_ratio_A_over_B", "A_tokens", "B_tokens", "token_savings_A_minus_B",
                      "quality_qualified_time_win", "quality_qualified_token_reduction"]
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            for row in report_value["pairs"]:
                writer.writerow(dict(case=row["case"], quality_eligible=row["quality_gate"]["eligible"],
                                     A_wall_seconds=row["routes"]["A"]["resident_wall_seconds"],
                                     B_resident_wall_seconds=row["routes"]["B"]["resident_wall_seconds"],
                                     B_cold_wall_seconds_estimate=row["routes"]["B"].get("cold_wall_seconds_estimate"),
                                     resident_time_ratio_A_over_B=row["resident_time_ratio_A_over_B"],
                                     A_tokens=row["routes"]["A"]["total_tokens"], B_tokens=row["routes"]["B"]["total_tokens"],
                                     token_savings_A_minus_B=row["token_savings_A_minus_B"],
                                     quality_qualified_time_win=row["quality_qualified_time_win"],
                                     quality_qualified_token_reduction=row["quality_qualified_token_reduction"]))
    print("COST_COLLECTION_OK", args.command)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError) as error:
        print(f"COST_COLLECTION_FAILED: {error}", file=sys.stderr)
        raise SystemExit(1)
