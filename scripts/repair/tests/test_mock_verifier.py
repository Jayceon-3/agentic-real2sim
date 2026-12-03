import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mock_verifier  # noqa: E402
import policy  # noqa: E402

SCRIPT = Path(__file__).resolve().parents[1] / "mock_verifier.py"


def box(foot, size, rests_on=None):
    """Axis-aligned box record as scene_boxes would export it."""
    x, y, z = foot
    return {"bbox_min": [x - size[0] / 2, y - size[1] / 2, z],
            "bbox_max": [x + size[0] / 2, y + size[1] / 2, z + size[2]],
            "foot": list(foot), "local_size": list(size), "rests_on": rests_on,
            "semantic_class": None}


def export(**objects):
    return {"schema_version": 1, "scene": "room.blend", "sha256": "0" * 64,
            "support_tolerance_m": 0.02, "objects": objects}


TRUTH = export(chair=box((1.0, 2.0, 0.0), (0.4, 0.5, 0.8)),
               desk=box((0.0, 0.0, 0.0), (1.2, 0.6, 0.7)))


def with_chair(foot=(1.0, 2.0, 0.0), size=(0.4, 0.5, 0.8)):
    cand = copy.deepcopy(TRUTH)
    cand["objects"]["chair"] = box(foot, size)
    return cand


def chair_of(feedback):
    return next(o for o in feedback["objects"] if o["object_id"] == "chair")


class VerifyTest(unittest.TestCase):
    def assertVec(self, got, want, places=6):
        for g, w in zip(got, want, strict=True):
            self.assertAlmostEqual(g, w, places=places)

    def test_identical_scene_passes(self):
        fb = mock_verifier.verify(TRUTH, copy.deepcopy(TRUTH))
        self.assertEqual([(o["object_id"], o["status"], o["diagnoses"]) for o in fb["objects"]],
                         [("chair", "pass", []), ("desk", "pass", [])])
        self.assertAlmostEqual(chair_of(fb)["score"], 1.0)
        self.assertEqual(fb["verifier"], {"name": "mock-box", "version": "1/sized"})
        self.assertEqual(fb["candidate"], {"scene": "room.blend", "revision": "0" * 12})

    def test_scaled_object_gets_the_inverse_factor(self):
        fb = mock_verifier.verify(TRUTH, with_chair(size=(0.432, 0.54, 0.864)))
        chair = chair_of(fb)
        self.assertEqual(chair["status"], "fail")
        self.assertAlmostEqual(chair["score"], 1 / 1.08 ** 3)
        [diag] = chair["diagnoses"]
        self.assertEqual(diag["type"], "scale_mismatch")
        self.assertVec(diag["factor"], [1 / 1.08] * 3)
        self.assertAlmostEqual(chair["metrics"]["size_ratio_x"], 1.08)
        self.assertEqual(next(o for o in fb["objects"] if o["object_id"] == "desk")["status"], "pass")

    def test_per_axis_factor(self):
        [diag] = chair_of(mock_verifier.verify(TRUTH, with_chair(size=(0.48, 0.5, 0.8))))["diagnoses"]
        self.assertVec(diag["factor"], [0.4 / 0.48, 1.0, 1.0])

    def test_shifted_object_gets_the_offset_back(self):
        chair = chair_of(mock_verifier.verify(TRUTH, with_chair(foot=(1.05, 1.98, 0.0))))
        [diag] = chair["diagnoses"]
        self.assertEqual(diag["type"], "position_mismatch")
        self.assertVec(diag["delta_m"], [-0.05, 0.02, 0.0])
        self.assertAlmostEqual(chair["metrics"]["foot_error_m"], (0.05 ** 2 + 0.02 ** 2) ** 0.5)
        inter = 0.35 * 0.48 * 0.8
        self.assertAlmostEqual(chair["score"], inter / (2 * 0.4 * 0.5 * 0.8 - inter))

    def test_scale_is_reported_ahead_of_position(self):
        chair = chair_of(mock_verifier.verify(TRUTH, with_chair((1.05, 2.0, 0.0), (0.44, 0.55, 0.88))))
        self.assertEqual([(d["type"], d["confidence"]) for d in chair["diagnoses"]],
                         [("scale_mismatch", 0.9), ("position_mismatch", 0.6)])

    def test_typed_mode_hides_sizes(self):
        fb = mock_verifier.verify(TRUTH, with_chair(size=(0.432, 0.54, 0.864)), mode="typed")
        self.assertEqual(chair_of(fb)["diagnoses"], [{"type": "scale_mismatch", "confidence": 0.9}])
        self.assertEqual(fb["verifier"]["version"], "1/typed")

    def test_score_only_mode_names_no_cause(self):
        fb = mock_verifier.verify(TRUTH, with_chair(size=(0.432, 0.54, 0.864)), mode="score-only")
        self.assertEqual(chair_of(fb)["diagnoses"],
                         [{"type": "silhouette_mismatch", "confidence": 0.9}])
        self.assertAlmostEqual(chair_of(fb)["score"], 1 / 1.08 ** 3)

    def test_unexplained_mismatch_is_silhouette(self):
        cand = with_chair()
        turned = cand["objects"]["chair"]  # same size and foot, footprint turned 90 degrees
        turned["bbox_min"], turned["bbox_max"] = [0.75, 1.8, 0.0], [1.25, 2.2, 0.8]
        chair = chair_of(mock_verifier.verify(TRUTH, cand))
        self.assertEqual(chair["status"], "fail")
        self.assertEqual([d["type"] for d in chair["diagnoses"]], ["silhouette_mismatch"])

    def test_pass_threshold(self):
        cand = with_chair(size=(0.404, 0.505, 0.808))  # 1% too large, IoU about 0.97
        self.assertEqual(chair_of(mock_verifier.verify(TRUTH, cand))["status"], "pass")
        self.assertEqual(chair_of(mock_verifier.verify(TRUTH, cand, pass_iou=0.99))["status"], "fail")

    def test_object_missing_from_truth_is_unknown(self):
        cand = copy.deepcopy(TRUTH)
        cand["objects"]["lamp"] = box((3, 3, 0), (0.1, 0.1, 0.3))
        lamp = next(o for o in mock_verifier.verify(TRUTH, cand)["objects"] if o["object_id"] == "lamp")
        self.assertEqual((lamp["status"], lamp["diagnoses"]), ("unknown", []))

    def test_unknown_mode(self):
        with self.assertRaises(ValueError):
            mock_verifier.verify(TRUTH, TRUTH, mode="verbose")

    def test_box_iou_edge_cases(self):
        a, b = box((0, 0, 0), (1, 1, 1)), box((5, 0, 0), (1, 1, 1))
        self.assertEqual(mock_verifier.box_iou(a, b), 0.0)
        flat = box((0, 0, 0), (1, 1, 0))
        self.assertEqual(mock_verifier.box_iou(flat, flat), 1.0)
        self.assertAlmostEqual(mock_verifier.box_iou(flat, box((0.5, 0, 0), (1, 1, 0))), 1 / 3)
        self.assertEqual(mock_verifier.box_iou(flat, box((0, 0, 0.1), (1, 1, 0))), 0.0)


