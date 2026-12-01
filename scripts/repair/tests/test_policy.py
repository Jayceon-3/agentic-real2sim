import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import feedback  # noqa: E402
import policy  # noqa: E402
from policy import Limits, ObjectState, StopRule  # noqa: E402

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
        skipped = {s["object_id"]: s["reason"] for s in result["skipped"]}
        self.assertEqual((desk["type"], desk["mode"], desk["diagnosis"]),
                         ("scale", "direct", "scale_mismatch"))
        self.assertVec(desk["applied"], [0.926, 0.926, 1.0])
        self.assertVec(chair["applied"], [0.05, 0.0, 0.0])
        self.assertEqual(chair["limited_by"], ["step_limit"])
        cabinet = by_id["furniture/cabinet"]
        self.assertEqual((cabinet["mode"], cabinet["requested"]), ("probe", None))
        self.assertVec(cabinet["applied"], [1.05] * 3)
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
        actions = [{"type": "scale", "mode": "direct", "applied": [0.9, 1.0, 1.0]},
                   {"type": "scale", "mode": "direct", "applied": [0.9, 1.0, 1.0]},
                   {"type": "translate", "mode": "direct", "applied": [0.01, 0.02, 0.0]}]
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
        self.assertEqual(s.direct_rejected, ())

    def test_unhelpful_suggestion_is_undone_then_probed(self):
        fb = one([scale([0.8] * 3)])
        a = self.only_action(fb)
        self.assertEqual(a["mode"], "direct")
        s = policy.resolve(policy.advance(ObjectState(), a), a, improved=False)
        self.assertVec(s.scale, [1.0] * 3)
        self.assertEqual(s.direct_rejected, ("scale",))
        retry = self.only_action(fb, s)
        self.assertEqual(retry["mode"], "probe")
        self.assertVec(retry["applied"], [0.95] * 3)  # suggested direction first

    def test_rejection_is_per_correction_kind(self):
        s = ObjectState(direct_rejected=("scale",))
        self.assertEqual(self.only_action(one([move([0.01, 0, 0])]), s)["mode"], "direct")
        a = self.only_action(one([move([0.0, -0.04, 0.0])]), ObjectState(direct_rejected=("translate",)))
        self.assertEqual(a["mode"], "probe")
        self.assertVec(a["applied"], [0, -0.025, 0])


