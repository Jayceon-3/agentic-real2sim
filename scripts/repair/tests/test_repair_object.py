"""repair_object.py: the report, the refusals, and one run on the archived scene."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

TESTS = Path(__file__).resolve().parent
SCRIPT = TESTS.parent / "repair_object.py"
sys.path.insert(0, str(TESTS.parent))
import repair_object  # noqa: E402

BLENDER = os.environ.get("BLENDER_BIN") or shutil.which("blender")
BASELINE = os.environ.get("GEOMETRIC_VERIFIER_BASELINE_ROOT")
SCENE = Path(BASELINE or "") / "scenes/tum_office/blender/whitebox_v6.blend"


def feedback(score, f0, f193):
    return {"objects": [{"score": score, "metrics": {"iou_f0": f0, "iou_f193": f193}}]}


def log(final_score, actions):
    return {"run": {"source": "/s/room.blend", "reference": "/masks"},
            "objects": {"desk_front_1": {"initial_score": 0.75, "final_score": final_score,
                                         "verifications": 3}},
            "rounds": [{"actions": [a]} for a in actions], "totals": {"wall_s": 9.5}}


def action(kept, applied, object_id="desk_front_1"):
    return {"object_id": object_id, "type": "translate", "applied": applied, "kept": kept}


class ReportTest(unittest.TestCase):
    def test_kept_corrections_make_an_improved_report(self):
        report = repair_object.build_report(
            log(0.80, [action(False, [0.025, 0, 0]), action(True, [-0.025, 0, 0])]),
            [feedback(0.75, 0.7, 0.8), feedback(0.71, 0.6, 0.82), feedback(0.80, 0.76, 0.84)],
            "desk_front_1", Path("/out/repaired.blend"))
        self.assertTrue(report["improved"])
        self.assertEqual(report["corrections"], [{"type": "translate", "applied": [-0.025, 0, 0]}])
        self.assertEqual((report["score_before"], report["score_after"]), (0.75, 0.80))
        self.assertEqual(report["view_iou_before"], {"0": 0.7, "193": 0.8})
        self.assertEqual(report["view_iou_after"], {"0": 0.76, "193": 0.84})
        self.assertEqual(report["repaired_scene"], "/out/repaired.blend")
        self.assertEqual((report["verifications"], report["seconds"]), (3, 9.5))

    def test_nothing_kept_means_no_repaired_scene(self):
        report = repair_object.build_report(
            log(0.75, [action(False, [0.025, 0, 0]), action(True, [0.1, 0, 0], "monitor")]),
            [feedback(0.75, 0.7, 0.8), feedback(0.71, 0.6, 0.82)], "desk_front_1", Path("/out/r.blend"))
        self.assertFalse(report["improved"])
        self.assertEqual(report["corrections"], [])
        self.assertIsNone(report["repaired_scene"])
        self.assertEqual(report["view_iou_after"], report["view_iou_before"])


class RefusalTest(unittest.TestCase):
    def refuse(self, tmp, *args):
        done = subprocess.run([sys.executable, str(SCRIPT), "--scene", "s.blend", "--out",
                               str(Path(tmp) / "out"), *args], capture_output=True, text=True, cwd=tmp)
        self.assertEqual(done.returncode, 1)
        self.assertFalse((Path(tmp) / "out").exists())
        return done.stderr

    def test_bad_requests_fail_before_anything_is_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            masks = Path(tmp) / "masks"
            masks.mkdir()
            self.assertIn("no reference masks", self.refuse(
                tmp, "--object-id", "chair", "--reference", str(masks)))
            for name in ("000000.png", "000193.png"):
                (masks / name).write_bytes(b"")
            self.assertIn("no reconstruction cameras", self.refuse(
                tmp, "--object-id", "chair", "--reference", str(masks), "--baseline-root", tmp))
            views = Path(tmp) / "views"
            views.mkdir()
            self.assertIn("no views.json", self.refuse(
                tmp, "--object-id", "chair", "--reference", str(masks), "--views", str(views)))
            (views / "views.json").write_text(json.dumps({"views": [{"source_frame": 0}]}))
            self.assertIn("reference frames [193]", self.refuse(
                tmp, "--object-id", "chair", "--reference", str(masks), "--views", str(views)))


@unittest.skipUnless(BLENDER and BASELINE and SCENE.is_file(),
                     "needs Blender (BLENDER_BIN) and GEOMETRIC_VERIFIER_BASELINE_ROOT")
class ArchivedSceneTest(unittest.TestCase):
    def test_scene_matching_its_reference_is_left_alone(self):
        before = hashlib.sha256(SCENE.read_bytes()).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            made = subprocess.run([sys.executable, str(SCRIPT.parent / "silhouette_verifier.py"),
                                   "--scene", str(SCENE), "--out", str(tmp / "ref"),
                                   "--render-reference", "--blender", BLENDER], capture_output=True, text=True)
            self.assertEqual(made.returncode, 0, made.stderr)
            done = subprocess.run([sys.executable, str(SCRIPT), "--scene", str(SCENE),
                                   "--object-id", "desk_front_1", "--reference", str(tmp / "ref/rendered_masks"),
                                   "--out", str(tmp / "out"), "--baseline-root", BASELINE,
                                   "--blender", BLENDER], capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            report = json.loads((tmp / "out/report.json").read_text())
            self.assertEqual((report["score_before"], report["improved"], report["verifications"]),
                             (1.0, False, 1))
            self.assertFalse((tmp / "out/repaired.blend").exists())
            self.assertIn("keep the original scene", done.stdout)
        self.assertEqual(hashlib.sha256(SCENE.read_bytes()).hexdigest(), before)

    def test_ignore_regions_reach_the_loop(self):
        """A reference mask damaged inside its ignore region still scores 1.0 in the loop."""
        import numpy as np
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            made = subprocess.run([sys.executable, str(SCRIPT.parent / "silhouette_verifier.py"),
                                   "--scene", str(SCENE), "--out", str(tmp / "ref"),
                                   "--render-reference", "--blender", BLENDER], capture_output=True, text=True)
            self.assertEqual(made.returncode, 0, made.stderr)
            masks = tmp / "ref/rendered_masks"
            with Image.open(masks / "000000.png") as image:
                mask = np.asarray(image.convert("L")).copy()
            columns = np.flatnonzero(mask.any(axis=0))
            middle = int(columns[len(columns) // 2])
            ignore = np.zeros_like(mask)
            ignore[:, :middle] = 255
            self.assertGreater(int(mask[:, :middle].sum()), 0)
            mask[:, :middle] = 0  # the annotation loses the left half of the desk...
            Image.fromarray(mask).save(masks / "000000.png")
            (masks / "ignore").mkdir()
            Image.fromarray(ignore).save(masks / "ignore/000000.png")  # ...which is not scored

            report = repair_object.run(SCENE, "desk_front_1", masks, tmp / "out",
                                       baseline_root=BASELINE, blender=BLENDER)
            self.assertEqual((report["score_before"], report["improved"], report["verifications"]),
                             (1.0, False, 1))
            self.assertTrue((tmp / "out/loop/reference/ignore/000000.png").is_file())


if __name__ == "__main__":
    unittest.main()
