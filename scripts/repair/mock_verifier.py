"""Mock verifier: compare a candidate's boxes with ground-truth boxes.

    python3 scripts/repair/mock_verifier.py --truth truth.json \\
        --candidate boxes.json --mode sized --out feedback.json

Both inputs come from scene_boxes.py: the truth from the clean scene, the
candidate from the scene under test. Writes verifier feedback (see
feedback.schema.json). This stands in for a real verifier while the repair loop
is developed, and it knows the answer, so it is not evidence of repair quality
on real data.

The score is the 3D IoU of an object's world box with its true box. `--mode`
sets how much the feedback reveals about a failing object:

    sized       error type and the correction that would fix it
    typed       error type only
    score-only  nothing beyond the score (a silhouette_mismatch diagnosis)
"""
import argparse
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import feedback as feedback_schema  # noqa: E402

MODES = ("sized", "typed", "score-only")
NAME, VERSION = "mock-box", "1"
FLAT_M = 1e-6


def box_iou(a, b):
    """3D IoU of two axis-aligned boxes given as records with bbox_min / bbox_max.

    An axis along which both boxes are flat (a plane) is left out if they lie
    at the same height on it, so flat objects are compared by area.
    """
    inter = vol_a = vol_b = 1.0
    for lo_a, hi_a, lo_b, hi_b in zip(a["bbox_min"], a["bbox_max"], b["bbox_min"], b["bbox_max"]):
        if hi_a - lo_a < FLAT_M and hi_b - lo_b < FLAT_M:
            if abs(lo_a - lo_b) < FLAT_M:
                continue
            return 0.0
        inter *= max(0.0, min(hi_a, hi_b) - max(lo_a, lo_b))
        vol_a *= hi_a - lo_a
        vol_b *= hi_b - lo_b
    union = vol_a + vol_b - inter
    return inter / union if union > 0 else 0.0


def _diagnose(truth, cand, mode, scale_tol, position_tol_m):
    """Diagnoses for one failing object, most informative mode first."""
    ratio = [c / t for c, t in zip(cand["local_size"], truth["local_size"])]
    delta = [t - c for t, c in zip(truth["foot"], cand["foot"])]
    diagnoses = []
    if max(abs(r - 1) for r in ratio) > scale_tol:
        diagnoses.append({"type": "scale_mismatch", "confidence": 0.9,
                          "factor": [1 / r for r in ratio]})
    if math.sqrt(sum(d * d for d in delta)) > position_tol_m:
        # Fix size first: scaling keeps the foot fixed, so the offset stays valid.
        diagnoses.append({"type": "position_mismatch",
                          "confidence": 0.6 if diagnoses else 0.9, "delta_m": delta})
    if mode == "score-only" or not diagnoses:
        return [{"type": "silhouette_mismatch", "confidence": 0.9}]
    if mode == "typed":
        return [{"type": d["type"], "confidence": d["confidence"]} for d in diagnoses]
    return diagnoses


def verify(truth, candidate, mode="sized", pass_iou=0.95, scale_tol=0.02, position_tol_m=0.005):
    """Feedback document for a candidate box export, judged against a truth export."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    objects = []
    for oid, cand in sorted(candidate["objects"].items()):
        true = truth["objects"].get(oid)
        if true is None:
            objects.append({"object_id": oid, "status": "unknown", "score": 0.0, "diagnoses": []})
            continue
        score = box_iou(true, cand)
        passed = score >= pass_iou
        ratio = [c / t for c, t in zip(cand["local_size"], true["local_size"])]
        objects.append({
            "object_id": oid, "status": "pass" if passed else "fail", "score": score,
            "metrics": {"size_ratio_x": ratio[0], "size_ratio_y": ratio[1], "size_ratio_z": ratio[2],
                        "foot_error_m": math.dist(true["foot"], cand["foot"])},
            "diagnoses": [] if passed else _diagnose(true, cand, mode, scale_tol, position_tol_m),
        })
    return feedback_schema.validate({
        "schema_version": 1,
        "candidate": {"scene": candidate["scene"], "revision": candidate["sha256"][:12]},
        "verifier": {"name": NAME, "version": f"{VERSION}/{mode}"},
        "objects": objects,
    })


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--truth", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--mode", choices=MODES, default="sized")
    parser.add_argument("--pass-iou", type=float, default=0.95)
    args = parser.parse_args(argv)
    if args.out.exists():
        print(f"mock_verifier: output already exists: {args.out}", file=sys.stderr)
        return 1
    document = verify(json.loads(args.truth.read_text()), json.loads(args.candidate.read_text()),
                      args.mode, args.pass_iou)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(document, indent=1) + "\n")
    failing = sum(o["status"] == "fail" for o in document["objects"])
    print(f"mock_verifier: {failing} of {len(document['objects'])} object(s) fail -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
