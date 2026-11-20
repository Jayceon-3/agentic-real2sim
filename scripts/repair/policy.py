"""Bounded rule-based repair policy: verifier feedback -> per-object transform actions.

Pure Python, no Blender. The Blender side only applies the returned actions.
Per object and iteration, at most one correction is applied (the most confident
actionable diagnosis), so a score change can be attributed to a single action.

Use per iteration:
    result = plan(feedback, states)          # actions to apply, objects skipped
    state = advance(state, action)           # after applying an action
    ... re-verify ...
    state = resolve(state, action, improved) # keep it, or undo it and remember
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


@dataclass(frozen=True)
class ObjectState:
    """Correction already applied to an object, relative to its original transform."""
    scale: tuple = (1.0, 1.0, 1.0)
    offset_m: tuple = (0.0, 0.0, 0.0)
    direct_rejected: bool = False  # a suggested correction was applied and did not help


EPS = 1e-9
KIND = {"scale_mismatch": "scale", "position_mismatch": "translate"}
SIZE_FIELD = {"scale": "factor", "translate": "delta_m"}
PRIORITY = {"scale": 0, "translate": 1}  # tie-break on equal confidence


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


def _select(obj, limits):
    """Most confident actionable diagnosis, or the reason there is none."""
    diags = obj["diagnoses"]
    usable = [d for d in diags if d["type"] in KIND and d["confidence"] >= limits.min_confidence]
    if usable:
        return min(usable, key=lambda d: (-d["confidence"], PRIORITY[KIND[d["type"]]])), None
    if any(d["type"] in KIND for d in diags):
        return None, "low_confidence"
    return None, "silhouette_only" if diags else "no_diagnosis"


def _direct(diag, kind, state, limits):
    requested = list(diag[SIZE_FIELD[kind]])
    if kind == "scale":
        step = [1 + limits.gain * (f - 1) for f in requested]
    else:
        step = [limits.gain * c for c in requested]
    applied, notes, is_noop = BOUNDED[kind](step, state, limits)
    return {"mode": "direct", "requested": requested, "applied": applied, "limited_by": notes}, is_noop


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
        diag, reason = _select(obj, limits)
        if diag is None:
            skip(oid, reason)
            continue
        kind = KIND[diag["type"]]
        state = states.get(oid, ObjectState())
        if SIZE_FIELD[kind] not in diag:
            skip(oid, "unsized")
            continue
        if state.direct_rejected:
            skip(oid, "direct_rejected")
            continue
        body, is_noop = _direct(diag, kind, state, limits)
        if is_noop:
            skip(oid, "budget_exhausted")
            continue
        actions.append({"object_id": oid, "type": kind, "diagnosis": diag["type"],
                        "confidence": diag["confidence"], **body})
    return {"actions": actions, "skipped": skipped}


def advance(state, action):
    """Cumulative state after applying one action."""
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
    previous scene) and the suggestion is not tried again.
    """
    if improved:
        return state
    return replace(revert(state, action), direct_rejected=True)
