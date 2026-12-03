"""Tests of the Task 2 silhouette verifier adapter.

Scoring tests need numpy and Pillow. The end-to-end test also needs Blender
(BLENDER_BIN) and the EXP-002 archive (GEOMETRIC_VERIFIER_BASELINE_ROOT).
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import silhouette_verifier as sv  # noqa: E402

try:
    import numpy as np
    from PIL import Image
except ImportError:  # pragma: no cover
    np = None

BLENDER = os.environ.get("BLENDER_BIN") or shutil.which("blender")
BASELINE = os.environ.get("GEOMETRIC_VERIFIER_BASELINE_ROOT")
SCENE = Path(BASELINE or ".") / "scenes/tum_office/blender/whitebox_v6.blend"
REPAIR = Path(__file__).resolve().parents[1]


def write_mask(directory, frame, box, size=(60, 40)):
    """Binary PNG with one filled rectangle box=(x0, y0, x1, y1), or empty if box is None."""
    pixels = np.zeros((size[1], size[0]), dtype=np.uint8)
    if box:
        pixels[box[1]:box[3], box[0]:box[2]] = 255
    Path(directory).mkdir(parents=True, exist_ok=True)
    Image.fromarray(pixels).save(Path(directory) / sv.mask_name(frame))


@unittest.skipUnless(np is not None, "numpy and Pillow are required")
class ScoringTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ref, self.out = Path(self.tmp.name) / "ref", Path(self.tmp.name) / "out"
        for frame in sv.FRAMES:
            write_mask(self.ref, frame, (10, 10, 30, 30))

    def tearDown(self):
        self.tmp.cleanup()

    def feedback(self, boxes, **kwargs):
        for frame, box in zip(sv.FRAMES, boxes):
            write_mask(self.out, frame, box)
        views, aggregate = sv.score_views(self.ref, self.out)
        return sv.to_feedback("room.blend", views, aggregate, **kwargs)["objects"][0]

    def test_identical_masks_pass(self):
        record = self.feedback([(10, 10, 30, 30)] * 2)
        self.assertEqual((record["object_id"], record["status"], record["diagnoses"]),
                         ("desk_front_1", "pass", []))
        self.assertEqual(record["score"], 1.0)
        self.assertEqual(record["metrics"]["area_ratio_f0"], 1.0)
        self.assertEqual(record["views"], ["0", "193"])

    def test_metrics_keep_task2_sign_conventions(self):
        record = self.feedback([(10, 10, 40, 30), (14, 10, 34, 30)])
        metrics = record["metrics"]
        self.assertEqual(record["status"], "fail")
        self.assertAlmostEqual(metrics["area_ratio_f0"], 1.5)       # rendered / reference
        self.assertAlmostEqual(metrics["iou_f0"], 400 / 600)
        self.assertEqual(metrics["bbox_dw_px_f0"], 10.0)            # rendered minus reference
        self.assertEqual(metrics["bbox_dh_px_f0"], 0.0)
        self.assertAlmostEqual(metrics["centroid_dx_px_f193"], 4.0)  # +x is right
        self.assertAlmostEqual(metrics["precision_f0"], 400 / 600)
        self.assertAlmostEqual(metrics["recall_f0"], 1.0)
        self.assertAlmostEqual(record["score"], (400 / 600 + 320 / 480) / 2)

    def test_failure_without_rules_names_no_cause(self):
        record = self.feedback([(10, 10, 40, 30)] * 2)
        self.assertEqual(record["diagnoses"], [{"type": "silhouette_mismatch", "confidence": 0.9}])

    def test_diagnose_hook_and_threshold(self):
        hook = lambda views: [{"type": "scale_mismatch", "confidence": 0.8}]  # noqa: E731
        record = self.feedback([(10, 10, 31, 30)] * 2, diagnose=hook)
        self.assertEqual((record["status"], record["diagnoses"]), ("pass", []))
        self.out = self.out.with_name("out2")
        record = self.feedback([(10, 10, 31, 30)] * 2, diagnose=hook, pass_iou=0.99)
        self.assertEqual(record["diagnoses"], [{"type": "scale_mismatch", "confidence": 0.8}])

    def test_ignore_region_is_left_out_of_both_masks(self):
        """|G & P & V| / |(G | P) & V| with V the pixels outside ignore/NNNNNN.png."""
        plain = self.feedback([(10, 10, 40, 30), (10, 10, 30, 30)])
        self.assertAlmostEqual(plain["metrics"]["iou_f0"], 400 / 600)
        write_mask(self.ref / sv.IGNORE_DIR, sv.FRAMES[0], (30, 0, 60, 40))  # hides the excess
        self.out = self.out.with_name("out-ignore")
        record = self.feedback([(10, 10, 40, 30), (10, 10, 30, 30)])
        self.assertEqual(record["metrics"]["iou_f0"], 1.0)
        self.assertEqual(record["metrics"]["area_ratio_f0"], 1.0)
        self.assertEqual(record["views"], ["0", "193"])  # the ignore folder adds no view
        self.assertEqual(sv.mask_frames(self.ref), list(sv.FRAMES))

    def test_no_valid_view_is_unknown(self):
        for frame in sv.FRAMES:
            write_mask(self.ref, frame, None)
        record = self.feedback([None, None])
        self.assertEqual((record["status"], record["diagnoses"]), ("unknown", []))

    def test_one_sided_empty_view_scores_zero(self):
        record = self.feedback([None, (10, 10, 30, 30)])
        self.assertEqual(record["metrics"]["iou_f0"], 0.0)
        self.assertAlmostEqual(record["score"], 0.5)
        self.assertNotIn("centroid_dx_px_f0", record["metrics"])


class FrameSelectionTest(unittest.TestCase):
    def test_frames_come_from_reference_mask_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("000045.png", "000270.png", "notes.png", "45.png", "000030.txt"):
                (Path(tmp) / name).write_bytes(b"")
            self.assertEqual(sv.mask_frames(tmp), [45, 270])
            verifier = sv.SilhouetteVerifier("blender", Path(tmp) / "prepared", reference_dir=tmp,
                                             baseline_root=tmp, object_id="chair")
            self.assertEqual((verifier.frames, verifier.object_id), ((45, 270), "chair"))

    def test_prepared_views_need_no_archive(self):
        with tempfile.TemporaryDirectory() as tmp:
            views = Path(tmp) / "views"
            views.mkdir()
            with self.assertRaises(RuntimeError):
                sv.SilhouetteVerifier("blender", views, views=views, baseline_root="")
            (views / "views.json").write_text(json.dumps({"views": [{"source_frame": 3}, {"source_frame": 9}]}))
            env = os.environ.pop("GEOMETRIC_VERIFIER_BASELINE_ROOT", None)
            try:
                verifier = sv.SilhouetteVerifier("blender", Path(tmp) / "unused", views=views)
            finally:
                if env is not None:
                    os.environ["GEOMETRIC_VERIFIER_BASELINE_ROOT"] = env
            self.assertEqual((verifier.prepared_dir, verifier.frames), (views.resolve(), (3, 9)))

    @unittest.skipUnless(np is not None, "numpy and Pillow are required")
    def test_feedback_names_the_object_and_its_frames(self):
        with tempfile.TemporaryDirectory() as tmp:
            for frame in (45, 270):
                write_mask(Path(tmp) / "ref", frame, (10, 10, 30, 30))
                write_mask(Path(tmp) / "out", frame, (10, 10, 30, 30))
            views, aggregate = sv.score_views(Path(tmp) / "ref", Path(tmp) / "out", (45, 270))
            record = sv.to_feedback("room.blend", views, aggregate, object_id="chair")["objects"][0]
            self.assertEqual((record["object_id"], record["views"]), ("chair", ["45", "270"]))
            self.assertIn("iou_f270", record["metrics"])


@unittest.skipUnless(np is not None and BLENDER and BASELINE and SCENE.is_file(),
                     "needs Blender (BLENDER_BIN) and GEOMETRIC_VERIFIER_BASELINE_ROOT")
class RealSceneTest(unittest.TestCase):
    def test_clean_scene_passes_and_enlarged_desk_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            verifier = sv.SilhouetteVerifier(BLENDER, tmp / "prepared")
            verifier.reference_dir = verifier.render(SCENE, tmp / "reference")
            clean = verifier.verify(SCENE, tmp / "clean")["objects"][0]
            self.assertEqual((clean["status"], clean["score"]), ("pass", 1.0))

            plan = tmp / "plan.json"
            plan.write_text(json.dumps({"actions": [
                {"object_id": "desk_front_1", "type": "scale", "applied": [1.08] * 3}]}))
            subprocess.run([BLENDER, "-b", str(SCENE), "--python", str(REPAIR / "apply_repair.py"),
                            "--", "--plan", str(plan), "--out", str(tmp / "big")],
                           check=True, capture_output=True)
            big = verifier.verify(tmp / "big" / "room.blend", tmp / "verify-big")["objects"][0]
            self.assertEqual(big["status"], "fail")
            self.assertLess(big["score"], 0.8)
            for frame in sv.FRAMES:
                self.assertGreater(big["metrics"][f"area_ratio_f{frame}"], 1.08)
            scale = big["diagnoses"][0]
            self.assertEqual(scale["type"], "scale_mismatch")
            self.assertAlmostEqual(scale["factor"][0], 1 / 1.08, delta=0.02)
            with self.assertRaises(RuntimeError):
                verifier.verify(SCENE, tmp / "clean")  # outputs are never replaced

    def test_excluded_collection_does_not_occlude(self):
        """A box around the desk in a reference-only collection hides it unless excluded."""
        add_box = """
