"""Verify one object of a saved scene against reference masks and repair it.

One command for a reconstruction agent to call during layout review:

    python scripts/repair/repair_object.py --scene SCENE.blend \\
        --object-id desk_front_1 --reference MASK_DIR --out NEW_DIR

It runs the repair loop (run_loop.py) with the Task 2 silhouette verifier on
the scene as given, then writes into NEW_DIR:

    report.json      scores before and after, kept corrections, cost
    repaired.blend   the corrected scene, only when the score improved
    loop/            the full run directory of run_loop.py

The source scene is never modified. Only uniform scale and translation of the
object are corrected; objects resting on it move with it.

MASK_DIR holds the reference masks 000000.png and 000193.png. The verifier
reads the reconstruction's cameras and cached frames from --baseline-root
(default: the current directory, or GEOMETRIC_VERIFIER_BASELINE_ROOT), which
must contain runs/tum_office/reference32/. It supports `desk_front_1` only.
Needs numpy, Pillow, jsonschema and Blender (--blender or BLENDER_BIN).
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import policy  # noqa: E402
import run_loop  # noqa: E402
import silhouette_verifier  # noqa: E402

NOTE = ("Only uniform scale and translation were tried. A remaining gap can come from "
        "shape, rotation, occlusion or the reference masks; review it as usual.")


def view_scores(feedback):
    metrics = feedback["objects"][0].get("metrics", {})
    return {str(frame): metrics.get(f"iou_f{frame}") for frame in silhouette_verifier.FRAMES}


def build_report(log, feedbacks, object_id, repaired_scene):
    """Summary of one run. `feedbacks` are the verifier documents in call order."""
    first = feedbacks[0]["objects"][0]["score"]
    # The loop log lists only objects that failed the first verification.
    entry = log["objects"].get(object_id, {"initial_score": first, "final_score": first,
                                           "verifications": 1})
    final = next(f for f in feedbacks if f["objects"][0]["score"] == entry["final_score"])
    kept = [{"type": a["type"], "applied": a["applied"]}
            for r in log["rounds"] for a in r["actions"] if a["kept"] and a["object_id"] == object_id]
    return {
        "schema_version": 1,
        "object_id": object_id,
        "scene": log["run"]["source"],
        "reference": log["run"]["reference"],
        "score": "equal-view mean silhouette IoU",
        "score_before": entry["initial_score"],
        "score_after": entry["final_score"],
        "improved": bool(kept),
        "view_iou_before": view_scores(feedbacks[0]),
        "view_iou_after": view_scores(final),
        "corrections": kept,
        "verifications": entry["verifications"],
        "seconds": log["totals"]["wall_s"],
        "repaired_scene": str(repaired_scene) if kept else None,
        "note": NOTE,
    }


def run(scene, object_id, reference, out, baseline_root=None, blender=None,
        max_verifications=policy.StopRule().max_verifications):
    if object_id != silhouette_verifier.OBJECT_ID:
        raise ValueError(f"only {silhouette_verifier.OBJECT_ID!r} is supported, not {object_id!r}")
    scene, reference, out = Path(scene).resolve(), Path(reference).resolve(), Path(out).resolve()
    for frame in silhouette_verifier.FRAMES:
        if not (reference / silhouette_verifier.mask_name(frame)).is_file():
            raise ValueError(f"reference mask missing: {reference / silhouette_verifier.mask_name(frame)}")
    root = Path(baseline_root or os.environ.get("GEOMETRIC_VERIFIER_BASELINE_ROOT") or Path.cwd()).resolve()
    if not (root / "runs/tum_office/reference32/alignment/cameras.json").is_file():
        raise ValueError(f"no reconstruction cameras under {root}; pass --baseline-root")
    if out.exists():
        raise ValueError(f"output already exists: {out}")
    os.environ["GEOMETRIC_VERIFIER_BASELINE_ROOT"] = str(root)

    log = run_loop.run(scene, None, out / "loop", blender=blender, verifier="silhouette",
                       reference=reference, rule=policy.StopRule(max_verifications=max_verifications))
    feedbacks = [json.loads(p.read_text()) for p in sorted((out / "loop").glob("verify-*/feedback.json"))]
    report = build_report(log, feedbacks, object_id, out / "repaired.blend")
    if report["improved"]:
        shutil.copyfile(out / "loop" / log["final_candidate"], out / "repaired.blend")
    (out / "report.json").write_text(json.dumps(report, indent=1) + "\n")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--scene", type=Path, required=True, help="saved .blend to check")
    parser.add_argument("--object-id", required=True)
    parser.add_argument("--reference", type=Path, required=True, help="directory of reference masks")
    parser.add_argument("--out", type=Path, required=True, help="new directory for the results")
    parser.add_argument("--baseline-root", type=Path, help="directory holding runs/tum_office/reference32")
    parser.add_argument("--max-verifications", type=int, default=policy.StopRule().max_verifications)
    parser.add_argument("--blender")
    args = parser.parse_args(argv)
    try:
        report = run(args.scene, args.object_id, args.reference, args.out, args.baseline_root,
                     args.blender, args.max_verifications)
    except (RuntimeError, OSError, ValueError) as error:
        print(f"repair_object: {error}", file=sys.stderr)
        return 1
    print(f"repair_object: {report['object_id']} mean IoU {report['score_before']:.3f} -> "
          f"{report['score_after']:.3f} in {report['verifications']} verifications, "
          f"{report['seconds']} s")
    if report["improved"]:
        print(f"repair_object: corrected scene -> {report['repaired_scene']}")
    else:
        print("repair_object: no correction improved the score; keep the original scene")
    print(f"repair_object: report -> {args.out / 'report.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
