"""Tests of office48_views.py on a small synthetic bundle (numpy and Pillow)."""
import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest

PIPELINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PIPELINE))

try:
    import numpy as np
    from PIL import Image
    import office48_views as ov
    import compare_policies as cp
except ImportError:  # pragma: no cover
    np = None

SIZE = (8, 6)


def make_bundle(root, views=None, scenes=None):
    """Bundle with one object ('chair'), 12 cameras and the CSV indexes."""
    camera = root / ov.CAMERA_NPZ
    camera.parent.mkdir(parents=True)
    c2w = np.tile(np.eye(4), (12, 1, 1))
    c2w[:, 0, 3] = np.arange(12)
    k = np.tile(np.array([[10., 0, 4.], [0, 10., 3.], [0, 0, 1]]), (12, 1, 1))
    np.savez(camera, c2w=c2w, K=k, time_seconds=np.arange(12) / 30, image_size=np.array(SIZE))
    views = views or [("chair", 1, "generation", ""), ("chair", 2, "alignment", "y"),
                      ("chair", 5, "alignment", ""), ("chair", 7, "evaluation", ""),
                      ("chair", 9, "evaluation", "")]
    rows = []
    for name, frame, role, ignore in views:
        folder = root / "inputs" / name
        folder.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", SIZE, (frame, 0, 0)).save(folder / f"{frame}-image.png")
        mask = np.zeros(SIZE[::-1], dtype=np.uint8)
        mask[1:4, 1:5] = 255
        Image.fromarray(mask).save(folder / f"{frame}-mask.png")
        if ignore:
            Image.fromarray(mask).save(folder / f"{frame}-ignore.png")
        rows.append({"object": name, "target_id": f"furniture/{name}", "frame": frame, "role": role,
                     "reviewed": "True", "image": f"inputs/{name}/{frame}-image.png",
                     "mask": f"inputs/{name}/{frame}-mask.png",
                     "ignore": f"inputs/{name}/{frame}-ignore.png" if ignore else ""})
    with open(root / "source_views.csv", "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    scenes = scenes or [(ov.COHORT, "chair", "A", ""), (ov.COHORT, "chair", "B", "42"),
                        (ov.COHORT, "chair", "B", "43"), ("supplement", "chair", "A", "")]
    with open(root / "all_scenes.csv", "w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["cohort", "object", "condition", "seed", "scene", "placement"])
        for cohort, name, condition, seed in scenes:
            scene = root / "scenes" / f"{cohort}-{name}-{condition}{seed}.blend"
            scene.parent.mkdir(exist_ok=True)
            scene.write_bytes(b"")
            writer.writerow([cohort, name, condition, seed, str(scene.relative_to(root)), ""])
    return root


@unittest.skipUnless(np is not None, "numpy and Pillow are required")
class PrepareTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_views_masks_and_manifest(self):
        bundle = make_bundle(self.root / "bundle")
        out = self.root / "out"
        manifest = ov.prepare(bundle, out)
        obj = manifest["objects"][0]
        self.assertEqual((obj["name"], obj["object_id"]), ("chair", "furniture/chair"))
        self.assertEqual((obj["dev_frames"], obj["eval_frames"]), ([2, 5], [7, 9]))
        self.assertEqual([p.name for p in (out / "masks/chair/generation").iterdir()], ["000001.png"])
        self.assertTrue(obj["candidates"]["procedural"].endswith(f"{ov.COHORT}-chair-A.blend"))
        self.assertTrue(obj["candidates"]["sam3d"].endswith(f"{ov.COHORT}-chair-B42.blend"))
        self.assertEqual(sorted(p.name for p in (out / "masks/chair/dev").glob("*.png")),
                         ["000002.png", "000005.png"])
        self.assertEqual([p.name for p in (out / "masks/chair/dev/ignore").iterdir()], ["000002.png"])
        self.assertFalse((out / "masks/chair/eval/ignore").exists())

        cameras = json.loads((out / "views/cameras.json").read_text())
        self.assertIn("OpenCV", cameras["convention"])
        self.assertEqual(cameras["processed_size_wh"], list(SIZE))
        self.assertEqual([f["source_frame"] for f in cameras["frames"]], [1, 2, 5, 7, 9])
        frame = cameras["frames"][2]
        self.assertEqual(frame["intrinsics"][0], [10.0, 0.0, 3.5])  # 4.0 at pixel boundaries
        self.assertEqual(frame["intrinsics"][1], [0.0, 10.0, 2.5])
        self.assertEqual((frame["c2w"][0][3], round(frame["timestamp_seconds"] * 30)), (5.0, 5))

        views = json.loads((out / "views/views.json").read_text())
        self.assertEqual(views["cameras_sha256"], ov.sha(out / "views/cameras.json"))
        self.assertEqual(views["cameras"], "cameras.json")  # relative, so the folder can be copied
        self.assertEqual(views["views"][0]["camera"], cameras["frames"][0])
        self.assertEqual(views["views"][1]["image_sha256"], ov.sha(out / "views/source_frames/000002.png"))

        # The manifest is what compare_policies.py reads.
        loaded = cp.load_manifest(out / "manifest.json")
        self.assertEqual(loaded["objects"][0]["eval_frames"], [7, 9])
        self.assertEqual(ov.prepare(bundle, self.root / "seed43", seed=43)["objects"][0]["candidates"]["sam3d"],
                         str(bundle / "scenes" / f"{ov.COHORT}-chair-B43.blend"))

    def test_bad_bundles_are_refused(self):
        bundle = make_bundle(self.root / "bundle")
        with self.assertRaisesRegex(ValueError, "0 B scenes with seed 7"):
            ov.prepare(bundle, self.root / "a", seed=7)
        ov.prepare(bundle, self.root / "b")
        with self.assertRaisesRegex(ValueError, "already exists"):
            ov.prepare(bundle, self.root / "b")
        Image.new("L", SIZE, 128).save(bundle / "inputs/chair/5-mask.png")
        with self.assertRaisesRegex(ValueError, "not a binary"):
            ov.prepare(bundle, self.root / "c")
        Image.new("L", SIZE, 0).save(bundle / "inputs/chair/5-mask.png")
        with self.assertRaisesRegex(ValueError, "empty reference mask"):
            ov.prepare(bundle, self.root / "d")
        self.assertEqual(ov.main(["--bundle", str(bundle), "--out", str(self.root / "e")]), 1)

    def test_shared_frame_must_be_the_same_image(self):
        views = [("chair", 2, "alignment", ""), ("chair", 7, "evaluation", ""),
                 ("desk", 2, "alignment", ""), ("desk", 9, "evaluation", "")]
        scenes = [(ov.COHORT, name, condition, seed) for name in ("chair", "desk")
                  for condition, seed in (("A", ""), ("B", "42"))]
        bundle = make_bundle(self.root / "bundle", views, scenes)
        self.assertEqual([o["name"] for o in ov.prepare(bundle, self.root / "ok")["objects"]], ["chair", "desk"])
        Image.new("RGB", SIZE, (9, 9, 9)).save(bundle / "inputs/desk/2-image.png")
        with self.assertRaisesRegex(ValueError, "differs from"):
            ov.prepare(bundle, self.root / "bad")
        views.append(("desk", 40, "evaluation", ""))
        with self.assertRaisesRegex(ValueError, "outside the 12 cameras"):
            ov.prepare(make_bundle(self.root / "bundle2", views, scenes), self.root / "bad2")


if __name__ == "__main__":
    unittest.main()
