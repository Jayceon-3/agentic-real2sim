"""Main comparison: five ways to decide an object, scored on held-out views.

    python scripts/pipeline/compare_policies.py --manifest MANIFEST.json --out NEW_DIR

For every object in the manifest, two candidate scenes exist: the room with the
procedural asset and the room with the SAM 3D Objects asset. Five conditions
turn them into a final scene:

    procedural          the procedural candidate as it is
    sam3d               the SAM 3D candidate as it is
    select              the candidate select_asset.py picks
    procedural_repair   the procedural candidate after repair_object.py
    select_repair       the selected candidate after repair_object.py

Selection and repair see the development masks only. Every final scene is then
scored on the evaluation masks, which nothing before has used; the two frame
sets must not overlap. NEW_DIR receives:

    results.json     per object and condition: final scene, evaluation IoU per
                     view and mean, plus the selection and repair summaries
    table_rows.tex   the five rows of the report's table, one column per object
    OBJECT/          all intermediate runs (evaluate-*, select, repair-*)

Manifest (paths relative to the manifest file):

    {"views": "views",
     "exclude_collections": ["REFERENCE_ONLY"],
     "objects": [
       {"name": "chair", "object_id": "chair_front_guest",
        "candidates": {"procedural": "A/chair/room.blend", "sam3d": "B/chair/room.blend"},
        "dev_masks": "masks/chair/dev", "eval_masks": "masks/chair/eval"}]}

`views` is a prepared views directory (views.json, source_frames/, cameras)
covering every development and evaluation frame. Mask directories hold one
binary PNG per source frame (000045.png). No input scene is modified.
Needs numpy, Pillow, jsonschema and Blender (--blender or BLENDER_BIN).
"""
import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "repair"))
import policy  # noqa: E402
import repair_object  # noqa: E402
import select_asset  # noqa: E402
import silhouette_verifier  # noqa: E402

CANDIDATES = ("procedural", "sam3d")  # listed order: procedural wins a selection tie
# key, label in the report table, uses (select, verify, repair)
CONDITIONS = (
    ("procedural", "Procedural only (AHa-3D)", (False, False, False)),
    ("sam3d", "SAM 3D only", (False, False, False)),
    ("select", "Verifier-guided selection", (True, True, False)),
    ("procedural_repair", "Procedural + repair", (False, True, True)),
    ("select_repair", "Selection + repair (full)", (True, True, True)),
)


class BlenderOps:
    """The three operations of the comparison, run through Blender."""

    def __init__(self, views, blender=None, exclude_collections=(),
                 max_verifications=policy.StopRule().max_verifications):
        self.views, self.blender = views, blender
        self.exclude_collections = tuple(exclude_collections)
        self.max_verifications = max_verifications

    def evaluate(self, scene, object_id, masks, out):
        """Mean and per-view IoU of `scene` on `masks`; score None if it cannot be scored."""
        verifier = silhouette_verifier.SilhouetteVerifier(
            silhouette_verifier.find_blender(self.blender), out / "prepared", masks,
            object_id=object_id, views=self.views, exclude_collections=self.exclude_collections)
        try:
            record = verifier.verify(scene, out)["objects"][0]
        except RuntimeError as error:
            return {"iou": None, "error": str(error).strip().splitlines()[-1]}
        if record["status"] == "unknown":
            return {"iou": None, "error": "no view with a valid reference and rendered mask"}
        def per_view(name):
            prefix = f"{name}_f"
            return {key[len(prefix):]: value for key, value in record["metrics"].items()
                    if key.startswith(prefix)}
        union = per_view("union_px")
        return {"iou": record["score"], "view_iou": per_view("iou"),
                "intersection_px": int(sum(per_view("intersection_px").values())),
                "union_px": int(sum(union.values()))}

    def select(self, candidates, object_id, masks, out):
        return select_asset.select(candidates, object_id, masks, out, views=self.views,
                                   blender=self.blender, exclude_collections=self.exclude_collections)

    def repair(self, scene, object_id, masks, out):
        return repair_object.run(scene, object_id, masks, out, blender=self.blender,
                                 max_verifications=self.max_verifications, views=self.views,
                                 exclude_collections=self.exclude_collections)


def load_manifest(path):
    """Read and check a manifest; returns it with absolute paths."""
    path = Path(path).resolve()
    manifest = json.loads(path.read_text())
    base = path.parent
    manifest["views"] = str((base / manifest["views"]).resolve())
    manifest.setdefault("exclude_collections", [])
    names = [o["name"] for o in manifest["objects"]]
    if not names or len(set(names)) != len(names):
        raise ValueError("manifest objects need unique names")
    for obj in manifest["objects"]:
        if set(obj["candidates"]) != set(CANDIDATES):
            raise ValueError(f"{obj['name']}: candidates must be exactly {list(CANDIDATES)}")
        obj["candidates"] = {name: str((base / obj["candidates"][name]).resolve()) for name in CANDIDATES}
        for name, scene in obj["candidates"].items():
            if not Path(scene).is_file():
                raise ValueError(f"{obj['name']}: no {name} scene at {scene}")
        frames = {}
        for role in ("dev_masks", "eval_masks"):
            obj[role] = str((base / obj[role]).resolve())
            frames[role] = set(silhouette_verifier.mask_frames(obj[role]))
            if not frames[role]:
                raise ValueError(f"{obj['name']}: no masks (NNNNNN.png) in {obj[role]}")
        shared = sorted(frames["dev_masks"] & frames["eval_masks"])
        if shared:
            raise ValueError(f"{obj['name']}: frames {shared} are both development and evaluation views")
        obj["dev_frames"], obj["eval_frames"] = sorted(frames["dev_masks"]), sorted(frames["eval_masks"])
    return manifest


