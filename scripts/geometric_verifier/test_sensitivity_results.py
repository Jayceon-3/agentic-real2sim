"""Verify actual fresh-load Blender experiments, not mocked renderer behavior."""

import csv
import json
from pathlib import Path
import unittest

import numpy as np
from PIL import Image

from inject_errors import ROOT, digest, configurations, verify_reference_paths
from mask_utils import read_mask


class ActualBlenderSensitivityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out=ROOT/"sensitivity"
        if not (cls.out/"experiment_results.json").exists():
            raise unittest.SkipTest("Execute inject_errors.py before validating real Blender experiments")
        cls.results=json.loads((cls.out/"experiment_results.json").read_text())
        cls.reports={c["experiment_id"]:json.loads((cls.out/"runs"/c["experiment_id"]/"render_report.json").read_text()) for c in configurations()}

    def test_zero_perturbations_equal_baseline_exactly(self):
        for case in self.results["experiments"]:
            if not case["is_identity"]:
                continue
            for frame in [0,193]:
                self.assertEqual(digest(self.out/"runs"/case["experiment_id"]/"rendered_masks"/f"{frame:06d}.png"),digest(ROOT/"rendered_masks"/f"{frame:06d}.png"))
            self.assertEqual(case["protocols"]["synthetic_controlled"]["aggregate"]["equal_view_mean_iou"],1)
            self.assertEqual(case["protocols"]["real_source"]["aggregate"]["delta_mean_iou"],0)

    def test_original_geometry_unchanged_and_fresh_for_every_run(self):
        hashes=json.loads((self.out/"input_hashes.json").read_text())
        for path, expected in hashes.items():
            self.assertEqual(digest(path),expected,path)
        first=next(iter(self.reports.values()))["original_geometry_fingerprints"]
        for name,report in self.reports.items():
            repeat=json.loads((self.out/"runs"/name/"repeat_report.json").read_text())
            self.assertTrue(report["fresh_load_original_scene"])
            self.assertTrue(repeat["fresh_load_original_scene"])
            self.assertEqual(report["original_geometry_fingerprints"],first)
            self.assertEqual(repeat["original_geometry_fingerprints"],first)
            self.assertEqual(report["untouched_occluder_meshes"],82)
            self.assertEqual(report["scene_mesh_count"],88)
        self.assertTrue(self.results["input_integrity"]["inputs_unchanged"])

    def test_all_six_components_move_together(self):
        expected={"desk_front_1 "+p for p in ["top","apron","leg","leg.001","leg.002","leg.003"]}
        for report in self.reports.values():
            self.assertEqual(set(report["components"]),expected)
            delta=np.asarray(report["world_delta_matrix"])
            for component in report["components"].values():
                np.testing.assert_allclose(delta@component["world_matrix_before"],component["world_matrix_after"],atol=1e-6)
                self.assertLessEqual(component["max_vertex_transform_error"],1e-6)
                self.assertLessEqual(component["max_local_matrix_change"],1e-6)

    def test_camera_parameters_unchanged(self):
        originals={str(f):json.loads((ROOT/"render_reports"/f"{f:06d}.json").read_text())["camera"] for f in [0,193]}
        for report in self.reports.values():
            for frame in originals:
                self.assertEqual(report["frames"][frame]["camera"],originals[frame])

    def test_repeated_rendering_deterministic(self):
        for name in self.reports:
            for frame in [0,193]:
                run=self.out/"runs"/name
                self.assertEqual(digest(run/"rendered_masks"/f"{frame:06d}.png"),digest(run/"repeat_masks"/f"{frame:06d}.png"))

    def test_masks_binary_nonempty_and_expected_dimensions(self):
        for name in self.reports:
            for repetition in ["rendered_masks","repeat_masks"]:
                for frame in [0,193]:
                    image,count=read_mask(self.out/"runs"/name/repetition/f"{frame:06d}.png")
                    self.assertEqual(image.size,(574,434))
                    self.assertEqual(image.mode,"L")
                    self.assertGreater(count,0)

    def test_protocols_never_mixed_and_metrics_match_actual_references(self):
        for experiment in self.results["experiments"]:
            for protocol,scores in experiment["protocols"].items():
                self.assertEqual(scores["reference_kind"],protocol)
                paths={int(f):Path(v["path"]) for f,v in scores["reference_masks"].items()}
                verify_reference_paths(ROOT,protocol,paths)
                for view in scores["per_view"]:
                    frame=view["frame_id"]
                    reference=np.asarray(Image.open(paths[frame]))==255
                    rendered=np.asarray(Image.open(self.out/"runs"/experiment["experiment_id"]/"rendered_masks"/f"{frame:06d}.png"))==255
                    i,u=int((reference&rendered).sum()),int((reference|rendered).sum())
                    self.assertEqual(view["intersection_pixels"],i)
                    self.assertEqual(view["union_pixels"],u)
                    self.assertEqual(view["silhouette_iou"],i/u)

    def test_requested_artifacts_and_labeled_aggregate_rows(self):
        with (self.out/"experiment_results.csv").open(newline="") as stream:
            rows=list(csv.DictReader(stream))
        self.assertEqual(len(rows),90)
        self.assertEqual(sum(r["record_type"]=="aggregate" for r in rows),30)
        self.assertEqual({r["protocol"] for r in rows},{"synthetic_controlled","real_source"})
        for name in ["scale_vs_iou.png","translation_vs_iou.png","rotation_vs_iou.png"]:
            with Image.open(self.out/name) as image:
                self.assertGreater(image.width,1000)
        self.assertTrue((self.out/"RESULTS.md").is_file())
        self.assertIsNone(self.results["geometric_acceptance_threshold"])
        self.assertEqual(self.results["failures"],[])


if __name__=="__main__":
    unittest.main()