class ProbeTest(PolicyCase):
    def step(self, fb, state, improved, limits=Limits()):
        a = self.only_action(fb, state, limits)
        return a, policy.resolve(policy.advance(state, a), a, improved, limits)

    def test_first_probes_use_fixed_order(self):
        self.assertVec(self.only_action(one([scale()]))["applied"], [1.05] * 3)
        self.assertVec(self.only_action(one([move()]))["applied"], [0.025, 0, 0])

    def test_translate_probe_stays_in_floor_plane(self):
        s = ObjectState(direct_rejected=("translate",))
        a = self.only_action(one([move([0.01, 0.02, 0.5])]), s)
        self.assertVec(a["applied"], [0, 0.025, 0])

    def test_failed_direction_is_undone_then_next_is_tried(self):
        fb = one([scale()])
        a, s = self.step(fb, ObjectState(), improved=False)
        self.assertVec(s.scale, [1.0] * 3)
        self.assertEqual(s.probe_for("scale").failed, (0,))
        self.assertVec(self.only_action(fb, s)["applied"], [0.95] * 3)

    def test_good_direction_is_locked(self):
        fb = one([move()])
        _, s = self.step(fb, ObjectState(), improved=False)
        a, s = self.step(fb, s, improved=True)
        self.assertVec(a["applied"], [-0.025, 0, 0])
        self.assertVec(self.only_action(fb, s)["applied"], [-0.025, 0, 0])
        self.assertVec(s.offset_m, [-0.025, 0, 0])

    def test_overshoot_halves_step_and_keeps_direction_first(self):
        fb = one([scale()])
        s = ObjectState()
        _, s = self.step(fb, s, improved=False)   # grow fails
        _, s = self.step(fb, s, improved=True)    # shrink helps
        _, s = self.step(fb, s, improved=False)   # shrinking again overshoots
        self.assertVec(s.scale, [0.95] * 3)
        self.assertAlmostEqual(s.probe_for("scale").step, 0.025)
        self.assertVec(self.only_action(fb, s)["applied"], [0.975] * 3)

    def test_all_directions_failing_halves_step_until_exhausted(self):
        fb = one([scale()])
        s, steps = ObjectState(), []
        for _ in range(20):
            result = policy.plan(fb, {"obj": s})
            if not result["actions"]:
                break
            a = result["actions"][0]
            steps.append(a["probe"]["step"])
            s = policy.resolve(policy.advance(s, a), a, improved=False)
        self.assertEqual(steps, [0.05, 0.05, 0.025, 0.025, 0.0125, 0.0125])
        self.assertEqual(result["skipped"][0]["reason"], "probe_exhausted")
        self.assertVec(s.scale, [1.0] * 3)

    def test_probe_respects_total_budget(self):
        fb = one([scale()])
        a = self.only_action(fb, ObjectState(scale=(1.24,) * 3))
        self.assertVec(a["applied"], [1.25 / 1.24] * 3)
        a = self.only_action(fb, ObjectState(scale=(1.25,) * 3))
        self.assertVec(a["applied"], [0.95] * 3)  # growing is a no-op, so shrink is tried

    def test_each_kind_keeps_its_own_probe(self):
        _, s = self.step(one([scale()]), ObjectState(), improved=False)
        a, s = self.step(one([move()]), s, improved=True)
        self.assertEqual((a["type"], a["probe"]["direction"]), ("translate", 0))
        self.assertEqual(s.probe_for("scale").failed, (0,))  # not forgotten
        self.assertEqual(s.probe_for("translate").locked, 0)
        self.assertVec(self.only_action(one([scale()]), s)["applied"], [0.95] * 3)

    def exhaust(self, fb, state=None):
        s = state or ObjectState()
        for _ in range(20):
            result = policy.plan(fb, {"obj": s})
            if not result["actions"] or result["actions"][0]["type"] != "scale":
                return s
            a = result["actions"][0]
            s = policy.resolve(policy.advance(s, a), a, improved=False)
        self.fail("scale probing did not end")

    def test_falls_through_to_the_next_diagnosis_when_one_is_exhausted(self):
        fb = one([scale(conf=0.8), move(conf=0.6)])
        self.assertEqual(self.only_action(fb)["type"], "scale")
        s = self.exhaust(fb)
        self.assertTrue(s.probe_for("scale").exhausted)
        a = self.only_action(fb, s)
        self.assertEqual((a["type"], a["mode"], a["confidence"]), ("translate", "probe", 0.6))
        # Scale stays exhausted while position probing goes on.
        _, s = self.step(fb, s, improved=True)
        self.assertEqual(self.only_action(fb, s)["type"], "translate")

    def test_active_probe_is_finished_before_switching_kind(self):
        scale_first = one([scale(conf=0.8), move(conf=0.6)])
        position_first = one([move(conf=0.7), scale(conf=0.5)])
        _, s = self.step(scale_first, ObjectState(), improved=False)   # grow fails
        _, s = self.step(scale_first, s, improved=True)                # shrink helps
        a = self.only_action(position_first, s)                        # ranking flipped
        self.assertEqual((a["type"], a["probe"]["direction"]), ("scale", 1))
        _, s = self.step(position_first, s, improved=False)            # overshoot: step halves
        a = self.only_action(position_first, s)
        self.assertEqual(a["type"], "scale")
        self.assertVec(a["applied"], [0.975] * 3)
        while not s.probe_for("scale").exhausted:                      # then it runs out
            _, s = self.step(position_first, s, improved=False)
        self.assertEqual(self.only_action(position_first, s)["type"], "translate")

    def test_active_probe_does_not_revive_an_absent_diagnosis(self):
        _, s = self.step(one([scale()]), ObjectState(), improved=True)
        self.assertEqual(self.only_action(one([move()]), s)["type"], "translate")

    def test_falls_through_when_the_budget_of_one_kind_is_spent(self):
        fb = one([scale([1.1] * 3, conf=0.8), move([0.01, 0, 0], conf=0.6)])
        a = self.only_action(fb, ObjectState(scale=(1.25,) * 3))
        self.assertEqual((a["type"], a["mode"]), ("translate", "direct"))

    def test_skip_reason_is_that_of_the_most_confident_diagnosis(self):
        fb = one([scale(conf=0.8), move(conf=0.6)])
        s = self.exhaust(fb)
        for _ in range(40):
            result = policy.plan(fb, {"obj": s})
            if not result["actions"]:
                break
            a = result["actions"][0]
            s = policy.resolve(policy.advance(s, a), a, improved=False)
        self.assertEqual(result["skipped"], [{"object_id": "obj", "reason": "probe_exhausted"}])
        self.assertVec(s.scale, [1.0] * 3)
        self.assertVec(s.offset_m, [0.0] * 3)

    def test_sized_diagnosis_is_not_probed(self):
        self.assertEqual(self.only_action(one([scale([0.9] * 3)]))["mode"], "direct")

    def run_search(self, fb, score_of):
        """Minimal loop against a fake verifier; returns (state, verifications)."""
        s, prev, calls = ObjectState(), score_of(ObjectState()), 1
        while policy.decide(calls, "fail") == "continue":
            result = policy.plan(fb, {"obj": s})
            if not result["actions"]:
                break
            a = result["actions"][0]
            s = policy.advance(s, a)
            new = score_of(s)
            calls += 1
            kept = policy.improved(prev, new)
            s = policy.resolve(s, a, kept)
            prev = new if kept else prev
        return s, calls

    def test_scale_search_converges_on_injected_error(self):
        def score(state):  # object was made 8% too large
            return 1 - abs(1.08 * state.scale[0] - 1)
        unsized = one([scale()])
        wrong_suggestion = one([scale([1.1] * 3)])  # rejected, then probed
        for fb in (unsized, wrong_suggestion):
            with self.subTest(fb=fb["objects"][0]["diagnoses"]):
                s, calls = self.run_search(fb, score)
                self.assertLess(abs(1.08 * s.scale[0] - 1), 0.01)
                self.assertLessEqual(calls, 8)
        self.assertEqual(s.direct_rejected, ("scale",))

    def test_translate_search_reduces_injected_offset(self):
        target = (-0.05, 0.03)

        def score(state):
            return 1 - math.hypot(state.offset_m[0] - target[0], state.offset_m[1] - target[1])
        s, calls = self.run_search(one([move()]), score)
        self.assertLessEqual(calls, 8)
        self.assertLess(1 - score(s), 0.02)
        self.assertEqual(s.offset_m[2], 0.0)


class StopRuleTest(unittest.TestCase):
    def test_decide(self):
        cases = [(1, "fail", "continue"), (7, "fail", "continue"), (8, "fail", "budget"),
                 (3, "pass", "pass"), (8, "pass", "pass"), (2, "unknown", "continue")]
        for calls, status, want in cases:
            with self.subTest(calls=calls, status=status):
                self.assertEqual(policy.decide(calls, status), want)
        self.assertEqual(policy.decide(3, "fail", StopRule(max_verifications=3)), "budget")

    def test_improved_needs_min_gain(self):
        self.assertTrue(policy.improved(0.60, 0.61))
        self.assertFalse(policy.improved(0.60, 0.602))
        self.assertFalse(policy.improved(0.60, 0.55))
        self.assertTrue(policy.improved(0.60, 0.602, StopRule(min_gain=0.001)))


if __name__ == "__main__":
    unittest.main()
