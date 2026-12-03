"""CPU tests of the repair loop against an in-memory scene and the mock verifier."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import loop  # noqa: E402
import mock_verifier  # noqa: E402
from policy import StopRule  # noqa: E402

TRUTH = {
    "chair": {"foot": [1.0, 2.0, 0.0], "size": [0.4, 0.5, 0.8], "rests_on": None},
    "desk": {"foot": [0.0, 0.0, 0.0], "size": [1.2, 0.6, 0.7], "rests_on": None},
    "monitor": {"foot": [0.3, 0.1, 0.7], "size": [0.4, 0.2, 0.4], "rests_on": "desk"},
    "bin": {"foot": [2.0, -1.0, 0.0], "size": [0.3, 0.3, 0.3], "rests_on": None},
}


def export(scene):
    objects = {}
    for oid, obj in scene.items():
        (x, y, z), size = obj["foot"], obj["size"]
        objects[oid] = {"bbox_min": [x - size[0] / 2, y - size[1] / 2, z],
                        "bbox_max": [x + size[0] / 2, y + size[1] / 2, z + size[2]],
                        "foot": list(obj["foot"]), "local_size": list(size),
                        "rests_on": obj["rests_on"], "semantic_class": None}
    return {"schema_version": 1, "scene": "memory", "sha256": "0" * 64, "objects": objects}


def shift(scene, oid, offset):
    """Move an object and everything resting on it."""
    scene[oid]["foot"] = [c + d for c, d in zip(scene[oid]["foot"], offset)]
    for rider, obj in scene.items():
        if obj["rests_on"] == oid:
            shift(scene, rider, offset)


def edit(scene, actions):
    """Apply actions the way apply_repair does: fixed foot, riders keep their relative spot."""
    scene = copy.deepcopy(scene)
    for action in actions:
        oid, applied = action["object_id"], action["applied"]
        if action["type"] == "translate":
            shift(scene, oid, applied)
            continue
        foot = scene[oid]["foot"]
        riders = {r: list(o["foot"]) for r, o in scene.items() if o["rests_on"] == oid}
        scene[oid]["size"] = [s * f for s, f in zip(scene[oid]["size"], applied)]
        for rider, old in riders.items():
            new = [foot[i] + applied[i] * (old[i] - foot[i]) for i in range(3)]
            shift(scene, rider, [n - o for n, o in zip(new, old)])
    return scene


class MemoryBackend(loop.Backend):
    def __init__(self, mode="sized", tamper=None):
        self.mode, self.tamper = mode, tamper
        self.scenes, self.verified, self.applied = {}, [], []

    def start(self, *injected):
        self.scenes["candidate-000"] = edit(TRUTH, injected)
        return "candidate-000"

    def verify(self, candidate, label):
        self.verified.append((label, candidate))
        boxes = export(self.scenes[candidate])
        feedback = mock_verifier.verify(export(TRUTH), boxes, self.mode)
        if self.tamper:
            self.tamper(feedback)
        return feedback, boxes["objects"]

    def apply(self, candidate, plan, label):
        self.applied.append(label)
        self.scenes[label] = edit(self.scenes[candidate], plan["actions"])
        return label


def scale(oid, factor):
    return {"object_id": oid, "type": "scale", "applied": [factor] * 3}


def move(oid, *offset):
    return {"object_id": oid, "type": "translate", "applied": list(offset)}


class LoopCase(unittest.TestCase):
    def run_loop(self, *injected, mode="sized", **kwargs):
        tamper = kwargs.pop("tamper", None)
        self.backend = MemoryBackend(mode, tamper)
        self.log = loop.run_loop(self.backend, self.backend.start(*injected), **kwargs)
        return self.log

    def assertConsistent(self):
        """Log totals match what the backend saw, and logged scores are the real ones."""
        log, backend = self.log, self.backend
        self.assertEqual(log["totals"]["verifier_calls"], len(backend.verified))
        self.assertEqual(log["totals"]["apply_calls"], len(backend.applied))
        truth = export(TRUTH)
        final = export(backend.scenes[log["final_candidate"]])
        direct = {o["object_id"]: o for o in mock_verifier.verify(truth, final, backend.mode)["objects"]}
        for oid, entry in log["objects"].items():
            self.assertAlmostEqual(entry["final_score"], direct[oid]["score"], places=9, msg=oid)
            self.assertEqual(entry["final_status"], direct[oid]["status"], msg=oid)

    def size(self, oid):
        return self.backend.scenes[self.log["final_candidate"]][oid]["size"]


class SizedFeedbackTest(LoopCase):
    def test_clean_scene_needs_no_round(self):
        log = self.run_loop()
        self.assertEqual((log["rounds"], log["objects"]), ([], {}))
        self.assertEqual(log["totals"]["verifier_calls"], 1)
        self.assertEqual(log["final_candidate"], "candidate-000")

    def test_one_round_repairs_a_scaled_object(self):
        log = self.run_loop(scale("chair", 1.08))
        self.assertEqual(log["totals"]["rounds"], 1)
        self.assertEqual(log["totals"]["verifier_calls"], 2)
        chair = log["objects"]["chair"]
        self.assertEqual((chair["initial_status"], chair["final_status"], chair["outcome"]),
                         ("fail", "pass", "pass"))
        self.assertAlmostEqual(chair["initial_score"], 1 / 1.08 ** 3)
        self.assertAlmostEqual(chair["final_score"], 1.0)
        self.assertEqual(chair["verifications"], 2)
        self.assertEqual(log["final_candidate"], "trial-001")
        [action] = log["rounds"][0]["actions"]
        self.assertTrue(action["kept"])
        self.assertEqual((log["totals"]["repaired"], log["totals"]["failing"]), (1, 0))
        self.assertConsistent()

    def test_large_error_takes_several_bounded_rounds(self):
        log = self.run_loop(scale("chair", 1.2))
        steps = [r["actions"][0]["applied"][0] for r in log["rounds"]]
        self.assertAlmostEqual(steps[0], 0.9)  # per-round limit
        self.assertEqual(log["totals"]["rounds"], 2)
        self.assertEqual(log["objects"]["chair"]["outcome"], "pass")
        self.assertConsistent()

    def test_rider_waits_for_its_support(self):
        log = self.run_loop(move("desk", 0.04, 0.03, 0.0))
        first = log["rounds"][0]
        self.assertEqual([a["object_id"] for a in first["actions"]], ["desk"])
        self.assertEqual(first["deferred"], ["monitor"])
        self.assertEqual(log["totals"]["rounds"], 1)
        self.assertEqual({o: e["outcome"] for o, e in log["objects"].items()},
                         {"desk": "pass", "monitor": "pass"})
        self.assertEqual(log["objects"]["monitor"]["verifications"], 1)
        self.assertConsistent()

    def test_rider_is_repaired_once_its_support_is_settled(self):
        log = self.run_loop(move("desk", 0.04, 0.0, 0.0), move("monitor", 0.0, 0.03, 0.0))
        self.assertEqual(log["rounds"][0]["deferred"], ["monitor"])
        self.assertEqual([a["object_id"] for a in log["rounds"][1]["actions"]], ["monitor"])
        self.assertEqual(log["totals"]["failing"], 0)
        self.assertConsistent()

    def test_wrong_suggestion_is_dropped_then_probed(self):
        def invert(feedback):
            for obj in feedback["objects"]:
                for diag in obj["diagnoses"]:
                    if "factor" in diag:
                        diag["factor"] = [1 / f for f in diag["factor"]]
        log = self.run_loop(scale("chair", 1.08), tamper=invert)
        first = log["rounds"][0]["actions"][0]
        self.assertEqual((first["mode"], first["kept"]), ("direct", False))
        self.assertEqual(log["rounds"][0]["candidate"], "candidate-000")
        self.assertTrue(all(r["actions"][0]["mode"] == "probe" for r in log["rounds"][1:]))
        self.assertEqual(log["objects"]["chair"]["outcome"], "pass")
        self.assertConsistent()


class TypedFeedbackTest(LoopCase):
    def test_probing_repairs_a_scaled_object_within_budget(self):
        log = self.run_loop(scale("chair", 1.08), mode="typed")
        chair = log["objects"]["chair"]
        self.assertEqual(chair["outcome"], "pass")
        self.assertLessEqual(chair["verifications"], 8)
        self.assertGreater(log["totals"]["rounds"], 1)
        kept = [a["kept"] for r in log["rounds"] for a in r["actions"]]
        self.assertIn(False, kept)  # the first probe grows the object and is dropped
        self.assertLess(abs(self.size("chair")[0] / 0.4 - 1), 0.02)
        self.assertConsistent()

    def test_mixed_round_keeps_only_the_helpful_correction(self):
        log = self.run_loop(scale("chair", 0.92), scale("bin", 1.08), mode="typed")
        first = {a["object_id"]: a["kept"] for a in log["rounds"][0]["actions"]}
        self.assertEqual(first, {"bin": False, "chair": True})  # both were grown by 5%
        self.assertEqual(log["rounds"][0]["candidate"], "candidate-001")
        committed = self.backend.scenes["candidate-001"]
        self.assertAlmostEqual(committed["chair"]["size"][0], 0.4 * 0.92 * 1.05)
        self.assertAlmostEqual(committed["bin"]["size"][0], 0.3 * 1.08)
        self.assertEqual(log["totals"]["failing"], 0)
        self.assertConsistent()

    def test_verification_budget_stops_the_search(self):
        log = self.run_loop(scale("chair", 1.08), mode="typed", rule=StopRule(max_verifications=2))
        chair = log["objects"]["chair"]
        self.assertEqual((chair["final_status"], chair["outcome"], chair["verifications"]),
                         ("fail", "budget", 2))
        self.assertEqual(log["totals"]["rounds"], 1)
        self.assertAlmostEqual(chair["final_score"], chair["initial_score"])
        self.assertConsistent()

    def test_rider_is_left_alone_while_its_support_still_fails(self):
        log = self.run_loop(move("desk", 0.04, 0.03, 0.0), mode="typed",
                            rule=StopRule(max_verifications=3))
        self.assertEqual(log["objects"]["desk"]["outcome"], "budget")
        monitor = log["objects"]["monitor"]
        self.assertEqual((monitor["outcome"], monitor["verifications"]), ("support_failing", 1))
        acted = {a["object_id"] for r in log["rounds"] for a in r["actions"]}
        self.assertEqual(acted, {"desk"})
        self.assertConsistent()

    def test_probing_moves_a_carried_object_back_with_its_support(self):
        log = self.run_loop(move("desk", 0.05, 0.0, 0.0), mode="typed")
        self.assertEqual(log["objects"]["desk"]["outcome"], "pass")
        self.assertEqual(log["objects"]["monitor"]["final_status"], "pass")
        self.assertConsistent()


class ScoreOnlyFeedbackTest(LoopCase):
    def test_nothing_is_repaired_without_a_diagnosis(self):
        log = self.run_loop(scale("chair", 1.08), mode="score-only")
        self.assertEqual(log["rounds"], [])
        chair = log["objects"]["chair"]
        self.assertEqual((chair["final_status"], chair["outcome"]), ("fail", "silhouette_only"))
        self.assertEqual(log["totals"]["verifier_calls"], 1)
        self.assertEqual((log["totals"]["repaired"], log["totals"]["failing"]), (0, 1))
        self.assertConsistent()


if __name__ == "__main__":
    unittest.main()
