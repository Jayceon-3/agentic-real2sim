"""Whole-room comparison: what each part of the system adds, scored on held-out views.

    python scripts/pipeline/compare_rooms.py --manifest MANIFEST.json \\
        --base ROOM.blend --out NEW_DIR

ROOM.blend is the room as the reconstruction agent first built it, holding every
object of the manifest (the manifest of compare_policies.py: per object a
procedural and a SAM 3D candidate room, development and evaluation masks).
Rooms are built from it and every object is scored in each, so objects occlude
each other as they do in the final scene. Three rooms make the report table:

    base     ROOM.blend as it is
    sam3d    ROOM.blend with every object replaced by its SAM 3D candidate
    select   ROOM.blend with every object replaced by the candidate
             select_asset.py picks

Two more show what repair_object.py does to a room, object by object:

    base_repair     the base room after repair
    select_repair   the selected room after repair

Selection and repair see the development masks only; scores are on the
evaluation masks. Besides each object's equal-view mean IoU, a room gets one
pooled IoU: intersection pixels over union pixels, summed over every object and
evaluation view, so large objects count more. Repair handles the objects in manifest order, each in the
room left by the previous one, and keeps a change only if the development
score rose. NEW_DIR receives:

    results.json     per room: scene file, held-out and development IoU per
                     object, and the selection and repair summaries
    table_rows.tex   the three rows of the report's table: one column per object,
                     their mean, and the room's pooled IoU
    select/, rooms/, repair-*/, evaluate/   all intermediate runs

No input scene is modified.
Needs numpy, Pillow, jsonschema and Blender (--blender or BLENDER_BIN).
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "repair"))
import compare_policies  # noqa: E402
from compare_policies import CANDIDATES, mean  # noqa: E402
import policy  # noqa: E402
import repair_object  # noqa: E402
import silhouette_verifier  # noqa: E402

# key, label, uses (SAM 3D candidates, selection)
TABLE = (
    ("base", "AHa-3D room", (False, False)),
    ("sam3d", "+ SAM 3D candidates", (True, False)),
    ("select", "+ verifier selection (full)", (True, True)),
)
REPAIRED = (("base_repair", "base", "AHa-3D room + repair"),
            ("select_repair", "select", "full + repair"))


class RoomOps(compare_policies.BlenderOps):
    """The comparison's Blender operations, plus merging objects into a room."""

    def merge(self, base, takes, out):
        """`base` with each (object_id, source scene) of `takes` copied in; returns the room."""
        command = [silhouette_verifier.find_blender(self.blender), "-b", str(base),
                   "--python", str(HERE / "merge_objects.py"), "--"]
        for object_id, source in takes:
            command += ["--take", f"{object_id}={source}"]
        done = subprocess.run(command + ["--out", str(out)], capture_output=True, text=True)
        room = Path(out) / "room.blend"
        if done.returncode or not room.is_file():
            raise RuntimeError((done.stderr or done.stdout).strip()[-800:] or "merge_objects failed")
        return str(room)


def repair_room(room, objects, out, ops):
    """Repair each object in turn; returns the final room and one summary per object."""
    summaries = []
    for obj in objects:
        report = ops.repair(room, obj["object_id"], obj["dev_masks"], out / obj["name"])
        summaries.append({"object": obj["name"], "improved": report["improved"],
                          "dev_iou_before": report["score_before"], "dev_iou_after": report["score_after"],
                          "corrections": report["corrections"], "verifications": report["verifications"]})
        if report["improved"]:
            room = report["repaired_scene"]
    return str(room), summaries


def score_room(room, objects, out, ops):
    """Held-out and development IoU of every object in `room`."""
    scores = {}
    for obj in objects:
        scores[obj["name"]] = {
            role: ops.evaluate(room, obj["object_id"], obj[f"{role}_masks"], out / obj["name"] / role)
            for role in ("eval", "dev")}
    return scores


def pooled_iou(scores):
    """Intersection over union with pixels summed over all objects' evaluation views."""
    if any(s["eval"].get("union_px") is None for s in scores.values()):
        return None
    union = sum(s["eval"]["union_px"] for s in scores.values())
    return sum(s["eval"]["intersection_px"] for s in scores.values()) / union if union else None


def table_rows(results):
    """LaTeX rows for the report table: one column per object, their mean, the room's pooled IoU."""
    def cell(value):
        return "--" if value is None else f"{value:.3f}"
    names = results["objects"]
    lines = [f"% Held-out IoU columns: {', '.join(names)}, mean, room (pooled). Generated by compare_rooms.py."]
    for number, (key, label, flags) in enumerate(TABLE, 1):
        checks = " & ".join(r"\checkmark" if flag else "" for flag in flags)
        room = results["rooms"][key]
        cells = " & ".join(cell(v) for v in [*(room["objects"][n]["eval"]["iou"] for n in names),
                                             room["mean_eval_iou"], room["room_eval_iou"]])
        lines.append(f"{number} & {label} & {checks} & {cells} \\\\")
    return "\n".join(lines) + "\n"


