"""End-to-end runs of run_loop.py through real Blender on a synthetic scene."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

BLENDER = os.environ.get("BLENDER_BIN") or shutil.which("blender")
TESTS = Path(__file__).resolve().parent
SCRIPT = TESTS.parent / "run_loop.py"


@unittest.skipUnless(BLENDER, "Blender not found; set BLENDER_BIN")
class RunLoopTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.source = cls.dir / "clean.blend"
        subprocess.run([BLENDER, "-b", "--factory-startup", "--python",
                        str(TESTS / "build_fixture_scene.py"), "--", str(cls.source)],
                       check=True, capture_output=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_loop(self, name, actions, *extra):
        inject = self.dir / f"{name}.json"
        inject.write_text(json.dumps({"actions": actions}))
        out = self.dir / name
        done = subprocess.run([sys.executable, str(SCRIPT), "--source", str(self.source),
                               "--inject", str(inject), "--out", str(out), "--blender", BLENDER,
                               *extra], capture_output=True, text=True)
        return done, out

    def test_sized_feedback_repairs_two_errors_in_one_round(self):
        source_hash = hashlib.sha256(self.source.read_bytes()).hexdigest()
        done, out = self.run_loop("sized", [
            {"object_id": "chair", "type": "scale", "applied": [1.08, 1.08, 1.08]},
            {"object_id": "desk", "type": "translate", "applied": [0.04, 0.03, 0.0]}])
        self.assertEqual(done.returncode, 0, done.stderr)
        log = json.loads((out / "loop_log.json").read_text())
        self.assertEqual({o: e["outcome"] for o, e in log["objects"].items()},
                         {"chair": "pass", "desk": "pass", "monitor": "pass"})
        self.assertLess(log["objects"]["chair"]["initial_score"], 0.8)
        self.assertGreater(log["objects"]["chair"]["final_score"], 0.999)
        self.assertEqual(log["rounds"][0]["deferred"], ["monitor"])
        self.assertEqual((log["totals"]["rounds"], log["totals"]["verifier_calls"]), (1, 2))
        self.assertEqual(log["final_candidate"], "trial-001/room.blend")
        self.assertEqual(log["run"]["source_sha256"], source_hash)
        self.assertEqual(hashlib.sha256(self.source.read_bytes()).hexdigest(), source_hash)
        for name in ("source/room.blend", "truth.json", "candidate-000/repair_log.json",
                     "plans/trial-001.json", "trial-001/room.blend",
                     "verify-000/feedback.json", "verify-001/boxes.json"):
            self.assertTrue((out / name).is_file(), name)
        self.assertIn("still failing 0", done.stdout)

        again, _ = self.run_loop("sized", [])
        self.assertEqual(again.returncode, 1)
        self.assertIn("already exists", again.stderr)

    def test_typed_feedback_repairs_by_probing(self):
        done, out = self.run_loop(
            "typed", [{"object_id": "chair", "type": "scale", "applied": [1.08, 1.08, 1.08]}],
            "--mode", "typed")
        self.assertEqual(done.returncode, 0, done.stderr)
        log = json.loads((out / "loop_log.json").read_text())
        chair = log["objects"]["chair"]
        self.assertEqual(chair["outcome"], "pass")
        self.assertGreater(chair["verifications"], 2)
        self.assertTrue(all(a["mode"] == "probe" for r in log["rounds"] for a in r["actions"]))
        self.assertTrue((out / log["final_candidate"]).is_file())

    def test_needs_an_injection_or_a_reference(self):
        for extra, message in (((), "nothing to repair"),
                               (("--reference", str(self.dir)), "needs --verifier silhouette")):
            done = subprocess.run([sys.executable, str(SCRIPT), "--source", str(self.source),
                                   "--out", str(self.dir / "refused"), "--blender", BLENDER, *extra],
                                  capture_output=True, text=True)
            self.assertEqual(done.returncode, 1)
            self.assertIn(message, done.stderr)
            self.assertFalse((self.dir / "refused").exists())

    def test_bad_injection_plan_fails_cleanly(self):
        done, _ = self.run_loop("bad", [{"object_id": "ghost", "type": "scale", "applied": [1, 1, 1]}])
        self.assertEqual(done.returncode, 1)
        self.assertIn("instance_id 'ghost'", done.stderr)


BASELINE = os.environ.get("GEOMETRIC_VERIFIER_BASELINE_ROOT")


@unittest.skipUnless(BLENDER and BASELINE and (Path(BASELINE) / "scenes/tum_office/blender/whitebox_v6.blend").is_file(),
                     "needs Blender (BLENDER_BIN) and GEOMETRIC_VERIFIER_BASELINE_ROOT")
class SilhouetteLoopTest(unittest.TestCase):
    def test_enlarged_desk_is_repaired_from_silhouettes_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            inject = tmp / "inject.json"
            inject.write_text(json.dumps({"actions": [
                {"object_id": "desk_front_1", "type": "scale", "applied": [1.08, 1.08, 1.08]}]}))
            done = subprocess.run([sys.executable, str(SCRIPT), "--verifier", "silhouette",
                                   "--inject", str(inject), "--out", str(tmp / "run"),
                                   "--blender", BLENDER], capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            log = json.loads((tmp / "run" / "loop_log.json").read_text())
            desk = log["objects"]["desk_front_1"]
            self.assertEqual(log["run"]["verifier"],
                             {"name": "task2-silhouette", "mode": "sized", "pass_iou": 0.9})
            self.assertLess(desk["initial_score"], 0.8)
            self.assertEqual(desk["outcome"], "pass")
            self.assertGreaterEqual(desk["final_score"], 0.9)
            first = log["rounds"][0]["actions"][0]
            self.assertEqual((first["type"], first["mode"], first["kept"]), ("scale", "direct", True))
            self.assertEqual(list(log["objects"]), ["desk_front_1"])
            for name in ("reference/rendered_masks/000000.png", "verify-000/feedback.json",
                         "verify-000/silhouette/rendered_masks/000193.png"):
                self.assertTrue((tmp / "run" / name).is_file(), name)

    def test_given_scene_is_repaired_towards_external_reference_masks(self):
        """No injection: the reference is the masks of a desk 8% smaller than the scene's."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            inject = tmp / "inject.json"
            inject.write_text(json.dumps({"actions": [
                {"object_id": "desk_front_1", "type": "scale", "applied": [0.92, 0.92, 0.92]}]}))
            base = [sys.executable, str(SCRIPT), "--verifier", "silhouette", "--blender", BLENDER]
            first = subprocess.run([*base, "--inject", str(inject), "--mode", "score-only",
                                    "--out", str(tmp / "small")], capture_output=True, text=True)
            self.assertEqual(first.returncode, 0, first.stderr)
            masks = tmp / "small/verify-000/silhouette/rendered_masks"
            done = subprocess.run([*base, "--reference", str(masks), "--out", str(tmp / "run")],
                                  capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            log = json.loads((tmp / "run" / "loop_log.json").read_text())
            desk = log["objects"]["desk_front_1"]
            self.assertEqual((log["run"]["injected"], log["run"]["reference"]), ([], str(masks.resolve())))
            self.assertLess(desk["initial_score"], 0.8)
            self.assertEqual(desk["outcome"], "pass")
            self.assertFalse((tmp / "run/candidate-000").exists())
            self.assertFalse((tmp / "run/reference/rendered_masks").exists())
            self.assertEqual((tmp / "run/reference/000193.png").read_bytes(),
                             (masks / "000193.png").read_bytes())


if __name__ == "__main__":
    unittest.main()
