"""Tests of compare_policies.py.

The logic tests replace Blender with recorded answers. The end-to-end test needs
numpy, Pillow, Blender (BLENDER_BIN) and the EXP-002 archive
(GEOMETRIC_VERIFIER_BASELINE_ROOT).
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

PIPELINE = Path(__file__).resolve().parents[1]
REPAIR = PIPELINE.parent / "repair"
sys.path.insert(0, str(PIPELINE))
import compare_policies as cp  # noqa: E402

try:
    import numpy  # noqa: F401
    import PIL  # noqa: F401
    HAVE_IMAGING = True
except ImportError:  # pragma: no cover
    HAVE_IMAGING = False

BLENDER = os.environ.get("BLENDER_BIN") or shutil.which("blender")
BASELINE = os.environ.get("GEOMETRIC_VERIFIER_BASELINE_ROOT")
SCENE = Path(BASELINE or ".") / "scenes/tum_office/blender/whitebox_v6.blend"


class FakeOps:
    """Answers by scene file name; records what each step was shown."""

    def __init__(self, eval_iou, dev_iou, repair_gain):
        self.eval_iou, self.dev_iou, self.repair_gain = eval_iou, dev_iou, repair_gain
        self.calls = []

    def evaluate(self, scene, object_id, masks, out):
        self.calls.append(("evaluate", Path(scene).name, Path(masks).name))
        iou = self.eval_iou.get(Path(scene).name)
        return {"iou": iou, "view_iou": {"9": iou}} if iou is not None else {"iou": None, "error": "x"}

    def select(self, candidates, object_id, masks, out):
        self.calls.append(("select", [name for name, _ in candidates], Path(masks).name))
        scores = [(name, self.dev_iou[name]) for name, _ in candidates]
        import select_asset
        selected, margin = select_asset.choose(scores)
        return {"selected": selected, "margin": margin,
                "candidates": [{"name": n, "score": s} for n, s in scores]}

    def repair(self, scene, object_id, masks, out):
        name = Path(scene).name
        self.calls.append(("repair", name, Path(masks).name))
        gain = self.repair_gain.get(name, 0)
        return {"improved": gain > 0, "repaired_scene": f"/r/repaired-{name}" if gain > 0 else None,
                "score_before": 0.5, "score_after": 0.5 + gain, "verifications": 3,
                "corrections": [{"type": "scale", "applied": [1.05] * 3}] if gain > 0 else []}


def write_manifest(root, names=("chair",), dev=(3,), held_out=(9,), **extra):
    """Minimal manifest tree under `root`; returns the manifest path."""
    objects = []
    for name in names:
        for candidate in cp.CANDIDATES:
            (root / name).mkdir(parents=True, exist_ok=True)
            (root / name / f"{candidate}.blend").write_bytes(b"")
        for role, frames in (("dev", dev), ("eval", held_out)):
            (root / name / role).mkdir(exist_ok=True)
            for frame in frames:
                (root / name / role / f"{frame:06d}.png").write_bytes(b"")
        objects.append({"name": name, "object_id": f"{name}_1",
                        "candidates": {c: f"{name}/{c}.blend" for c in cp.CANDIDATES},
                        "dev_masks": f"{name}/dev", "eval_masks": f"{name}/eval"})
    (root / "views").mkdir(exist_ok=True)
    manifest = root / "manifest.json"
    manifest.write_text(json.dumps({"views": "views", "objects": objects, **extra}))
    return manifest


class LogicTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def run_with(self, ops, **manifest):
        return cp.run(write_manifest(self.root, **manifest), self.root / "out", ops=ops)

    def test_five_conditions_when_selection_prefers_sam3d(self):
        ops = FakeOps(eval_iou={"procedural.blend": 0.60, "sam3d.blend": 0.80,
                                "repaired-procedural.blend": 0.66, "repaired-sam3d.blend": 0.85},
                      dev_iou={"procedural": 0.5, "sam3d": 0.7},
                      repair_gain={"procedural.blend": 0.1, "sam3d.blend": 0.1})
        results = self.run_with(ops)
        conditions = results["objects"][0]["conditions"]
        self.assertEqual({k: c["eval"]["iou"] for k, c in conditions.items()},
                         {"procedural": 0.60, "sam3d": 0.80, "select": 0.80,
                          "procedural_repair": 0.66, "select_repair": 0.85})
        self.assertEqual(conditions["select"]["selection"]["selected"], "sam3d")
        self.assertAlmostEqual(conditions["select"]["selection"]["margin"], 0.2)
        self.assertEqual(conditions["select_repair"]["repair"]["candidate"], "sam3d")
        self.assertEqual(results["mean_iou"]["select_repair"], 0.85)
        # Selection and repair see development masks; only evaluation sees the held-out ones.
        for call in ops.calls:
            self.assertEqual(call[2], "eval" if call[0] == "evaluate" else "dev")
        self.assertEqual(sum(c[0] == "evaluate" for c in ops.calls), 4)  # select reuses sam3d's

    def test_selected_procedural_is_repaired_once(self):
        ops = FakeOps(eval_iou={"procedural.blend": 0.7, "sam3d.blend": 0.4, "repaired-procedural.blend": 0.75},
                      dev_iou={"procedural": 0.6, "sam3d": 0.6}, repair_gain={"procedural.blend": 0.05})
        conditions = self.run_with(ops)["objects"][0]["conditions"]
        self.assertEqual(conditions["select"]["selection"]["selected"], "procedural")  # tie
        self.assertEqual(conditions["select_repair"]["scene"], conditions["procedural_repair"]["scene"])
        self.assertEqual([c[:2] for c in ops.calls if c[0] == "repair"], [("repair", "procedural.blend")])

    def test_repair_without_gain_keeps_the_candidate(self):
        ops = FakeOps(eval_iou={"procedural.blend": 0.7, "sam3d.blend": 0.4},
                      dev_iou={"procedural": 0.6, "sam3d": 0.5}, repair_gain={})
        conditions = self.run_with(ops)["objects"][0]["conditions"]
        self.assertFalse(conditions["procedural_repair"]["repair"]["improved"])
        self.assertEqual(conditions["procedural_repair"]["scene"], conditions["procedural"]["scene"])
        self.assertEqual(conditions["procedural_repair"]["eval"]["iou"], 0.7)

    def test_means_and_table(self):
        ops = FakeOps(eval_iou={"procedural.blend": 0.5, "sam3d.blend": 0.7},
                      dev_iou={"procedural": 0.5, "sam3d": 0.6}, repair_gain={})
        results = self.run_with(ops, names=("cabinet", "chair"))
        self.assertEqual(results["mean_iou"], {"procedural": 0.5, "sam3d": 0.7, "select": 0.7,
                                               "procedural_repair": 0.5, "select_repair": 0.7})
        rows = (self.root / "out" / "table_rows.tex").read_text().splitlines()
        self.assertIn("cabinet, chair, mean", rows[0])
        self.assertEqual(rows[1], r"1 & Procedural only (AHa-3D) &  &  &  & 0.500 & 0.500 & 0.500 \\")
        self.assertEqual(rows[5], r"5 & Selection + repair (full) & \checkmark & \checkmark & \checkmark"
                                  r" & 0.700 & 0.700 & 0.700 \\")
        self.assertEqual(json.loads((self.root / "out" / "results.json").read_text()), results)

    def test_unscored_scene_leaves_a_gap_and_no_mean(self):
        ops = FakeOps(eval_iou={"procedural.blend": 0.5}, dev_iou={"procedural": 0.5, "sam3d": 0.4},
                      repair_gain={})
        results = self.run_with(ops)
        self.assertIsNone(results["mean_iou"]["sam3d"])
        self.assertEqual(results["mean_iou"]["select"], 0.5)
        self.assertIn("2 & SAM 3D only &  &  &  & -- & -- \\\\", cp.table_rows(results))


class ManifestTest(unittest.TestCase):
    def check(self, message, **manifest):
        with tempfile.TemporaryDirectory() as tmp:
            path = write_manifest(Path(tmp), **manifest)
            with self.assertRaisesRegex(ValueError, message):
                cp.load_manifest(path)

    def test_views_must_not_be_both_development_and_evaluation(self):
        self.check("both development and evaluation", dev=(3, 9), held_out=(9, 12))

    def test_masks_and_names_are_required(self):
        self.check("no masks", held_out=())
        self.check("unique names", names=("chair", "chair"))

    def test_candidates_and_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = write_manifest(root, exclude_collections=["REFERENCE_ONLY"])
            manifest = cp.load_manifest(path)
            obj = manifest["objects"][0]
            self.assertEqual(obj["candidates"]["sam3d"], str(root.resolve() / "chair/sam3d.blend"))
            self.assertEqual((obj["dev_frames"], obj["eval_frames"]), ([3], [9]))
            self.assertEqual(manifest["exclude_collections"], ["REFERENCE_ONLY"])
            (root / "chair/sam3d.blend").unlink()
            with self.assertRaisesRegex(ValueError, "no sam3d scene"):
                cp.load_manifest(path)
            self.assertEqual(cp.main(["--manifest", str(path), "--out", str(root / "out")]), 1)


@unittest.skipUnless(HAVE_IMAGING and BLENDER and BASELINE and SCENE.is_file(),
                     "needs numpy, Pillow, Blender (BLENDER_BIN) and GEOMETRIC_VERIFIER_BASELINE_ROOT")
class RealSceneTest(unittest.TestCase):
    def test_repair_on_one_view_improves_the_held_out_view(self):
        """Desk enlarged 8% vs. 20%; frame 0 is the development view, 193 held out."""
        import silhouette_verifier as sv
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            masks = sv.SilhouetteVerifier(BLENDER, tmp / "views").render(SCENE, tmp / "reference")
            for role, frame in (("dev", 0), ("eval", 193)):
                (tmp / role).mkdir()
                shutil.copyfile(masks / sv.mask_name(frame), tmp / role / sv.mask_name(frame))
            for name, factor in (("procedural", 1.08), ("sam3d", 1.2)):
                plan = tmp / f"{name}.json"
                plan.write_text(json.dumps({"actions": [
                    {"object_id": "desk_front_1", "type": "scale", "applied": [factor] * 3}]}))
                subprocess.run([BLENDER, "-b", str(SCENE), "--python", str(REPAIR / "apply_repair.py"),
                                "--", "--plan", str(plan), "--out", str(tmp / name)],
                               check=True, capture_output=True)
            (tmp / "manifest.json").write_text(json.dumps({"views": "views", "objects": [{
                "name": "desk", "object_id": "desk_front_1",
                "candidates": {"procedural": "procedural/room.blend", "sam3d": "sam3d/room.blend"},
                "dev_masks": "dev", "eval_masks": "eval"}]}))

            results = cp.run(tmp / "manifest.json", tmp / "out", blender=BLENDER)
            obj = results["objects"][0]
            iou = {key: c["eval"]["iou"] for key, c in obj["conditions"].items()}
            self.assertEqual((obj["dev_frames"], obj["eval_frames"]), ([0], [193]))
            self.assertEqual(obj["conditions"]["select"]["selection"]["selected"], "procedural")
            self.assertGreater(iou["procedural"], iou["sam3d"])
            self.assertEqual(iou["select"], iou["procedural"])
            self.assertTrue(obj["conditions"]["procedural_repair"]["repair"]["improved"])
            self.assertGreater(iou["procedural_repair"], iou["procedural"] + 0.1)
            self.assertEqual(iou["select_repair"], iou["procedural_repair"])
            self.assertEqual(list(obj["conditions"]["procedural"]["eval"]["view_iou"]), ["193"])
            self.assertEqual(len((tmp / "out" / "table_rows.tex").read_text().splitlines()), 6)


if __name__ == "__main__":
    unittest.main()
