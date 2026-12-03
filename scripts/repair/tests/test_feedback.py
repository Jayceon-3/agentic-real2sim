import copy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import feedback  # noqa: E402

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/feedback_mock.json"


def sample():
    return json.loads(EXAMPLE.read_text())


def first_diagnosis(fb):
    return fb["objects"][0]["diagnoses"][0]


class FeedbackSchemaTest(unittest.TestCase):
    def assertInvalid(self, fb, fragment):
        with self.assertRaises(feedback.FeedbackError) as ctx:
            feedback.validate(fb)
        self.assertIn(fragment, str(ctx.exception))

    def test_example_is_valid(self):
        feedback.load(EXAMPLE)

    def test_correction_size_is_optional(self):
        fb = sample()
        del first_diagnosis(fb)["factor"]
        del fb["objects"][1]["diagnoses"][0]["delta_m"]
        feedback.validate(fb)

    def test_scale_rejects_translation_field(self):
        fb = sample()
        first_diagnosis(fb)["delta_m"] = [0, 0, 0]
        self.assertInvalid(fb, "objects/0/diagnoses/0")

    def test_position_rejects_scale_field(self):
        fb = sample()
        fb["objects"][1]["diagnoses"][0]["factor"] = [1, 1, 1]
        self.assertInvalid(fb, "objects/1/diagnoses/0")

    def test_factor_must_be_positive(self):
        fb = sample()
        first_diagnosis(fb)["factor"] = [1.0, 0.0, 1.0]
        self.assertInvalid(fb, "objects/0/diagnoses/0")

    def test_vectors_need_three_components(self):
        fb = sample()
        first_diagnosis(fb)["factor"] = [0.9, 0.9]
        self.assertInvalid(fb, "factor")

    def test_silhouette_carries_no_correction(self):
        for field, value in (("delta_m", [0.1, 0, 0]), ("factor", [1, 1, 1])):
            with self.subTest(field):
                fb = sample()
                fb["objects"][3]["diagnoses"][0][field] = value
                self.assertInvalid(fb, "objects/3/diagnoses/0")

    def test_old_type_names_rejected(self):
        fb = sample()
        first_diagnosis(fb)["type"] = "scale"
        self.assertInvalid(fb, "type")

    def test_confidence_range(self):
        fb = sample()
        first_diagnosis(fb)["confidence"] = 1.5
        self.assertInvalid(fb, "confidence")

    def test_unknown_fields_rejected(self):
        fb = sample()
        fb["objects"][0]["verdict"] = "accepted"
        self.assertInvalid(fb, "verdict")

    def test_duplicate_object_ids_rejected(self):
        fb = sample()
        fb["objects"].append(copy.deepcopy(fb["objects"][0]))
        self.assertInvalid(fb, "duplicate object_id 'furniture/desk'")

    def test_reports_all_problems_at_once(self):
        fb = sample()
        first_diagnosis(fb)["confidence"] = -1
        fb["objects"][1]["status"] = "great"
        with self.assertRaises(feedback.FeedbackError) as ctx:
            feedback.validate(fb)
        self.assertIn("confidence", str(ctx.exception))
        self.assertIn("status", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
