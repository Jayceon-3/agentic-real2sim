"""Choose between candidate scenes of one object by silhouette score.

One command for a reconstruction agent that has more than one way to build an
object, for example a procedural asset and a SAM 3D Objects asset, each placed
in its own copy of the room:

    python scripts/pipeline/select_asset.py --object-id chair_front_guest \\
        --candidate procedural=A.blend --candidate sam3d=B.blend \\
        --reference MASK_DIR --views VIEWS_DIR --out NEW_DIR

Every candidate is rendered from the source cameras with the Task 2 silhouette
verifier and scored against the reference masks in MASK_DIR (one binary PNG per
source frame, named 000045.png). The candidate with the highest equal-view mean
IoU is selected; on a tie the one listed first wins, so list the preferred
(usually the editable procedural) candidate first. NEW_DIR receives:

    selection.json   scores of all candidates, the selected one and the margin
    NAME/            the verification of each candidate (masks, feedback.json)

No scene is modified. Use masks of development views only: frames used here
must not be used again to report the quality of the result.

--object-id is the authored `instance_id` of the object in every candidate.
The cameras and source frames come from --views DIR (views.json, source_frames/
and the cameras.json it names); without it, from an AHa-3D TUM reconstruction
under --baseline-root (default: the current directory, or
GEOMETRIC_VERIFIER_BASELINE_ROOT). A candidate that cannot be scored (object
missing or not visible) gets no score and is never selected.
Needs numpy, Pillow, jsonschema and Blender (--blender or BLENDER_BIN).
"""
import argparse
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "repair"))
import repair_object  # noqa: E402
import silhouette_verifier  # noqa: E402

SCORE = "equal-view mean silhouette IoU"


def choose(scores):
    """Pick from [(name, score or None), ...] in listed order.

    Returns (name, margin): the first candidate with the highest score, and its
    lead over the best other scored candidate (None when there is no other).
    """
    scored = [(name, score) for name, score in scores if score is not None]
    if not scored:
        raise ValueError("no candidate could be scored")
    best = max(score for _, score in scored)
    name = next(name for name, score in scored if score == best)
    others = [score for other, score in scored if other != name]
    return name, (best - max(others) if others else None)


def parse_candidates(items):
    """['name=path', ...] -> [(name, Path), ...], names unique and usable as folder names."""
    candidates = []
    for item in items:
        name, separator, path = item.partition("=")
        if not separator or not name or not path:
            raise ValueError(f"candidate must be NAME=SCENE.blend, got {item!r}")
        if not name.replace("-", "").replace("_", "").isalnum():
            raise ValueError(f"candidate name {name!r} must be letters, digits, '-' or '_'")
        if name in (n for n, _ in candidates) or name == "prepared":
            raise ValueError(f"candidate name {name!r} is duplicated or reserved")
        candidates.append((name, Path(path)))
    if len(candidates) < 2:
        raise ValueError("pass at least two --candidate NAME=SCENE.blend")
    return candidates


def select(candidates, object_id, reference, out, views=None, baseline_root=None,
           blender=None, exclude_collections=()):
    """Score `candidates` [(name, scene), ...] and write out/selection.json. Returns the report."""
    reference, out = Path(reference).resolve(), Path(out).resolve()
    frames = silhouette_verifier.mask_frames(reference)
    if not frames:
        raise ValueError(f"no reference masks (NNNNNN.png) in {reference}")
    for _, scene in candidates:
        if not Path(scene).is_file():
            raise ValueError(f"no scene at {scene}")
    if views:
        views = Path(views).resolve()
        repair_object.check_views(views, frames)
    else:
        root = Path(baseline_root or os.environ.get("GEOMETRIC_VERIFIER_BASELINE_ROOT") or Path.cwd()).resolve()
        if not (root / "runs/tum_office/reference32/alignment/cameras.json").is_file():
            raise ValueError(f"no reconstruction cameras under {root}; pass --views or --baseline-root")
        baseline_root = root
    if out.exists():
        raise ValueError(f"output already exists: {out}")

    verifier = silhouette_verifier.SilhouetteVerifier(
        silhouette_verifier.find_blender(blender), out / "prepared", reference,
        baseline_root=baseline_root, object_id=object_id, views=views,
        exclude_collections=exclude_collections)
    records = []
    for name, scene in candidates:
        scene = Path(scene).resolve()
        record = {"name": name, "scene": str(scene), "score": None}
        try:
            result = verifier.verify(scene, out / name)["objects"][0]
        except RuntimeError as error:
            record["error"] = str(error).strip().splitlines()[-1]
        else:
            if result["status"] == "unknown":
                record["error"] = "no view with a valid reference and rendered mask"
            else:
                record["score"] = result["score"]
                record["view_iou"] = {key[len("iou_f"):]: value for key, value
                                      in result["metrics"].items() if key.startswith("iou_f")}
        records.append(record)

    selected, margin = choose([(r["name"], r["score"]) for r in records])
    report = {
        "schema_version": 1,
        "object_id": object_id,
        "reference": str(reference),
        "frames": list(frames),
        "score": SCORE,
        "candidates": records,
        "selected": selected,
        "selected_scene": next(r["scene"] for r in records if r["name"] == selected),
        "margin": margin,
        "rule": "highest score; first listed wins a tie",
    }
    (out / "selection.json").write_text(json.dumps(report, indent=1) + "\n")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--object-id", required=True)
    parser.add_argument("--candidate", action="append", default=[], metavar="NAME=SCENE.blend",
                        help="a saved scene holding one version of the object (repeat; preferred first)")
    parser.add_argument("--reference", type=Path, required=True,
                        help="directory of development-view reference masks")
    parser.add_argument("--out", type=Path, required=True, help="new directory for the results")
    parser.add_argument("--views", type=Path, help="prepared views directory (views.json, source_frames/)")
    parser.add_argument("--baseline-root", type=Path, help="TUM reconstruction holding runs/tum_office/reference32")
    parser.add_argument("--exclude-collection", action="append", default=[], metavar="PREFIX",
                        help="collections left out of the renders, by name prefix, e.g. REFERENCE_ONLY (repeatable)")
    parser.add_argument("--blender")
    args = parser.parse_args(argv)
    try:
        report = select(parse_candidates(args.candidate), args.object_id, args.reference, args.out,
                        args.views, args.baseline_root, args.blender, args.exclude_collection)
    except (RuntimeError, OSError, ValueError) as error:
        print(f"select_asset: {error}", file=sys.stderr)
        return 1
    for record in report["candidates"]:
        score = "not scored" if record["score"] is None else f"mean IoU {record['score']:.3f}"
        print(f"select_asset: {record['name']}: {score}"
              + (f" ({record['error']})" if "error" in record else ""))
    margin = "" if report["margin"] is None else f" by {report['margin']:.3f}"
    print(f"select_asset: selected {report['selected']}{margin} -> {report['selected_scene']}")
    print(f"select_asset: report -> {args.out / 'selection.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
