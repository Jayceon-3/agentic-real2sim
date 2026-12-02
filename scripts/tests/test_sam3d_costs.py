"""CPU tests of accounting integrity; synthetic clocks are not measured speedups."""

from datetime import datetime, timedelta, timezone
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "sam3d_objects/costs.py"
spec = importlib.util.spec_from_file_location("sam3d_cost_test", SCRIPT)
cost = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cost)


class CostTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.t = 0
        self.clock_patch = patch.object(cost, "clock", side_effect=self.stamp)
        self.clock_patch.start()
        self.addCleanup(self.clock_patch.stop)
        self.ledger = cost.Ledger.create(self.root / "ledger", ["chair", "failed-chair", "unstarted-chair"])
        self.evidence = {}
        for route in ("A", "B"):
            for kind in ("asset", "post"):
                path = self.root / f"{route}-{kind}-freeze.json"
                path.write_text(json.dumps({"route": route, "phase": kind, "frozen": True}))
                self.evidence[route, kind] = path

    def stamp(self):
        return dict(utc=self.utc(self.t), monotonic_ns=int(self.t * 1e9),
                    hostname="test-host", boot_id="test-boot", pid=1)

    @staticmethod
    def utc(seconds):
        return (datetime(2026, 12, 1, tzinfo=timezone.utc) + timedelta(seconds=seconds)).isoformat()

    def start(self, when, identity, kind, route, case="chair"):
        self.t = when
        self.ledger.start(identity, kind, route, case)

    def stop(self, when, identity, route, kind, calls=0, status="completed"):
        self.t = when
        self.ledger.stop(identity, status, calls, self.evidence[route, kind] if status == "completed" else None)

    def usage(self, span, identity, inp, out):
        self.ledger.usage(span, identity, "fixture-provider", "fixture-model",
                          {"usage": {"in": inp, "out": out, "cached": inp // 2, "reasoning": out // 2}},
                          {"input_tokens": "/usage/in", "output_tokens": "/usage/out",
                           "cached_input_tokens": "/usage/cached", "reasoning_output_tokens": "/usage/reasoning"})

    def sam_batch(self, fail=True):
        folder = self.root / "generation"
        folder.mkdir()
        requests = []
        for case, status, reused, begin, finish in [
            ("chair", "completed", False, 201, 215),
            ("failed-chair", "failed_or_interrupted" if fail else "not_started", True, 301, 305),
            ("unstarted-chair", "not_started", None, None, None),
        ]:
            requests.append(dict(case=case, status=status, seed=42))
            if status == "not_started":
                continue
            (folder / case).mkdir()
            (folder / case / "report.json").write_text(json.dumps(dict(
                status="completed" if status == "completed" else "failed", stage="done" if status == "completed" else "inference",
                session=dict(reused=reused), started_at=self.utc(begin), finished_at=self.utc(finish),
                timings_seconds=dict(runtime_import=4, model_init=6, end_to_end=finish-begin))))
        path = folder / "batch.json"
        path.write_text(json.dumps(dict(mode="resident_reuse", status="failed_or_interrupted" if fail else "completed",
                                       requests=requests, total_wall_seconds=105)))
        return path

    def measured_fixture(self):
        self.start(0, "a-asset", "asset", "A")
        self.usage("a-asset", "a-call", 100, 50)
        self.stop(100, "a-asset", "A", "asset", calls=1)
        self.start(101, "a-post", "post", "A")
        self.stop(121, "a-post", "A", "post")
        self.start(150, "b-shared", "overhead", "B", None)
        self.usage("b-shared", "b-shared-call", 15, 5)
        self.t = 154
        self.ledger.stop("b-shared", llm_calls=1)
        self.start(200, "b-asset", "asset", "B")
        self.usage("b-asset", "b-call", 20, 10)
        self.stop(220, "b-asset", "B", "asset", calls=1)
        self.start(221, "b-post", "post", "B")
        self.usage("b-post", "b-review", 8, 2)
        self.stop(231, "b-post", "B", "post", calls=1)
        self.start(300, "b-failure", "asset", "B", "failed-chair")
        self.stop(330, "b-failure", "B", "asset", status="failed")
        cost.import_sam_batch(self.ledger, self.sam_batch())
        quality = {"case": "chair"}
        for route in ("A", "B"):
            quality[route] = dict(completed=True, mask_iou=.6 if route == "A" else .59,
                                  boundary_iou=.3 if route == "A" else .29,
                                  static_counts=dict(error=0, warning=0, unverified=2),
                                  asset_freeze_sha256=cost.receipt(self.evidence[route, "asset"])["sha256"],
                                  scene_freeze_sha256=cost.receipt(self.evidence[route, "post"])["sha256"])
        return {"pairs": [quality]}

    def test_actual_attempt_denominator_startup_not_added_twice_and_tokens_not_subsets(self):
        quality = self.measured_fixture()
        report = cost.summarize(self.ledger, quality)
        row = report["pairs"][0]
        self.assertEqual(report["sam_runtime"]["attempted_requests"], 2)
        self.assertEqual(report["sam_runtime"]["startup_total_seconds"], 10)
        self.assertEqual(report["sam_runtime"]["startup_share_seconds"], 5)
        self.assertEqual(row["routes"]["A"]["resident_wall_seconds"], 120)
        # Inclusive B=30, minus first startup=10, plus 10/2 startup + 4/2 overhead.
        self.assertEqual(row["routes"]["B"]["resident_wall_seconds"], 27)
        self.assertEqual(row["routes"]["B"]["cold_wall_seconds_estimate"], 34)
        self.assertEqual(row["routes"]["A"]["total_tokens"], 150)
        self.assertEqual(row["routes"]["B"]["total_tokens"], 50)
        self.assertEqual(row["token_savings_A_minus_B"], 100)
        self.assertTrue(row["quality_qualified_time_win"])
        self.assertTrue(row["quality_qualified_token_reduction"])
        self.assertEqual(report["enrolled_pairs"], 3)
        self.assertEqual(report["attempted_pairs"], 2)
        self.assertEqual(report["quality_qualified_time_wins"], 1)
        self.assertIsNone(report["pairs"][1]["routes"]["B"]["resident_wall_seconds"])
        self.assertEqual(report["pairs"][1]["routes"]["B"]["phases"]["asset"]["wall_seconds"], 30)

    def test_quality_binding_and_static_warnings_block_cost_claim(self):
        quality = self.measured_fixture()
        quality["pairs"][0]["B"]["static_counts"]["warning"] = 1
        row = cost.summarize(self.ledger, quality)["pairs"][0]
        self.assertFalse(row["quality_qualified_time_win"])
        self.assertFalse(row["quality_qualified_token_reduction"])
        quality["pairs"][0]["B"]["scene_freeze_sha256"] = "another-scene"
        row = cost.summarize(self.ledger, quality)["pairs"][0]
        self.assertIsNone(row["quality_gate"]["eligible"])
        self.assertIsNone(row["quality_qualified_time_win"])

    def test_undefined_quality_and_open_api_call_remain_unmeasured(self):
        quality = self.measured_fixture()
        quality["pairs"][0]["B"]["mask_iou"] = None
        row = cost.summarize(self.ledger, quality)["pairs"][0]
        self.assertEqual(row["quality_gate"]["status"], "undefined_quality_metric")
        self.assertIsNone(row["quality_qualified_time_win"])
        self.start(400, "a-pending-call", "asset", "A", "failed-chair")
        self.ledger._append(dict(event="call_start", span="a-pending-call", call_id="pending", provider="fixture", model="model", clock=self.stamp()))
        with self.assertRaisesRegex(ValueError, "still open"):
            self.ledger.stop("a-pending-call", status="interrupted", llm_calls=0)
        self.ledger.stop("a-pending-call", status="interrupted")

    def test_historical_runtime_cannot_be_attached_to_later_completed_B_clock(self):
        quality = self.measured_fixture()
        events = self.ledger.events()
        # Keep the immutable source ledger; build the enclosure failure directly
        # from its immutable imported runtime record in a separate run.
        other = cost.Ledger.create(self.root / "later-ledger", ["chair", "failed-chair", "unstarted-chair"])
        for route in ("A", "B"):
            for kind in ("asset", "post"):
                self.t += 10
                identity = route + kind
                other.start(identity, kind, route, "chair")
                self.t += 1
                other.stop(identity, llm_calls=0, evidence=self.evidence[route, kind])
        self.t += 1
        other.start("overhead", "overhead", "B")
        other.stop("overhead", llm_calls=0)
        batch = next(e for e in events if e["event"] == "sam_batch")
        other._append({k: v for k, v in batch.items() if k not in {"sha256", "sequence", "previous_sha256"}})
        row = cost.summarize(other, quality)["pairs"][0]
        self.assertIsNone(row["routes"]["B"]["resident_wall_seconds"])
        self.assertIsNone(row["routes"]["B"]["total_tokens"])

    def test_missing_usage_and_open_clock_are_not_zero(self):
        self.start(0, "a-asset", "asset", "A")
        self.stop(10, "a-asset", "A", "asset", calls=None)
        self.start(11, "a-post", "post", "A")
        row = cost.summarize(self.ledger)["pairs"][0]
        self.assertIsNone(row["routes"]["A"]["total_tokens"])
        self.assertIsNone(row["routes"]["A"]["resident_wall_seconds"])
        self.assertIsNone(row["quality_qualified_time_win"])
        self.assertEqual(row["routes"]["A"]["phases"]["post"]["status"], "open")

    def test_runtime_only_import_does_not_manufacture_workflow_savings(self):
        cost.import_sam_batch(self.ledger, self.sam_batch())
        report = cost.summarize(self.ledger)
        self.assertEqual(report["sam_runtime"]["startup_total_seconds"], 10)
        self.assertEqual(report["attempted_pairs"], 2)
        row = report["pairs"][0]
        self.assertIsNone(row["routes"]["B"]["resident_wall_seconds"])
        self.assertIsNone(row["routes"]["B"]["total_tokens"])
        self.assertIsNone(row["quality_qualified_time_win"])

    def test_duplicate_call_incorrect_attestation_and_closed_span_rejected(self):
        self.start(0, "a-asset", "asset", "A")
        self.usage("a-asset", "call", 2, 1)
        with self.assertRaisesRegex(ValueError, "already recorded"):
            self.usage("a-asset", "call", 2, 1)
        with self.assertRaisesRegex(ValueError, "differs"):
            self.stop(10, "a-asset", "A", "asset", calls=0)
        self.stop(10, "a-asset", "A", "asset", calls=1)
        with self.assertRaisesRegex(ValueError, "open inclusive"):
            self.usage("a-asset", "new-call", 2, 1)
        with self.assertRaisesRegex(ValueError, "already closed"):
            self.stop(11, "a-asset", "A", "asset", calls=1)

    def test_usage_mapping_missing_invalid_or_inconsistent_counts(self):
        missing = cost.normalize_usage({"usage": {}}, {"total_tokens": "/usage/total"})
        self.assertIsNone(missing["total_tokens"])
        for value in (-1, True, 1.5, float("inf")):
            with self.assertRaises(ValueError):
                cost.normalize_usage({"n": value}, {"total_tokens": "/n"})
        with self.assertRaisesRegex(ValueError, "differs"):
            cost.normalize_usage({"a": 3, "b": 2, "t": 7}, {"input_tokens": "/a", "output_tokens": "/b", "total_tokens": "/t"})
        with self.assertRaisesRegex(ValueError, "exceeds"):
            cost.normalize_usage({"a": 2, "cache": 3}, {"input_tokens": "/a", "cached_input_tokens": "/cache"})
        with self.assertRaisesRegex(ValueError, "JSON pointers"):
            cost.normalize_usage({}, {"total_tokens": "usage.total"})

    def test_llm_call_wrapper_preserves_success_failure_and_missing_usage(self):
        self.start(0, "a-asset", "asset", "A")
        def response():
            self.t = 2
            return {"usage": {"tokens": 10}, "result": "retained"}
        self.t = 1
        result = self.ledger.llm_call("a-asset", "ok", "fixture", "model", response,
                                      lambda r: r["usage"], {"total_tokens": "/tokens"})
        self.assertEqual(result["result"], "retained")
        with self.assertRaisesRegex(ValueError, "already recorded"):
            self.ledger.llm_call("a-asset", "ok", "fixture", "model", lambda: self.fail("must not dispatch twice"),
                                 lambda r: r, {})
        def failing():
            self.t = 5
            raise RuntimeError("provider failed")
        self.t = 3
        with self.assertRaisesRegex(RuntimeError, "provider failed"):
            self.ledger.llm_call("a-asset", "failed", "fixture", "model", failing, lambda r: r, {})
        self.ledger.llm_call("a-asset", "no-usage", "fixture", "model", lambda: {"result": "retained"},
                             lambda r: r["missing"], {"total_tokens": "/tokens"})
        self.stop(10, "a-asset", "A", "asset", calls=3)
        report = cost.summarize(self.ledger)
        records = [r for r in report["call_records"] if r["event"] == "usage"]
        self.assertEqual(records[0]["call_wall_seconds"], 1)
        self.assertEqual(records[1]["call_wall_seconds"], 2)
        self.assertEqual(records[1]["status"], "failed")
        self.assertIsNone(records[1]["tokens"]["total_tokens"])
        self.assertIn("usage_extraction_error", records[2]["metadata"])
        self.assertIsNone(report["pairs"][0]["routes"]["A"]["phases"]["asset"]["total_tokens"])

    def test_failed_nested_command_retains_elapsed_and_parent_not_double_counted(self):
        self.start(0, "a-asset", "asset", "A")
        with self.assertRaisesRegex(RuntimeError, "tool failed"):
            self.t = 1
            with self.ledger.measure_tool("tool", "a-asset"):
                self.t = 4
                raise RuntimeError("tool failed")
        self.stop(10, "a-asset", "A", "asset")
        report = cost.summarize(self.ledger)
        self.assertEqual(report["pairs"][0]["routes"]["A"]["phases"]["asset"]["wall_seconds"], 10)
        self.assertEqual(report["auxiliary_phases"][0]["wall_seconds"], 3)
        self.assertEqual(report["auxiliary_phases"][0]["status"], "failed")

    def test_clock_host_mismatch_missing_freeze_and_overlap_rejected(self):
        self.start(0, "a-asset", "asset", "A")
        with self.assertRaisesRegex(ValueError, "freeze receipt"):
            self.ledger.stop("a-asset", llm_calls=0)
        stamp = self.stamp()
        stamp["hostname"] = "other-host"
        with patch.object(cost, "clock", return_value=stamp):
            with self.assertRaisesRegex(ValueError, "same coordinator"):
                self.ledger.stop("a-asset", evidence=self.evidence["A", "asset"])
        self.start(1, "b-asset", "asset", "B")
        with self.assertRaisesRegex(ValueError, "overlap"):
            self.start(2, "overhead", "overhead", "B", None)

    def test_failed_startup_recovered_from_events_and_duplicate_batch_rejected(self):
        batch = self.sam_batch()
        path = batch.parent / "chair/report.json"
        report = cost.read(path)
        report.update(status="failed", stage="model_init", timings_seconds={"runtime_import": 4})
        path.write_text(json.dumps(report))
        (path.parent / "events.jsonl").write_text("\n".join(json.dumps(row) for row in [
            {"stage": "model_init", "event": "start", "elapsed_seconds": 4},
            {"stage": "model_init", "event": "end", "elapsed_seconds": 7, "status": "failed"}]) + "\n")
        # Terminal runner status must agree with its wrapper failure.
        data = cost.read(batch)
        data["requests"][0]["status"] = "failed_or_interrupted"
        batch.write_text(json.dumps(data))
        cost.import_sam_batch(self.ledger, batch)
        self.assertEqual(cost.summarize(self.ledger)["sam_runtime"]["startup_total_seconds"], 7)
        with self.assertRaisesRegex(ValueError, "One frozen"):
            cost.import_sam_batch(self.ledger, batch)

    def test_tampered_ledger_and_collector_snapshot_rejected(self):
        path = self.ledger.path / "events.jsonl"
        original = path.read_text()
        path.write_text(original.replace("chair", "changed", 1))
        with self.assertRaisesRegex(ValueError, "chain"):
            self.ledger.events()
        path.write_text(original)
        (self.ledger.path / "collector_snapshot.py").write_text("changed")
        with self.assertRaisesRegex(ValueError, "snapshot changed"):
            self.ledger.events()

    def test_cli_concurrent_usage_and_report_export(self):
        ledger = self.root / "cli-ledger"
        subprocess.run([sys.executable, str(SCRIPT), "init", "--ledger", str(ledger), "--cases", "chair"], check=True, capture_output=True)
        subprocess.run([sys.executable, str(SCRIPT), "start", "--ledger", str(ledger), "--id", "asset", "--kind", "asset", "--route", "A", "--case", "chair"], check=True, capture_output=True)
        raw, mapping = self.root / "raw.json", self.root / "mapping.json"
        raw.write_text('{"tokens": 3}')
        mapping.write_text('{"total_tokens": "/tokens"}')
        processes = [subprocess.Popen([sys.executable, str(SCRIPT), "usage", "--ledger", str(ledger), "--span", "asset",
                                       "--call-id", str(i), "--provider", "fixture", "--model", "fixture",
                                       "--raw", str(raw), "--mapping", str(mapping)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                     for i in range(4)]
        for process in processes:
            stdout, stderr = process.communicate(timeout=30)
            self.assertEqual(process.returncode, 0, stderr.decode())
        subprocess.run([sys.executable, str(SCRIPT), "stop", "--ledger", str(ledger), "--id", "asset", "--llm-calls", "4", "--evidence", str(self.evidence["A", "asset"])], check=True, capture_output=True)
        out = self.root / "report"
        subprocess.run([sys.executable, str(SCRIPT), "report", "--ledger", str(ledger), "--out", str(out)], check=True, capture_output=True)
        self.assertTrue((out / "comparison.csv").is_file())
        report = cost.read(out / "cost-summary.json")
        self.assertEqual(report["pairs"][0]["routes"]["A"]["phases"]["asset"]["total_tokens"], 12)


if __name__ == "__main__":
    unittest.main()
