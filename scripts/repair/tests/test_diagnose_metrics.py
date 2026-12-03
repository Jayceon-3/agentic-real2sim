"""Diagnosis rules checked against metrics measured on EXP-002 v6 desk_front_1."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import diagnose_metrics  # noqa: E402
import feedback  # noqa: E402


def view(area_ratio, bbox_dw, bbox_dh, valid=True):
    return {"valid": valid, "area_ratio": area_ratio,
            "bbox_width_difference_pixels": bbox_dw, "bbox_height_difference_pixels": bbox_dh}


# (frame 0, frame 193) measured with the Task 2 renderer and score_masks after
# editing the desk with apply_repair; reference = masks of the unedited scene.
MEASURED = {
    "scale 1.08": [view(1.113, 18, 18), view(1.171, 37, 26)],
    "scale 0.92": [view(0.872, -17, -18), view(0.820, -30, -27)],
    "shift x 5 cm": [view(0.985, 8, 4), view(0.922, -10, -10)],
    "shift y 5 cm": [view(0.901, -15, 1), view(0.938, -16, 0)],
    "shift (4, 3) cm": [view(0.930, -6, 4), view(0.913, -16, -8)],
}


class DiagnoseTest(unittest.TestCase):
    def test_enlarged_object_gets_a_shrinking_factor(self):
        scale, position = diagnose_metrics.diagnose(MEASURED["scale 1.08"])
        self.assertEqual((scale["type"], position["type"]), ("scale_mismatch", "position_mismatch"))
        self.assertGreater(scale["confidence"], position["confidence"])
        self.assertEqual(len(set(scale["factor"])), 1)
        self.assertAlmostEqual(scale["factor"][0], 1 / 1.08, delta=0.02)
        self.assertNotIn("delta_m", position)

    def test_shrunk_object_gets_a_growing_factor(self):
        scale = diagnose_metrics.diagnose(MEASURED["scale 0.92"])[0]
        self.assertAlmostEqual(scale["factor"][0], 1 / 0.92, delta=0.02)

    def test_shifts_are_not_mistaken_for_scale(self):
        for name in ("shift x 5 cm", "shift y 5 cm", "shift (4, 3) cm"):
            with self.subTest(name):
                self.assertIsNone(diagnose_metrics.scale_estimate(MEASURED[name]))
                first, second = diagnose_metrics.diagnose(MEASURED[name])
                self.assertEqual((first["type"], second["type"]),
                                 ("position_mismatch", "scale_mismatch"))
                self.assertGreater(first["confidence"], second["confidence"])
                self.assertNotIn("factor", second)

    def test_signature_must_hold_in_every_view(self):
        self.assertIsNone(diagnose_metrics.scale_estimate([view(1.15, 20, 20), view(1.02, 1, 0)]))
        self.assertIsNone(diagnose_metrics.scale_estimate([view(1.15, 20, 20), view(0.85, -20, -20)]))
        self.assertIsNone(diagnose_metrics.scale_estimate([view(1.15, 20, -2)]))
        self.assertAlmostEqual(diagnose_metrics.scale_estimate([view(1.21, 20, 20)]), 1.1)

    def test_invalid_views_are_ignored(self):
        views = [view(None, None, None, valid=False), view(1.21, 20, 20)]
        self.assertAlmostEqual(diagnose_metrics.scale_estimate(views), 1.1)
        none_valid = diagnose_metrics.diagnose([view(None, None, None, valid=False)])
        self.assertEqual([d["type"] for d in none_valid], ["silhouette_mismatch"])

    def test_empty_render_has_no_scale_signature(self):
        first = diagnose_metrics.diagnose([view(0.0, None, None)])[0]
        self.assertEqual(first["type"], "position_mismatch")

    def test_sizes_can_be_withheld(self):
        scale = diagnose_metrics.diagnose(MEASURED["scale 1.08"], sizes=False)[0]
        self.assertEqual(scale, {"type": "scale_mismatch", "confidence": 0.8})

    def test_diagnoses_fit_the_feedback_schema(self):
        for name, views in MEASURED.items():
            with self.subTest(name):
                feedback.validate({
                    "schema_version": 1, "candidate": {"scene": "x"}, "verifier": {"name": "t"},
                    "objects": [{"object_id": "desk_front_1", "status": "fail", "score": 0.7,
                                 "diagnoses": diagnose_metrics.diagnose(views)}]})


if __name__ == "__main__":
    unittest.main()