class PolicyHandoffTest(unittest.TestCase):
    """The three modes drive the three behaviours of the repair policy."""

    def plan(self, mode):
        cand = with_chair(size=(0.432, 0.54, 0.864))
        return policy.plan(mock_verifier.verify(TRUTH, cand, mode=mode))

    def test_sized_feedback_is_applied_directly(self):
        [action] = self.plan("sized")["actions"]
        self.assertEqual((action["object_id"], action["mode"]), ("chair", "direct"))
        for got in action["applied"]:
            self.assertAlmostEqual(got, 1 / 1.08)

    def test_typed_feedback_is_probed(self):
        [action] = self.plan("typed")["actions"]
        self.assertEqual((action["type"], action["mode"]), ("scale", "probe"))

    def test_score_only_feedback_is_not_acted_on(self):
        result = self.plan("score-only")
        self.assertEqual(result["actions"], [])
        self.assertIn({"object_id": "chair", "reason": "silhouette_only"}, result["skipped"])


class CliTest(unittest.TestCase):
    def test_cli_writes_feedback_and_keeps_existing_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "truth.json").write_text(json.dumps(TRUTH))
            (tmp / "boxes.json").write_text(json.dumps(with_chair(size=(0.432, 0.54, 0.864))))
            command = [sys.executable, str(SCRIPT), "--truth", str(tmp / "truth.json"),
                       "--candidate", str(tmp / "boxes.json"), "--mode", "typed",
                       "--out", str(tmp / "verify" / "feedback.json")]
            done = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("1 of 2 object(s) fail", done.stdout)
            written = json.loads((tmp / "verify" / "feedback.json").read_text())
            self.assertEqual(chair_of(written)["diagnoses"][0]["type"], "scale_mismatch")
            again = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(again.returncode, 1)
            self.assertIn("already exists", again.stderr)


if __name__ == "__main__":
    unittest.main()
