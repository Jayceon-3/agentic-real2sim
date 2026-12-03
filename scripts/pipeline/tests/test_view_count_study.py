"""Tests of view_count_study.py; Blender is replaced by recorded answers."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

PIPELINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PIPELINE))
import view_count_study as vc  # noqa: E402


class FoldTest(unittest.TestCase):
    def test_every_view_is_held_out_once_and_fits_are_shuffled_remainders(self):
        frames = [0, 30, 195, 225, 240, 270]
        folds = vc.make_folds(frames, name="chair")
        self.assertEqual(sorted(f for test, _ in folds for f in test), frames)
        for test, order in folds:
            self.assertEqual(len(test), 2)
            self.assertEqual(sorted(order + test), frames)
        self.assertEqual(folds, vc.make_folds(frames, name="chair"))        # seeded
        self.assertNotEqual(folds, vc.make_folds(frames, seed=1, name="chair"))
        self.assertEqual(len(vc.make_folds(frames, test_size=3)), 2)

    def test_too_few_views(self):
        with self.assertRaises(ValueError):
            vc.make_folds([1, 2], test_size=2)


def write_prepared(root):
    """Prepared directory with one object and six one-byte masks, one with an ignore region."""
    layout = {"generation": [1], "dev": [2, 5], "eval": [7, 9, 11]}
    for role, frames in layout.items():
        folder = root / "masks/chair" / role
        folder.mkdir(parents=True)
        for frame in frames:
            (folder / f"{frame:06d}.png").write_bytes(b"m")
    (root / "masks/chair/dev/ignore").mkdir()
    (root / "masks/chair/dev/ignore/000005.png").write_bytes(b"i")
    (root / "views").mkdir()
    for name in ("a.blend", "b.blend", "room.blend"):
        (root / name).write_bytes(b"")
    (root / "manifest.json").write_text(json.dumps({"views": "views", "objects": [{
        "name": "chair", "object_id": "furniture/chair",
        "candidates": {"procedural": "a.blend", "sam3d": "b.blend"},
        "dev_masks": "masks/chair/dev", "eval_masks": "masks/chair/eval"}]}))
    return root


class FakeOps:
    """Repair helps on the held-out views only from three fitting views on."""

    def __init__(self):
        self.seen = []

    def frames(self, folder):
        return sorted(int(p.stem) for p in Path(folder).glob("*.png"))

    def evaluate(self, scene, object_id, masks, out):
        k = int(Path(scene).name.split("k")[1].split(".")[0]) if "repaired" in str(scene) else 0
        return {"iou": 0.5 + (0.1 if k >= 3 else -0.05 if k else 0.0)}

    def repair(self, scene, object_id, masks, out):
        fit = self.frames(masks)
        self.seen.append((fit, (Path(masks) / "ignore").is_dir()))
        return {"improved": True, "repaired_scene": f"/x/repaired-k{len(fit)}.blend",
                "score_before": 0.4, "score_after": 0.4 + 0.1 / len(fit), "verifications": 8,
                "corrections": [{"type": "translate", "applied": [0.025, 0, 0]}]}


class StudyTest(unittest.TestCase):
    def test_runs_and_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = write_prepared(Path(tmp))
            ops = FakeOps()
            results = vc.run(root, root / "room.blend", root / "out", ops=ops, jobs=3)
            runs = results["runs"]
            self.assertEqual(len(runs), 3 * 4)  # three folds, k = 1..4
            for run in runs:
                self.assertFalse(set(run["fit_views"]) & set(run["test_views"]))
                self.assertEqual(len(run["fit_views"]), run["k"])
            by_fold = {}
            for run in runs:
                by_fold.setdefault(tuple(run["test_views"]), []).append(run["fit_views"])
            for fits in by_fold.values():  # nested fitting sets within a fold
                for small, large in zip(fits, fits[1:]):
                    self.assertEqual(large[:len(small)], small)
            # The ignore region travels with its view and only with it.
            self.assertTrue(all(has_ignore == (5 in fit) for fit, has_ignore in ops.seen))

            summary = {row["k"]: row for row in results["summary"]}
            self.assertAlmostEqual(summary[1]["mean_test_gain"], -0.05)
            self.assertAlmostEqual(summary[3]["mean_test_gain"], 0.1)
            self.assertEqual((summary[2]["test_worse"], summary[4]["test_better"], summary[4]["runs"]), (3, 3, 3))
            self.assertAlmostEqual(summary[2]["mean_fit_gain"], 0.05)
            self.assertEqual(results["by_object"]["chair"], results["summary"])
            self.assertEqual(json.loads((root / "out/results.json").read_text()), results)

    def test_refusals(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = write_prepared(Path(tmp))
            with self.assertRaisesRegex(ValueError, "no scene"):
                vc.run(root, root / "none.blend", root / "out", ops=FakeOps())
            with self.assertRaisesRegex(ValueError, "already exists"):
                vc.run(root, root / "room.blend", root, ops=FakeOps())
            with self.assertRaisesRegex(ValueError, "no manifest object"):
                vc.run(root, root / "room.blend", root / "out", ops=FakeOps(), objects=["desk"])
            self.assertFalse((root / "out").exists())


if __name__ == "__main__":
    unittest.main()
