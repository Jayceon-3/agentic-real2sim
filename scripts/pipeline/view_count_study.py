"""How many views does silhouette repair need? Held-out IoU against the number of fitting views.

    python scripts/pipeline/view_count_study.py --prepared PREPARED_DIR \\
        --scene ROOM.blend --out NEW_DIR [--jobs 8]

PREPARED_DIR comes from office48_views.py. For every object in its manifest, all
annotated views (generation, alignment and evaluation masks) are split into
folds: each fold holds out TEST views (default 2) and every view is held out
exactly once. The other views are put in a random, seeded order, and
repair_object.py is run on ROOM.blend with the first k of them as reference
masks, for k = 1 .. all remaining. Each result is scored on the fold's
held-out views, which that repair never saw. Because the fitting sets are
nested and the test views fixed within a fold, changes along k come from the
added views.

ROOM.blend should hold the objects as first placed (for Office48, the agent's
furnished room, not a room aligned by Task 1's optimizer). It is not modified.
NEW_DIR receives:

    results.json   every run (fit views, fit and held-out IoU before and
                   after, kept corrections) and a summary per k
    OBJECT/foldN/  the mask folders and all repair and evaluation runs

This analysis uses the main comparison's evaluation views for fitting in some
folds. Its numbers are a separate study and must not be mixed with that table.
Needs numpy, Pillow, jsonschema and Blender (--blender or BLENDER_BIN).
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import random
import shutil
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "repair"))
import compare_policies  # noqa: E402
import policy  # noqa: E402
import silhouette_verifier  # noqa: E402

ROLE_FOLDERS = ("generation", "dev", "eval")


def make_folds(frames, test_size=2, seed=0, name=""):
    """[(test_frames, fit_order), ...]: every frame is held out once; fit_order is shuffled."""
    frames = sorted(frames)
    if test_size < 1 or len(frames) <= test_size:
        raise ValueError(f"{name or 'object'}: {len(frames)} views cannot hold out {test_size}")
    order = frames[:]
    random.Random(f"{seed}:{name}").shuffle(order)
    folds = []
    for start in range(0, len(order), test_size):
        test = order[start:start + test_size]
        folds.append((sorted(test), [frame for frame in order if frame not in test]))
    return folds


def object_masks(prepared, name):
    """frame -> (mask path, ignore path or None) over every annotated view of an object."""
    found = {}
    for role in ROLE_FOLDERS:
        folder = Path(prepared) / "masks" / name / role
        for frame in silhouette_verifier.mask_frames(folder) if folder.is_dir() else []:
            if frame in found:
                raise ValueError(f"{name}: frame {frame} has more than one mask")
            ignore = folder / silhouette_verifier.IGNORE_DIR / silhouette_verifier.mask_name(frame)
            found[frame] = (folder / silhouette_verifier.mask_name(frame),
                            ignore if ignore.is_file() else None)
    return found


def mask_folder(folder, masks, frames):
    """A reference folder holding the masks (and ignore regions) of `frames`."""
    folder.mkdir(parents=True)
    for frame in frames:
        mask, ignore = masks[frame]
        shutil.copyfile(mask, folder / mask.name)
        if ignore:
            (folder / silhouette_verifier.IGNORE_DIR).mkdir(exist_ok=True)
            shutil.copyfile(ignore, folder / silhouette_verifier.IGNORE_DIR / ignore.name)
    return folder


def run_fold(scene, obj, masks, test, fit_order, out, ops):
    """Repairs with 1..len(fit_order) fitting views, each scored on the `test` views."""
    object_id = obj["object_id"]
    test_dir = mask_folder(out / "test", masks, test)
    before = ops.evaluate(scene, object_id, test_dir, out / "evaluate-k0")
    runs = []
    for k in range(1, len(fit_order) + 1):
        fit = fit_order[:k]
        report = ops.repair(scene, object_id, mask_folder(out / f"fit-k{k}", masks, fit),
                            out / f"repair-k{k}")
        after = (ops.evaluate(report["repaired_scene"], object_id, test_dir, out / f"evaluate-k{k}")
                 if report["improved"] else before)
        runs.append({"object": obj["name"], "test_views": test, "fit_views": fit, "k": k,
                     "fit_iou_before": report["score_before"], "fit_iou_after": report["score_after"],
                     "improved": report["improved"], "corrections": report["corrections"],
                     "verifications": report["verifications"],
                     "test_iou_before": before["iou"], "test_iou_after": after["iou"]})
    return runs


def summarize(runs):
    """Per number of fitting views: mean held-out and fitting IoU change, and how often it helped."""
    summary = []
    for k in sorted({run["k"] for run in runs}):
        scored = [run for run in runs if run["k"] == k
                  and run["test_iou_before"] is not None and run["test_iou_after"] is not None]
        if not scored:
            continue
        gains = [run["test_iou_after"] - run["test_iou_before"] for run in scored]
        summary.append({
            "k": k, "runs": len(scored),
            "mean_test_iou_before": sum(r["test_iou_before"] for r in scored) / len(scored),
            "mean_test_iou_after": sum(r["test_iou_after"] for r in scored) / len(scored),
            "mean_test_gain": sum(gains) / len(gains),
            "mean_fit_gain": sum(r["fit_iou_after"] - r["fit_iou_before"] for r in scored) / len(scored),
            "test_better": sum(g > 0 for g in gains), "test_worse": sum(g < 0 for g in gains),
            "test_unchanged": sum(g == 0 for g in gains)})
    return summary


def run(prepared, scene, out, ops=None, blender=None, test_size=2, seed=0, jobs=1,
        max_verifications=policy.StopRule().max_verifications, objects=None):
    prepared, scene, out = Path(prepared).resolve(), Path(scene).resolve(), Path(out).resolve()
    manifest = compare_policies.load_manifest(prepared / "manifest.json")
    if not scene.is_file():
        raise ValueError(f"no scene at {scene}")
    if out.exists():
        raise ValueError(f"output already exists: {out}")
    chosen = [o for o in manifest["objects"] if not objects or o["name"] in objects]
    if not chosen:
        raise ValueError(f"no manifest object among {objects}")
    if ops is None:
        ops = compare_policies.BlenderOps(manifest["views"], blender, manifest["exclude_collections"],
                                          max_verifications)
    tasks = []
    for obj in chosen:
        masks = object_masks(prepared, obj["name"])
        for index, (test, fit_order) in enumerate(make_folds(masks, test_size, seed, obj["name"])):
            tasks.append((str(scene), obj, masks, test, fit_order, out / obj["name"] / f"fold{index}", ops))
    out.mkdir(parents=True)
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:  # the work is in Blender subprocesses
        runs = [run for fold in pool.map(lambda task: run_fold(*task), tasks) for run in fold]
    results = {"schema_version": 1, "prepared": str(prepared), "scene": str(scene),
               "test_size": test_size, "seed": seed, "max_verifications": max_verifications,
               "score": "equal-view mean silhouette IoU",
               "summary": summarize(runs),
               "by_object": {o["name"]: summarize([r for r in runs if r["object"] == o["name"]])
                             for o in chosen},
               "runs": runs}
    (out / "results.json").write_text(json.dumps(results, indent=1) + "\n")
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--prepared", type=Path, required=True, help="output of office48_views.py")
    parser.add_argument("--scene", type=Path, required=True, help="room holding the objects as first placed")
    parser.add_argument("--out", type=Path, required=True, help="new directory for the results")
    parser.add_argument("--test-size", type=int, default=2, help="held-out views per fold (default 2)")
    parser.add_argument("--seed", type=int, default=0, help="seed of the view order (default 0)")
    parser.add_argument("--jobs", type=int, default=1, help="folds run in parallel (default 1)")
    parser.add_argument("--object", action="append", help="only this manifest object (repeatable)")
    parser.add_argument("--max-verifications", type=int, default=policy.StopRule().max_verifications,
                        help="repair budget per run")
    parser.add_argument("--blender")
    args = parser.parse_args(argv)
    try:
        results = run(args.prepared, args.scene, args.out, blender=args.blender,
                      test_size=args.test_size, seed=args.seed, jobs=args.jobs,
                      max_verifications=args.max_verifications, objects=args.object)
    except (RuntimeError, OSError, ValueError) as error:
        print(f"view_count_study: {error}", file=sys.stderr)
        return 1
    print("view_count_study: fitting views -> held-out IoU before, after, gain "
          "(runs better / worse / unchanged); fitting-view gain")
    for row in results["summary"]:
        print(f"view_count_study: k={row['k']}: {row['mean_test_iou_before']:.3f} -> "
              f"{row['mean_test_iou_after']:.3f} ({row['mean_test_gain']:+.3f}; "
              f"{row['test_better']} / {row['test_worse']} / {row['test_unchanged']} of {row['runs']}); "
              f"fit {row['mean_fit_gain']:+.3f}")
    print(f"view_count_study: results -> {args.out / 'results.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
