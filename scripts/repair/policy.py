"""Bounded rule-based repair policy: verifier feedback -> per-object transform actions.

Pure Python, no Blender. The Blender side only applies the returned actions.
Per object and iteration, at most one correction is applied, so a score change
can be attributed to a single action. Diagnoses are tried from the most
confident down: when one has nothing left to try (its probe ran out of steps,
or its budget is spent), the next one is used. A probe that has made progress
(some step of it was kept) is continued until it runs out of steps, even if
the verifier now ranks another diagnosis higher: the ranking of a nearly
repaired object is unreliable.

A diagnosis with a correction size (factor / delta_m) is applied directly. One
without a size, or whose suggested size did not help, is probed: take a small
step in one candidate direction, keep it if the score improves, otherwise undo
it and try the next direction or a smaller step.

Use per iteration:
    result = plan(feedback, states)          # actions to apply, objects skipped
    state = advance(state, action)           # after applying an action
    ... re-verify ...
    state = resolve(state, action, improved(old, new))  # keep it, or undo it
    decide(verifications, status)            # "pass", "budget" or "continue"
"""
from dataclasses import dataclass, replace
import math


@dataclass(frozen=True)
class Limits:
    max_scale_step: float = 0.10         # per axis, |factor - 1| in one iteration
    max_translate_step_m: float = 0.05   # norm of one translation step
    max_total_scale: float = 0.25        # per axis, |cumulative factor - 1| vs. original
    max_total_translate_m: float = 0.20  # norm of cumulative offset vs. original
    min_confidence: float = 0.5
    gain: float = 1.0                    # fraction of a suggested correction to apply
    probe_scale_step: float = 0.05       # first probing step, uniform scale
    probe_translate_step_m: float = 0.025
    min_probe_scale_step: float = 0.01   # stop probing below this step
    min_probe_translate_step_m: float = 0.005


@dataclass(frozen=True)
class Probe:
    """Search state for one object while probing an unsized diagnosis."""
    kind: str                # "scale" or "translate"
    step: float
    locked: int = None       # direction index that improved last time
    prefer: int = None       # direction to try first after a step reduction
    failed: tuple = ()       # direction indices that did not help at this step
    exhausted: bool = False


@dataclass(frozen=True)
class ObjectState:
    """Correction already applied to an object, relative to its original transform."""
    scale: tuple = (1.0, 1.0, 1.0)
    offset_m: tuple = (0.0, 0.0, 0.0)
    direct_rejected: tuple = ()  # kinds whose suggested correction did not help
    probes: tuple = ()           # at most one Probe per kind; each keeps its own search state

    def probe_for(self, kind):
        return next((p for p in self.probes if p.kind == kind), None)

    def with_probe(self, probe):
        others = tuple(p for p in self.probes if p.kind != probe.kind)
        return replace(self, probes=others + (probe,))


@dataclass(frozen=True)
class StopRule:
    max_verifications: int = 8  # verifier calls per object, including the first
    min_gain: float = 0.005     # smaller score change does not count as improvement


EPS = 1e-9
KIND = {"scale_mismatch": "scale", "position_mismatch": "translate"}
SIZE_FIELD = {"scale": "factor", "translate": "delta_m"}
PRIORITY = {"scale": 0, "translate": 1}  # tie-break on equal confidence
# Probing directions. Scale is uniform; translation stays in the floor plane.
DIRECTIONS = {"scale": (1, -1),
              "translate": ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0))}


def _clamp(x, lo, hi):
    return min(max(x, lo), hi)


def _norm(v):
    return math.sqrt(sum(c * c for c in v))


def _bounded_scale(step, state, limits):
    """Clamp a per-axis step factor to the per-step and cumulative limits."""
    notes, applied = [], []
    for axis, (f, c) in enumerate(zip(step, state.scale)):
        bounded = _clamp(f, 1 - limits.max_scale_step, 1 + limits.max_scale_step)
        if abs(bounded - f) > EPS:
            notes.append(f"step_limit[{'xyz'[axis]}]")
        total = _clamp(c * bounded, 1 - limits.max_total_scale, 1 + limits.max_total_scale)
        if abs(total - c * bounded) > EPS:
            notes.append(f"total_limit[{'xyz'[axis]}]")
        applied.append(total / c)
    return applied, notes, all(abs(a - 1) < EPS for a in applied)