import bpy, sys
from mathutils import Vector
scene = bpy.context.scene
root = [o for o in scene.objects if o.get("instance_id") == "desk_front_1"][0]
corners = [o.matrix_world @ Vector(c) for o in [root, *root.children_recursive]
           if o.type == "MESH" for c in o.bound_box]
low = Vector(min(c[i] for c in corners) for i in range(3))
high = Vector(max(c[i] for c in corners) for i in range(3))
bpy.ops.mesh.primitive_cube_add(size=1, location=(low + high) / 2)
box = bpy.context.object
box.scale = (high - low) * 1.1
for collection in list(box.users_collection):
    collection.objects.unlink(box)
reference_only = bpy.data.collections.new("REFERENCE_ONLY - test")
scene.collection.children.link(reference_only)
reference_only.objects.link(box)
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])
"""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            boxed = tmp / "boxed.blend"
            subprocess.run([BLENDER, "-b", str(SCENE), "--python-expr", add_box, "--", str(boxed)],
                           check=True, capture_output=True)
            verifier = sv.SilhouetteVerifier(BLENDER, tmp / "prepared")
            verifier.reference_dir = verifier.render(SCENE, tmp / "reference")
            with self.assertRaisesRegex(RuntimeError, "empty target projection"):
                verifier.verify(boxed, tmp / "occluded")
            verifier.exclude_collections = ("REFERENCE_ONLY",)
            record = verifier.verify(boxed, tmp / "excluded")["objects"][0]
            self.assertEqual((record["status"], record["score"]), ("pass", 1.0))
            report = json.loads((tmp / "excluded/render_reports/000000.json").read_text())
            self.assertEqual(report["excluded_collections"], ["REFERENCE_ONLY"])

    def test_other_object_through_prepared_views(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            first = sv.SilhouetteVerifier(BLENDER, tmp / "prepared", object_id="chair_front_guest")
            reference = first.render(SCENE, tmp / "reference")
            report = json.loads((tmp / "reference/render_reports/000000.json").read_text())
            self.assertEqual(report["authored_instance_id"], "chair_front_guest")
            verifier = sv.SilhouetteVerifier(BLENDER, tmp / "unused", reference_dir=reference,
                                             object_id="chair_front_guest", views=tmp / "prepared")
            record = verifier.verify(SCENE, tmp / "clean")["objects"][0]
            self.assertEqual((record["object_id"], record["status"], record["score"]),
                             ("chair_front_guest", "pass", 1.0))


if __name__ == "__main__":
    unittest.main()
