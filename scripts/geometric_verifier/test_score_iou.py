"""Hand-computed metric cases and isolated Stage 3 integration fixtures."""

import contextlib
import io
import json
import math
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image

from mask_utils import read_mask
from score_iou import (aggregate_metrics, evaluate, score_masks, sha,
                       validate_frame_ids, validate_view_provenance)


class MetricTests(unittest.TestCase):
    def test_perfect_overlap(self):
        s = np.zeros((5, 5), dtype=bool)
        s[1:3, 1:3] = True
        m = score_masks(s, s)
        for name in ["silhouette_iou", "area_ratio", "precision", "recall", "dice_coefficient"]:
            self.assertEqual(m[name], 1)
        self.assertEqual((m["intersection_pixels"], m["union_pixels"]), (4, 4))
        self.assertEqual(m["source_centroid_xy"], [1.5, 1.5])
        self.assertEqual(m["source_bbox_xyxy"], [1, 1, 3, 3])
        self.assertEqual(m["centroid_displacement_pixels"], 0)
        self.assertEqual(m["bbox_width_difference_pixels"], 0)
        self.assertTrue(m["valid"])

    def test_partial_overlap_and_centroid(self):
        s, r = np.zeros((5, 5), dtype=bool), np.zeros((5, 5), dtype=bool)
        s[1:3, 1:3], r[2:4, 2:4] = True, True
        m = score_masks(s, r)
        self.assertEqual((m["intersection_pixels"], m["union_pixels"]), (1, 7))
        self.assertAlmostEqual(m["silhouette_iou"], 1 / 7)
        self.assertEqual(m["precision"], .25)
        self.assertEqual(m["recall"], .25)
        self.assertEqual(m["dice_coefficient"], .25)
        self.assertEqual((m["centroid_dx_pixels"], m["centroid_dy_pixels"]), (1, 1))
        self.assertAlmostEqual(m["centroid_displacement_pixels"], math.sqrt(2))

    def test_no_overlap_and_area_ratio(self):
        s, r = np.zeros((5, 5), dtype=bool), np.zeros((5, 5), dtype=bool)
        s[:2, :2], r[4, 4] = True, True
        m = score_masks(s, r)
        self.assertEqual((m["intersection_pixels"], m["union_pixels"]), (0, 5))
        self.assertEqual(m["area_ratio"], .25)
        for key in ["silhouette_iou", "precision", "recall", "dice_coefficient"]:
            self.assertEqual(m[key], 0)
        self.assertTrue(m["valid"])

    def test_bbox_sizes_and_signed_differences(self):
        s, r = np.zeros((6, 6), dtype=bool), np.zeros((6, 6), dtype=bool)
        s[1:4, 1:3], r[0:5, 0:4] = True, True
        m = score_masks(s, r)
        self.assertEqual((m["source_bbox_width_pixels"], m["source_bbox_height_pixels"]), (2, 3))
        self.assertEqual((m["rendered_bbox_width_pixels"], m["rendered_bbox_height_pixels"]), (4, 5))
        self.assertEqual((m["bbox_width_difference_pixels"], m["bbox_height_difference_pixels"]), (2, 2))
        swapped = score_masks(r, s)
        self.assertEqual(swapped["bbox_width_difference_pixels"], -2)
        self.assertEqual(swapped["bbox_width_absolute_difference_pixels"], 2)

    def test_empty_masks_explicit_undefined_values(self):
        empty, full = np.zeros((2, 2), dtype=bool), np.ones((2, 2), dtype=bool)
        both = score_masks(empty, empty)
        self.assertFalse(both["valid"])
        self.assertEqual(both["invalid_reason"], "empty_union")
        for key in ["silhouette_iou", "area_ratio", "precision", "recall", "dice_coefficient",
                    "centroid_displacement_pixels", "bbox_width_difference_pixels"]:
            self.assertIsNone(both[key])
        source_empty = score_masks(empty, full)
        self.assertTrue(source_empty["valid"])
        self.assertEqual(source_empty["silhouette_iou"], 0)
        self.assertEqual(source_empty["precision"], 0)
        self.assertIsNone(source_empty["recall"])
        self.assertIsNone(source_empty["area_ratio"])
        rendered_empty = score_masks(full, empty)
        self.assertTrue(rendered_empty["valid"])
        self.assertEqual(rendered_empty["recall"], 0)
        self.assertEqual(rendered_empty["area_ratio"], 0)
        self.assertIsNone(rendered_empty["precision"])
        json.dumps([both, source_empty, rendered_empty], allow_nan=False)

    def test_dimensions_and_binary_values(self):
        with self.assertRaisesRegex(ValueError, "dimensions differ"):
            score_masks(np.zeros((2, 2), dtype=bool), np.zeros((2, 3), dtype=bool))
        with self.assertRaisesRegex(ValueError, "Expected dimensions"):
            score_masks(np.zeros((2, 2), dtype=bool), np.zeros((2, 2), dtype=bool), expected_size=(574, 434))
        for invalid in [np.full((2, 2), 128, dtype=np.uint8), np.ones((2, 2), dtype=float), np.ones((2, 2), dtype=np.uint8)]:
            with self.assertRaisesRegex(ValueError, "binary"):
                score_masks(invalid, np.zeros((2, 2), dtype=bool))
        with self.assertRaisesRegex(ValueError, "Ignore dimensions"):
            score_masks(np.ones((2, 2), dtype=bool), np.ones((2, 2), dtype=bool), np.zeros((3, 3), dtype=bool))

    def test_aggregation_distinguishes_equal_and_pooled_weighting(self):
        perfect = score_masks(np.ones((2, 2), dtype=bool), np.ones((2, 2), dtype=bool))
        s, r = np.zeros((3, 3), dtype=bool), np.zeros((3, 3), dtype=bool)
        s[:2, :2], r[1:, 1:] = True, True
        partial = score_masks(s, r)
        invalid = score_masks(np.zeros((2, 2), dtype=bool), np.zeros((2, 2), dtype=bool))
        a = aggregate_metrics([perfect, partial, invalid])
        self.assertAlmostEqual(a["equal_view_mean_iou"], 4 / 7)
        self.assertAlmostEqual(a["minimum_view_iou"], 1 / 7)
        self.assertAlmostEqual(a["pooled_intersection_over_union"], 5 / 11)
        self.assertEqual((a["valid_view_count"], a["invalid_view_count"]), (2, 1))
        self.assertEqual((a["pooled_intersection_pixels"], a["pooled_union_pixels"]), (5, 11))
        all_invalid = aggregate_metrics([invalid, invalid])
        self.assertIsNone(all_invalid["equal_view_mean_iou"])
        self.assertIsNone(all_invalid["pooled_intersection_over_union"])
        self.assertEqual(all_invalid["invalid_view_count"], 2)

    def test_ignore_mask_removes_pixels_from_both_without_mutation(self):
        s = np.array([[True, True, False]])
        r = np.array([[False, True, True]])
        ignore = np.array([[True, False, False]])
        originals = [a.copy() for a in [s, r, ignore]]
        raw, masked = score_masks(s, r), score_masks(s, r, ignore)
        self.assertAlmostEqual(raw["silhouette_iou"], 1 / 3)
        self.assertEqual(masked["silhouette_iou"], .5)
        self.assertEqual((masked["source_foreground_pixels"], masked["rendered_foreground_pixels"]), (1, 2))
        self.assertEqual(masked["source_centroid_xy"], [1., 0.])
        self.assertEqual(masked["ignored_pixels"], 1)
        for actual, before in zip([s, r, ignore], originals):
            np.testing.assert_array_equal(actual, before)
        self.assertEqual(raw, score_masks(s, r, np.zeros_like(s)))

    def test_all_ignored_pixels_are_invalid(self):
        full = np.ones((2, 2), dtype=bool)
        m = score_masks(full, full, full)
        self.assertFalse(m["valid"])
        self.assertEqual(m["invalid_reason"], "no_evaluated_pixels")
        self.assertEqual(m["evaluated_pixels"], 0)
        self.assertIsNone(m["silhouette_iou"])

    def test_frame_id_validation(self):
        validate_frame_ids([0, 193])
        for frames in [[0, 0], [0], [0, 192], [False, 193], ["0", "193"]]:
            with self.subTest(frames=frames), self.assertRaises(ValueError):
                validate_frame_ids(frames)


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix=".test-score-", dir=Path(__file__).parent)
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.hashes = {}
        self.object_id = "desk_front_1"
        self.scene = self.root / "whitebox_v6.blend"
        self.scene.write_bytes(b"Synthetic provenance fixture, not an actual Blender scene")
        self.camera_file = self.root / "cameras.json"
        self.camera_rows = [{"source_frame": f, "timestamp_seconds": f / 30,
                             "c2w": np.eye(4).tolist(),
                             "intrinsics": [[480., 0, 286.5], [0, 480., 216.5], [0, 0, 1]]} for f in [0,193]]
        self.cameras = {"processed_size_wh": [574,434], "frames": self.camera_rows}
        self.camera_file.write_text(json.dumps(self.cameras))
        views = []
        for frame, row in zip([0,193], self.camera_rows):
            stem = f"{frame:06d}"
            for folder in ["source_frames", "source_masks", "rendered_masks", "render_reports", "overlays"]:
                (self.root / folder).mkdir(exist_ok=True)
            Image.new("RGB", (574,434), (80,100,120)).save(self.root / "source_frames" / (stem + ".png"))
            s, r = np.zeros((434,574), dtype=np.uint8), np.zeros((434,574), dtype=np.uint8)
            s[10:30,10:30], r[15:35,15:35] = 255, 255
            Image.fromarray(s).save(self.root / "source_masks" / (stem + ".png"))
            Image.fromarray(r).save(self.root / "rendered_masks" / (stem + ".png"))
            views.append({"source_frame": frame, "array_slot": 0 if frame == 0 else 8,
                          "image": f"source_frames/{stem}.png", "image_sha256": sha(self.root / "source_frames" / (stem + ".png")), "camera": row})
            report = {"source_frame": frame, "source_rgb_array_slot": views[-1]["array_slot"],
                      "authored_instance_id": self.object_id, "root_name": self.object_id,
                      "target_components": [{"name": self.object_id + " " + p, "target": True, "triangles": 188} for p in ["top", "apron", "leg", "leg.001", "leg.002", "leg.003"]],
                      "image_size_wh": [574,434], "mask": f"rendered_masks/{stem}.png",
                      "mask_sha256": sha(self.root / "rendered_masks" / (stem + ".png")),
                      "scene": str(self.scene), "scene_sha256_before": sha(self.scene), "scene_sha256_after": sha(self.scene),
                      "cameras_sha256": sha(self.camera_file),
                      "camera": {"source_frame": frame, "timestamp_seconds": row["timestamp_seconds"],
                                 "c2w_opencv": row["c2w"], "K_integer_centers": row["intrinsics"]}}
            (self.root / "render_reports" / (stem + ".json")).write_text(json.dumps(report))
            diagnostic = {"source_frame": frame, "source_mask_sha256": sha(self.root / "source_masks" / (stem + ".png")), "rendered_mask_sha256": report["mask_sha256"]}
            (self.root / "overlays" / (stem + ".json")).write_text(json.dumps(diagnostic))
        self.manifest = {"object_id": self.object_id, "image_size_wh": [574,434], "views": views,
                         "cameras": str(self.camera_file), "cameras_sha256": sha(self.camera_file)}
        (self.root / "views.json").write_text(json.dumps(self.manifest))

    def run_evaluation(self, **kwargs):
        with contextlib.redirect_stdout(io.StringIO()):
            return evaluate(self.root, **kwargs)

    def test_real_png_pipeline_panels_and_default_raw_only(self):
        before = {str(p): sha(p) for folder in ["source_masks", "rendered_masks", "source_frames"] for p in (self.root/folder).glob("*.png")}
        result = self.run_evaluation()
        self.assertEqual(result["aggregate"]["valid_view_count"], 2)
        self.assertEqual(result["ignore_evaluation"]["status"], "not_computed")
        self.assertAlmostEqual(result["aggregate"]["equal_view_mean_iou"], 225 / 575)
        self.assertEqual(result["input_integrity"]["status"], "unchanged")
        self.assertIsNone(result["geometric_pass_fail_threshold"])
        for name in ["metrics.json", "per_view_metrics.csv", "RESULTS.md", "comparison_000000.png", "comparison_000193.png"]:
            self.assertTrue((self.root/"evaluation"/name).is_file())
        with Image.open(self.root/"evaluation/comparison_000000.png") as panel:
            self.assertEqual(panel.size, (1204,1108))
            np.testing.assert_array_equal(np.asarray(panel)[127:561,20:594], np.asarray(Image.open(self.root/"source_frames/000000.png")))
        for path, digest in before.items():
            self.assertEqual(sha(path), digest)

    def test_object_correspondence_and_frame_metadata_rejected(self):
        report = json.loads((self.root/"render_reports/000000.json").read_text())
        diagnostic = json.loads((self.root/"overlays/000000.json").read_text())
        report["authored_instance_id"] = "desk_front_2"
        with self.assertRaisesRegex(ValueError, "object correspondence"):
            validate_view_provenance(self.root, self.manifest["views"][0], report, diagnostic, self.cameras, self.object_id, {})
        path = self.root/"render_reports/000193.json"
        report = json.loads(path.read_text()); report["source_frame"] = 0
        path.write_text(json.dumps(report))
        result = self.run_evaluation()
        self.assertEqual(result["aggregate"]["invalid_view_count"], 1)
        self.assertEqual(result["per_view"][1]["invalid_reason"], "input_validation_error")

    def test_invalid_dimensions_and_empty_png_read_policy(self):
        small = self.root/"small.png"
        Image.new("L", (10,10)).save(small)
        with self.assertRaisesRegex(ValueError, "574 x 434"):
            read_mask(small, allow_empty=True)
        empty = self.root/"empty.png"
        Image.new("L", (574,434)).save(empty)
        self.assertEqual(read_mask(empty, allow_empty=True)[1], 0)
        with self.assertRaisesRegex(ValueError, "empty"):
            read_mask(empty)

    def test_optional_ignore_manifest_and_raw_scores_preserved(self):
        raw = self.run_evaluation()
        directory = self.root/"manual_ignore_fixture"
        directory.mkdir()
        rows = []
        for frame in [0,193]:
            name = f"{frame:06d}.png"
            ignore = np.zeros((434,574), dtype=np.uint8)
            ignore[10:15,10:30] = 255
            Image.fromarray(ignore).save(directory/name)
            rows.append({"source_frame": frame, "mask": name, "mask_sha256": sha(directory/name),
                         "source_image_sha256": sha(self.root/"source_frames"/name)})
        declaration = {"object_id": self.object_id, "annotation_source": "manual_source_rgb",
                       "derived_from_rendered_mismatches": False, "views": rows}
        manifest = directory/"annotations.json"
        manifest.write_text(json.dumps(declaration))
        result = self.run_evaluation(ignore_dir=directory)
        self.assertEqual(result["per_view"], raw["per_view"])
        self.assertEqual(result["ignore_evaluation"]["status"], "computed")
        self.assertEqual(result["ignore_evaluation"]["per_view"][0]["ignored_pixels"], 100)
        declaration["derived_from_rendered_mismatches"] = True
        manifest.write_text(json.dumps(declaration))
        rejected = self.run_evaluation(ignore_dir=directory)
        self.assertEqual(rejected["ignore_evaluation"]["status"], "invalid")
        self.assertEqual(rejected["per_view"], raw["per_view"])
        self.assertNotIn("aggregate", rejected["ignore_evaluation"])


if __name__ == "__main__":
    unittest.main()