def _bounded_translate(step, state, limits):
    """Shorten a translation step to the limits, keeping its direction."""
    notes, d = [], list(step)
    n = _norm(d)
    if n > limits.max_translate_step_m + EPS:
        d = [c * limits.max_translate_step_m / n for c in d]
        notes.append("step_limit")
    o, cap = state.offset_m, limits.max_total_translate_m
    if _norm([a + b for a, b in zip(o, d)]) > cap + EPS:
        # Largest t in [0, 1] with |o + t d| = cap.
        a = sum(c * c for c in d)
        b = 2 * sum(x * y for x, y in zip(o, d))
        c = sum(x * x for x in o) - cap * cap
        disc = b * b - 4 * a * c
        t = max(0.0, (-b + math.sqrt(disc)) / (2 * a)) if disc >= 0 and a > 0 else 0.0
        d = [x * min(t, 1.0) for x in d]
        notes.append("total_limit")
    return d, notes, _norm(d) < EPS


BOUNDED = {"scale": _bounded_scale, "translate": _bounded_translate}


def _candidates(obj, limits):
    """Actionable diagnoses, most confident first, or the reason there are none."""
    diags = obj["diagnoses"]
    usable = [d for d in diags if d["type"] in KIND and d["confidence"] >= limits.min_confidence]
    if usable:
        return sorted(usable, key=lambda d: (-d["confidence"], PRIORITY[KIND[d["type"]]])), None
    if any(d["type"] in KIND for d in diags):
        return [], "low_confidence"
    return [], "silhouette_only" if diags else "no_diagnosis"


def _direct(diag, kind, state, limits):
    requested = list(diag[SIZE_FIELD[kind]])
    if kind == "scale":
        step = [1 + limits.gain * (f - 1) for f in requested]
    else:
        step = [limits.gain * c for c in requested]
    applied, notes, is_noop = BOUNDED[kind](step, state, limits)
    return {"mode": "direct", "requested": requested, "applied": applied, "limited_by": notes}, is_noop


def _probe_steps(kind, limits):
    if kind == "scale":
        return limits.probe_scale_step, limits.min_probe_scale_step
    return limits.probe_translate_step_m, limits.min_probe_translate_step_m


def _probe_order(probe, suggestion):
    """Direction indices still worth trying, best guess first.

    `suggestion` is the size of a rejected direct correction, if any: its
    direction is tried first, since it may only have overshot.
    """
    if probe.locked is not None:
        return [probe.locked]
    n = len(DIRECTIONS[probe.kind])
    order = list(range(n))
    if suggestion and probe.kind == "scale":
        order = [1, 0] if sum(suggestion) < len(suggestion) else [0, 1]
    elif suggestion:
        dot = [sum(a * b for a, b in zip(DIRECTIONS["translate"][i], suggestion)) for i in range(n)]
        order.sort(key=lambda i: -dot[i])
    if probe.prefer is not None:
        order.sort(key=lambda i: i != probe.prefer)
    return [i for i in order if i not in probe.failed]


def _probe(suggestion, kind, state, limits):
    """Next probing step, or the reason there is none."""
    probe = state.probe_for(kind) or Probe(kind, _probe_steps(kind, limits)[0])
    if probe.exhausted:
        return None, "probe_exhausted"
    for i in _probe_order(probe, suggestion):
        if kind == "scale":
            step = [1 + DIRECTIONS[kind][i] * probe.step] * 3
        else:
            step = [c * probe.step for c in DIRECTIONS[kind][i]]
        applied, notes, is_noop = BOUNDED[kind](step, state, limits)
        if not is_noop:
            return {"mode": "probe", "requested": None, "applied": applied, "limited_by": notes,
                    "probe": {"direction": i, "step": probe.step}}, None
    return None, "budget_exhausted"


