import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import feedback  # noqa: E402
import policy  # noqa: E402
from policy import Limits, ObjectState  # noqa: E402

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/feedback_mock.json"


def one(diagnoses, status="fail", score=0.5):
    fb = {"schema_version": 1, "candidate": {"scene": "x.blend"}, "verifier": {"name": "t"},
          "objects": [{"object_id": "obj", "status": status, "score": score, "diagnoses": diagnoses}]}
    return feedback.validate(fb)


def scale(f=None, conf=0.9, **extra):
    d = {"type": "scale_mismatch", "confidence": conf, **extra}
    return d if f is None else {**d, "factor": list(f)}


def move(d=None, conf=0.9, **extra):
    diag = {"type": "position_mismatch", "confidence": conf, **extra}
    return diag if d is None else {**diag, "delta_m": list(d)}


class PolicyCase(unittest.TestCase):
    def assertVec(self, got, want):
        for g, w in zip(got, want, strict=True):
            self.assertAlmostEqual(g, w, places=9)

    def only_action(self, fb, state=None, limits=Limits()):
        result = policy.plan(fb, {"obj": state} if state else None, limits)
        self.assertEqual(len(result["actions"]), 1, result)
        return result["actions"][0]

    def only_skip(self, fb, state=None, limits=Limits()):
        result = policy.plan(fb, {"obj": state} if state else None, limits)
        self.assertEqual(result["actions"], [])
        return result["skipped"][0]["reason"]


class DirectPlanTest(PolicyCase):
    def test_mock_example(self):
        result = policy.plan(feedback.load(EXAMPLE))
        by_id = {a["object_id"]: a for a in result["actions"]}
        desk, chair = by_id["furniture/desk"], by_id["furniture/chair"]
        self.assertEqual((desk["type"], desk["mode"], desk["diagnosis"]),
                         ("scale", "direct", "scale_mismatch"))
        self.assertVec(desk["applied"], [0.926, 0.926, 1.0])
        self.assertVec(chair["applied"], [0.05, 0.0, 0.0])
        self.assertEqual(chair["limited_by"], ["step_limit"])
        skipped = {s["object_id"]: s["reason"] for s in result["skipped"]}
        self.assertEqual(skipped["furniture/shelf"], "silhouette_only")
        self.assertEqual(skipped["architecture/floor"], "status_pass")

    def test_scale_step_is_clamped_per_axis(self):
        a = self.only_action(one([scale([0.7, 1.05, 1.3])]))
        self.assertVec(a["applied"], [0.9, 1.05, 1.1])
        self.assertEqual(a["limited_by"], ["step_limit[x]", "step_limit[z]"])
        self.assertVec(a["requested"], [0.7, 1.05, 1.3])

    def test_scale_total_budget(self):
        a = self.only_action(one([scale([1.1, 1.1, 1.0])]), ObjectState(scale=(1.2, 1.0, 1.0)))
        self.assertVec(a["applied"], [1.25 / 1.2, 1.1, 1.0])
        self.assertIn("total_limit[x]", a["limited_by"])

    def test_exhausted_budget_is_skipped(self):
        state = ObjectState(scale=(1.25, 1.25, 1.25))
        self.assertEqual(self.only_skip(one([scale([1.1, 1.1, 1.1])]), state), "budget_exhausted")

    def test_shrinking_is_allowed_when_scale_budget_is_spent_growing(self):
        a = self.only_action(one([scale([0.95] * 3)]), ObjectState(scale=(1.25, 1.25, 1.25)))
        self.assertVec(a["applied"], [0.95] * 3)

    def test_translate_step_keeps_direction(self):
        a = self.only_action(one([move([0.3, 0.4, 0.0])]))
        self.assertVec(a["applied"], [0.03, 0.04, 0.0])

    def test_translate_total_budget_keeps_direction(self):
        a = self.only_action(one([move([0.05, 0.0, 0.0])]), ObjectState(offset_m=(0.18, 0.0, 0.0)))
        self.assertVec(a["applied"], [0.02, 0.0, 0.0])
        self.assertEqual(a["limited_by"], ["total_limit"])
        lateral = self.only_action(one([move([0.0, 0.05, 0.0])]),
                                   ObjectState(offset_m=(0.198, 0.0, 0.0)))
        self.assertEqual(lateral["limited_by"], ["total_limit"])
        self.assertAlmostEqual(math.hypot(0.198, lateral["applied"][1]), 0.20, places=9)
        self.assertEqual(lateral["applied"][0], 0.0)

    def test_gain_scales_the_suggestion(self):
        a = self.only_action(one([scale([0.9, 0.9, 1.0])]), limits=Limits(gain=0.5))
        self.assertVec(a["applied"], [0.95, 0.95, 1.0])

    def test_most_confident_diagnosis_wins(self):
        a = self.only_action(one([scale([0.9] * 3, conf=0.6), move([0.01, 0, 0], conf=0.8)]))
        self.assertEqual(a["type"], "translate")

    def test_scale_wins_ties(self):
        a = self.only_action(one([move([0.01, 0, 0], conf=0.7), scale([0.9] * 3, conf=0.7)]))
        self.assertEqual(a["type"], "scale")

    def test_skip_reasons(self):
        silhouette = {"type": "silhouette_mismatch", "confidence": 0.9}
        cases = {
            "low_confidence": one([scale([0.9] * 3, conf=0.2)]),
            "silhouette_only": one([silhouette]),
            "no_diagnosis": one([]),
            "status_pass": one([scale([0.9] * 3)], status="pass"),
            "status_unknown": one([scale([0.9] * 3)], status="unknown"),
        }
        for reason, fb in cases.items():
            with self.subTest(reason):
                self.assertEqual(self.only_skip(fb), reason)

    def test_silhouette_does_not_block_other_diagnoses(self):
        a = self.only_action(one([{"type": "silhouette_mismatch", "confidence": 1.0},
                                  scale([0.9] * 3, conf=0.6)]))
        self.assertEqual(a["type"], "scale")


class StateTest(PolicyCase):
    def test_advance_accumulates_and_revert_undoes(self):
        actions = [{"type": "scale", "applied": [0.9, 1.0, 1.0]},
                   {"type": "scale", "applied": [0.9, 1.0, 1.0]},
                   {"type": "translate", "applied": [0.01, 0.02, 0.0]}]
        s = ObjectState()
        for a in actions:
            s = policy.advance(s, a)
        self.assertVec(s.scale, [0.81, 1.0, 1.0])
        self.assertVec(s.offset_m, [0.01, 0.02, 0.0])
        for a in reversed(actions):
            s = policy.revert(s, a)
        self.assertVec(s.scale, [1.0, 1.0, 1.0])
        self.assertVec(s.offset_m, [0.0, 0.0, 0.0])

    def test_helpful_suggestion_is_kept(self):
        fb = one([scale([0.95] * 3)])
        a = self.only_action(fb)
        s = policy.resolve(policy.advance(ObjectState(), a), a, improved=True)
        self.assertVec(s.scale, [0.95] * 3)
        self.assertFalse(s.direct_rejected)

    def test_unhelpful_suggestion_is_undone_and_not_repeated(self):
        fb = one([scale([0.95] * 3)])
        a = self.only_action(fb)
        s = policy.resolve(policy.advance(ObjectState(), a), a, improved=False)
        self.assertVec(s.scale, [1.0] * 3)
        self.assertEqual(self.only_skip(fb, s), "direct_rejected")


if __name__ == "__main__":
    unittest.main()