def run(manifest_path, base, out, ops=None, blender=None,
        max_verifications=policy.StopRule().max_verifications):
    manifest = compare_policies.load_manifest(manifest_path)
    base, out = Path(base).resolve(), Path(out).resolve()
    if not base.is_file():
        raise ValueError(f"no base room at {base}")
    if out.exists():
        raise ValueError(f"output already exists: {out}")
    objects = manifest["objects"]
    if ops is None:
        frames = sorted({f for o in objects for f in o["dev_frames"] + o["eval_frames"]})
        repair_object.check_views(manifest["views"], frames)
        ops = RoomOps(manifest["views"], blender, manifest["exclude_collections"], max_verifications)
    out.mkdir(parents=True)

    selections = {}
    for obj in objects:
        selection = ops.select([(name, obj["candidates"][name]) for name in CANDIDATES],
                               obj["object_id"], obj["dev_masks"], out / "select" / obj["name"])
        selections[obj["name"]] = {"selected": selection["selected"], "margin": selection["margin"],
                                   "dev_iou": {c["name"]: c["score"] for c in selection["candidates"]}}

    rooms = {"base": {"scene": str(base)}}
    rooms["sam3d"] = {"scene": ops.merge(
        base, [(o["object_id"], o["candidates"]["sam3d"]) for o in objects], out / "rooms" / "sam3d")}
    rooms["select"] = {"scene": ops.merge(
        base, [(o["object_id"], o["candidates"][selections[o["name"]]["selected"]]) for o in objects],
        out / "rooms" / "selected")}
    for key, source, _ in REPAIRED:
        scene, repairs = repair_room(rooms[source]["scene"], objects, out / f"repair-{source}", ops)
        rooms[key] = {"scene": scene, "repairs": repairs}
    for key, room in rooms.items():
        room["objects"] = score_room(room["scene"], objects, out / "evaluate" / key, ops)
        for role in ("eval", "dev"):
            room[f"mean_{role}_iou"] = mean([s[role]["iou"] for s in room["objects"].values()])
        room["room_eval_iou"] = pooled_iou(room["objects"])

    results = {
        "schema_version": 1,
        "manifest": str(Path(manifest_path).resolve()), "base": str(base),
        "score": "equal-view mean silhouette IoU per object, all objects in one room",
        "conditions": [{"key": key, "label": label, "sam3d": flags[0], "select": flags[1]}
                       for key, label, flags in TABLE],
        "objects": [o["name"] for o in objects],
        "frames": {o["name"]: {"dev": o["dev_frames"], "eval": o["eval_frames"]} for o in objects},
        "selections": selections,
        "rooms": rooms,
    }
    (out / "results.json").write_text(json.dumps(results, indent=1) + "\n")
    (out / "table_rows.tex").write_text(table_rows(results))
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--base", type=Path, required=True, help="the room as first built")
    parser.add_argument("--out", type=Path, required=True, help="new directory for the results")
    parser.add_argument("--max-verifications", type=int, default=policy.StopRule().max_verifications,
                        help="repair budget per object")
    parser.add_argument("--blender")
    args = parser.parse_args(argv)
    try:
        results = run(args.manifest, args.base, args.out, blender=args.blender,
                      max_verifications=args.max_verifications)
    except (RuntimeError, OSError, ValueError, KeyError) as error:
        print(f"compare_rooms: {error!r}" if isinstance(error, KeyError)
              else f"compare_rooms: {error}", file=sys.stderr)
        return 1
    names = results["objects"]
    print("compare_rooms: held-out IoU  " + "  ".join(f"{n:>10}" for n in [*names, "mean", "room"]))
    for key, label in [(k, l) for k, l, _ in TABLE] + [(k, l) for k, _, l in REPAIRED]:
        room = results["rooms"][key]
        cells = "  ".join(f"{'--' if v is None else format(v, '.3f'):>10}" for v in
                          [*(room["objects"][n]["eval"]["iou"] for n in names), room["mean_eval_iou"],
                           room["room_eval_iou"]])
        print(f"compare_rooms: {label:<32}{cells}")
    for name in names:
        print(f"compare_rooms: {name}: selected {results['selections'][name]['selected']}")
    for key, _, _ in REPAIRED:
        kept = [r["object"] for r in results["rooms"][key]["repairs"] if r["improved"]]
        print(f"compare_rooms: {key}: repair kept changes on {', '.join(kept) or 'no object'}")
    print(f"compare_rooms: results -> {args.out / 'results.json'}, {args.out / 'table_rows.tex'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
