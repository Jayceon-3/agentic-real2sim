"""Verification -> repair -> re-verification loop.

run_loop() drives a backend that can verify a candidate scene and apply a plan
to it. Each round:

1. plan corrections for the failing objects (policy.plan), leaving out objects
   that rest on a failing object: their error usually comes from the support,
   and they are carried along when it is corrected;
2. apply all of them to a trial copy and verify it;
3. keep the corrections whose object improved, drop the others;
4. the next candidate is the previous one plus the kept corrections only.

Scores of the candidate after a mixed round (some kept, some dropped) are taken
from the trial for objects whose correction was kept and from the previous
verification for the rest. This assumes one object's score does not depend on
another's correction, apart from objects resting on it. The final candidate is
always verified directly.
"""
import copy
import time

import policy


class Backend:
    """What the loop needs from a scene implementation. Candidates are opaque handles."""

    def verify(self, candidate, label):
        """Return (feedback document, {object_id: box record with "rests_on"})."""
        raise NotImplementedError

    def apply(self, candidate, plan, label):
        """Return a new candidate: `candidate` with `plan` applied. Never edits in place."""
        raise NotImplementedError


def _by_id(feedback):
    return {obj["object_id"]: obj for obj in feedback["objects"]}


def _supports(oid, boxes):
    """Ids of the objects `oid` rests on, directly or through others."""
    chain, seen = [], {oid}
    current = boxes.get(oid, {}).get("rests_on")
    while current and current not in seen:
        chain.append(current)
        seen.add(current)
        current = boxes.get(current, {}).get("rests_on")
    return chain


def _merge(previous, trial, stale):
    """Per-object records: the trial's, except the previous ones for ids in `stale`."""
    merged = dict(trial)
    for oid in stale:
        if oid in previous:
            merged[oid] = previous[oid]
        else:
            merged.pop(oid, None)
    return merged


def run_loop(backend, candidate, limits=policy.Limits(), rule=policy.StopRule(), max_rounds=100):
    """Repair `candidate` until nothing more can be done. Returns the log dictionary."""
    clock = {"verify_s": 0.0, "apply_s": 0.0}
    calls = {"verify": 0, "apply": 0}

    def verify(cand, label):
        started = time.perf_counter()
        feedback, boxes = backend.verify(cand, label)
        clock["verify_s"] += time.perf_counter() - started
        calls["verify"] += 1
        return _by_id(feedback), boxes

    def apply(cand, actions, label):
        started = time.perf_counter()
        result = backend.apply(cand, {"actions": actions}, label)
        clock["apply_s"] += time.perf_counter() - started
        calls["apply"] += 1
        return result

    started = time.perf_counter()
    records, boxes = verify(candidate, "verify-000")
    initial = copy.deepcopy(records)
    measured = True          # whether `records` came from verifying `candidate` itself
    states, verifications, reasons, rounds = {}, {}, {}, []
    watched = {oid for oid, rec in records.items() if rec["status"] == "fail"}

    while len(rounds) < max_rounds:
        over_budget = {oid for oid in watched if records.get(oid, {}).get("status") == "fail"
                       and policy.decide(verifications.get(oid, 1), "fail", rule) == "budget"}
        plannable = {"objects": [rec for oid, rec in records.items() if oid not in over_budget]}
        planned = policy.plan(plannable, states, limits)
        reasons = {s["object_id"]: s["reason"] for s in planned["skipped"]}
        reasons.update({oid: "budget" for oid in over_budget})
        failing = {oid for oid, rec in records.items() if rec["status"] == "fail"}
        actions, deferred = [], []
        for action in planned["actions"]:
            waiting = set(_supports(action["object_id"], boxes)) & failing
            (deferred if waiting else actions).append(action)
        reasons.update({a["object_id"]: "support_failing" for a in deferred})
        if not actions:
            break

        number = len(rounds) + 1
        trial = apply(candidate, actions, f"trial-{number:03d}")
        trial_records, trial_boxes = verify(trial, f"verify-{number:03d}")
        kept, dropped, outcome = [], [], []
        for action in actions:
            oid = action["object_id"]
            watched.add(oid)
            verifications[oid] = verifications.get(oid, 1) + 1
            old, new = records[oid]["score"], trial_records[oid]["score"]
            keep = trial_records[oid]["status"] == "pass" or policy.improved(old, new, rule)
            state = policy.advance(states.get(oid, policy.ObjectState()), action)
            states[oid] = policy.resolve(state, action, keep, limits)
            (kept if keep else dropped).append(action)
            outcome.append({**action, "old_score": old, "new_score": new, "kept": keep})

        if not dropped:
            candidate, records, boxes, measured = trial, trial_records, trial_boxes, True
        elif kept:
            candidate = apply(candidate, kept, f"candidate-{number:03d}")
            dropped_ids = {a["object_id"] for a in dropped}
            stale = dropped_ids | {oid for oid in boxes if set(_supports(oid, boxes)) & dropped_ids}
            records = _merge(records, trial_records, stale)
            boxes = _merge(boxes, trial_boxes, stale)
            measured = False
        rounds.append({"round": number, "actions": outcome,
                       "deferred": [a["object_id"] for a in deferred],
                       "trial": str(trial), "candidate": str(candidate)})

    if not measured:
        records, boxes = verify(candidate, "verify-final")

    objects = {}
    for oid in sorted(watched):
        final = records.get(oid)
        status = final["status"] if final else "missing"
        objects[oid] = {
            "initial_status": initial[oid]["status"], "initial_score": initial[oid]["score"],
            "final_status": status, "final_score": final["score"] if final else None,
            "verifications": verifications.get(oid, 1),
            "outcome": "pass" if status == "pass" else reasons.get(oid, status),
        }
    return {
        "schema_version": 1,
        "config": {"limits": vars(limits), "stop_rule": vars(rule)},
        "rounds": rounds,
        "objects": objects,
        "final_candidate": str(candidate),
        "totals": {"rounds": len(rounds), "verifier_calls": calls["verify"],
                   "apply_calls": calls["apply"],
                   "repaired": sum(o["outcome"] == "pass" and o["initial_status"] == "fail"
                                   for o in objects.values()),
                   "failing": sum(o["final_status"] != "pass" for o in objects.values()),
                   "verify_s": round(clock["verify_s"], 3), "apply_s": round(clock["apply_s"], 3),
                   "elapsed_s": round(time.perf_counter() - started, 3)},
    }