def compare_object(obj, out, ops):
    """The five conditions for one object. Each distinct final scene is evaluated once."""
    object_id, dev, held_out = obj["object_id"], obj["dev_masks"], obj["eval_masks"]
    evaluations = {}

    def evaluate(scene):
        if scene not in evaluations:
            evaluations[scene] = ops.evaluate(scene, object_id, held_out,
                                              out / f"evaluate-{len(evaluations):02d}")
        return evaluations[scene]

    repairs = {}

    def repaired(name):
        """Final scene of candidate `name` after repair, and the repair summary."""
        if name not in repairs:
            report = ops.repair(obj["candidates"][name], object_id, dev, out / f"repair-{name}")
            repairs[name] = (
                report["repaired_scene"] if report["improved"] else obj["candidates"][name],
                {"candidate": name, "improved": report["improved"],
                 "dev_iou_before": report["score_before"], "dev_iou_after": report["score_after"],
                 "corrections": report["corrections"], "verifications": report["verifications"]})
        return repairs[name]

    selection = ops.select([(name, obj["candidates"][name]) for name in CANDIDATES],
                           object_id, dev, out / "select")
    chosen = selection["selected"]
    summary = {"selected": chosen, "margin": selection["margin"],
               "dev_iou": {c["name"]: c["score"] for c in selection["candidates"]}}

    conditions = {}
    for name in CANDIDATES:
        conditions[name] = {"scene": obj["candidates"][name]}
    conditions["select"] = {"scene": obj["candidates"][chosen], "selection": summary}
    scene, repair = repaired("procedural")
    conditions["procedural_repair"] = {"scene": scene, "repair": repair}
    scene, repair = repaired(chosen)
    conditions["select_repair"] = {"scene": scene, "selection": summary, "repair": repair}
    for condition in conditions.values():
        condition["eval"] = evaluate(condition["scene"])
    return conditions


def mean(values):
    """Mean of the values, or None if any is missing."""
    return None if any(v is None for v in values) or not values else sum(values) / len(values)


def table_rows(results):
    """LaTeX rows for the report table: one column per object, then the mean."""
    def cell(value):
        return "--" if value is None else f"{value:.3f}"
    names = [o["name"] for o in results["objects"]]
    lines = [f"% Held-out IoU columns: {', '.join(names)}, mean. Generated by compare_policies.py."]
    for number, (key, label, flags) in enumerate(CONDITIONS, 1):
        checks = " & ".join(r"\checkmark" if flag else "" for flag in flags)
        scores = [o["conditions"][key]["eval"]["iou"] for o in results["objects"]]
        cells = " & ".join(cell(v) for v in [*scores, results["mean_iou"][key]])
        lines.append(f"{number} & {label} & {checks} & {cells} \\\\")
    return "\n".join(lines) + "\n"


def run(manifest_path, out, ops=None, blender=None,
        max_verifications=policy.StopRule().max_verifications):
    manifest = load_manifest(manifest_path)
    out = Path(out).resolve()
    if out.exists():
        raise ValueError(f"output already exists: {out}")
    if ops is None:
        frames = sorted({f for o in manifest["objects"] for f in o["dev_frames"] + o["eval_frames"]})
        repair_object.check_views(manifest["views"], frames)
        ops = BlenderOps(manifest["views"], blender, manifest["exclude_collections"], max_verifications)
    out.mkdir(parents=True)
    objects = []
    for obj in manifest["objects"]:
        conditions = compare_object(obj, out / obj["name"], ops)
        objects.append({"name": obj["name"], "object_id": obj["object_id"],
                        "dev_frames": obj["dev_frames"], "eval_frames": obj["eval_frames"],
                        "conditions": conditions})
    results = {
        "schema_version": 1,
        "manifest": str(Path(manifest_path).resolve()),
        "score": "equal-view mean silhouette IoU on evaluation views",
        "conditions": [{"key": key, "label": label, "select": flags[0], "verify": flags[1],
                        "repair": flags[2]} for key, label, flags in CONDITIONS],
        "objects": objects,
        "mean_iou": {key: mean([o["conditions"][key]["eval"]["iou"] for o in objects])
                     for key, _, _ in CONDITIONS},
    }
    (out / "results.json").write_text(json.dumps(results, indent=1) + "\n")
    (out / "table_rows.tex").write_text(table_rows(results))
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="new directory for the results")
    parser.add_argument("--max-verifications", type=int, default=policy.StopRule().max_verifications,
                        help="repair budget per object")
    parser.add_argument("--blender")
    args = parser.parse_args(argv)
    try:
        results = run(args.manifest, args.out, blender=args.blender,
                      max_verifications=args.max_verifications)
    except (RuntimeError, OSError, ValueError, KeyError) as error:
        print(f"compare_policies: {error!r}" if isinstance(error, KeyError)
              else f"compare_policies: {error}", file=sys.stderr)
        return 1
    names = [o["name"] for o in results["objects"]]
    print("compare_policies: held-out IoU  " + "  ".join(f"{n:>10}" for n in [*names, "mean"]))
    for key, label, _ in CONDITIONS:
        scores = [o["conditions"][key]["eval"]["iou"] for o in results["objects"]]
        cells = "  ".join(f"{'--' if v is None else format(v, '.3f'):>10}"
                          for v in [*scores, results["mean_iou"][key]])
        print(f"compare_policies: {label:<28}{cells}")
    for obj in results["objects"]:
        selection = obj["conditions"]["select"]["selection"]
        print(f"compare_policies: {obj['name']}: selected {selection['selected']}")
    print(f"compare_policies: results -> {args.out / 'results.json'}, {args.out / 'table_rows.tex'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