def plan(feedback, states=None, limits=Limits()):
    """Return {"actions": [...], "skipped": [...]} for one validated feedback document."""
    states = states or {}
    actions, skipped = [], []

    def skip(oid, reason):
        skipped.append({"object_id": oid, "reason": reason})

    for obj in feedback["objects"]:
        oid = obj["object_id"]
        if obj["status"] != "fail":
            skip(oid, f"status_{obj['status']}")
            continue
        candidates, reason = _candidates(obj, limits)
        state = states.get(oid, ObjectState())
        active = {p.kind for p in state.probes if p.prefer is not None and not p.exhausted}
        candidates.sort(key=lambda d: KIND[d["type"]] not in active)  # stable: keeps ranking
        for diag in candidates:
            kind = KIND[diag["type"]]
            suggestion = diag.get(SIZE_FIELD[kind])
            if suggestion is None or kind in state.direct_rejected:
                body, why = _probe(suggestion, kind, state, limits)
            else:
                body, is_noop = _direct(diag, kind, state, limits)
                why = "budget_exhausted" if is_noop else None
            if body and not why:
                actions.append({"object_id": oid, "type": kind, "diagnosis": diag["type"],
                                "confidence": diag["confidence"], **body})
                break
            reason = reason or why  # report why the most confident diagnosis gave nothing
        else:
            skip(oid, reason)
    return {"actions": actions, "skipped": skipped}


def advance(state, action):
    """Cumulative state after applying one action."""
    if action["mode"] == "probe" and state.probe_for(action["type"]) is None:
        state = state.with_probe(Probe(action["type"], action["probe"]["step"]))
    if action["type"] == "scale":
        return replace(state, scale=tuple(c * a for c, a in zip(state.scale, action["applied"])))
    return replace(state, offset_m=tuple(c + a for c, a in zip(state.offset_m, action["applied"])))


def revert(state, action):
    """Inverse of advance()."""
    if action["type"] == "scale":
        return replace(state, scale=tuple(c / a for c, a in zip(state.scale, action["applied"])))
    return replace(state, offset_m=tuple(c - a for c, a in zip(state.offset_m, action["applied"])))


def resolve(state, action, improved, limits=Limits()):
    """State after re-verifying an applied action.

    If the score did not improve, the action is undone (the caller restores the
    previous scene). A rejected suggestion is not applied again: later plans
    probe that kind of correction instead. A rejected probe moves on to the next
    direction, or halves the step once every direction has failed or a
    previously good direction stops helping.
    """
    if action["mode"] == "direct":
        if improved:
            return state
        rejected = state.direct_rejected + (action["type"],)
        return replace(revert(state, action), direct_rejected=rejected)
    probe, i = state.probe_for(action["type"]), action["probe"]["direction"]
    if improved:
        return state.with_probe(replace(probe, locked=i, prefer=i, failed=()))
    failed = probe.failed + (i,)
    if probe.locked == i or len(failed) == len(DIRECTIONS[probe.kind]):
        probe = replace(probe, locked=None, step=probe.step / 2, failed=())
    else:
        probe = replace(probe, failed=failed)
    probe = replace(probe, exhausted=probe.step < _probe_steps(probe.kind, limits)[1] - EPS)
    return revert(state, action).with_probe(probe)


def improved(old_score, new_score, rule=StopRule()):
    """Whether a re-verified action helped enough to keep."""
    return new_score - old_score >= rule.min_gain


def decide(verifications, status, rule=StopRule()):
    """Whether to keep repairing an object after `verifications` verifier calls.

    Returns "pass", "budget" or "continue". plan() reports the other reasons an
    object stops (nothing left to try) in its skipped list.
    """
    if status == "pass":
        return "pass"
    if verifications >= rule.max_verifications:
        return "budget"
    return "continue"
