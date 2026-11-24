"""Apply a repair plan to a saved Blender scene and write a new candidate.

    blender -b SOURCE.blend --python scripts/repair/apply_repair.py -- \\
        --plan plan.json --out NEW_DIR

The plan is the output of policy.plan(): {"actions": [{"object_id", "type",
"applied", ...}]}. Each action edits one placement root (an object with an
`instance_id` property); its children follow.

- scale: `applied` is a per-axis factor along the root's own axes. The bottom
  centre of the object's world bounding box stays fixed.
- translate: `applied` is a world-frame offset in scene metres.

Writes NEW_DIR/room.blend and NEW_DIR/repair_log.json. The source file is never
modified and an existing NEW_DIR is never replaced. A plan with any invalid
action changes nothing. Exits non-zero on failure.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

import bpy
from mathutils import Matrix, Vector

ACTION_TYPES = ("scale", "translate")


class RepairError(Exception):
    pass


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def placement_roots(scene):
    """instance_id -> list of objects carrying it."""
    found = {}
    for obj in scene.objects:
        if obj.get("instance_id"):
            found.setdefault(obj["instance_id"], []).append(obj)
    return found


def world_bbox(root):
    """Axis-aligned world bounds of the meshes under a root: (min, max) Vectors."""
    points = [obj.matrix_world @ Vector(corner)
              for obj in (root, *root.children_recursive) if obj.type == "MESH"
              for corner in obj.bound_box]
    if not points:
        raise RepairError(f"{root.get('instance_id', root.name)!r} has no mesh geometry")
    return (Vector(min(p[i] for p in points) for i in range(3)),
            Vector(max(p[i] for p in points) for i in range(3)))


def bottom_center(bounds):
    lo, hi = bounds
    return Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))


def snapshot(root):
    lo, hi = world_bbox(root)
    return {"location": list(root.matrix_world.translation),
            "scale": list(root.matrix_world.to_scale()),
            "bbox_min": list(lo), "bbox_max": list(hi), "size": list(hi - lo)}


def validate(plan, scene):
    """Resolve every action to its root, or raise RepairError listing all problems."""
    actions = plan.get("actions") if isinstance(plan, dict) else None
    if not isinstance(actions, list):
        raise RepairError('plan must be an object with an "actions" list')
    roots, problems, resolved = placement_roots(scene), [], []
    for n, action in enumerate(actions):
        where = f"actions[{n}]"
        if not isinstance(action, dict):
            problems.append(f"{where}: not an object")
            continue
        oid, kind, applied = action.get("object_id"), action.get("type"), action.get("applied")
        matches = roots.get(oid, [])
        if len(matches) != 1:
            problems.append(f"{where}: {len(matches)} objects have instance_id {oid!r}")
        if kind not in ACTION_TYPES:
            problems.append(f"{where}: unknown type {kind!r}")
        ok = (isinstance(applied, list) and len(applied) == 3
              and all(isinstance(c, (int, float)) and not isinstance(c, bool) for c in applied))
        if not ok:
            problems.append(f"{where}: applied must be three numbers")
        elif kind == "scale" and min(applied) <= 0:
            problems.append(f"{where}: scale factors must be positive")
        if len(matches) == 1:
            resolved.append((action, matches[0]))
    if problems:
        raise RepairError("invalid plan:\n  " + "\n  ".join(problems))
    return resolved


def scale_matrix(root, factor, pivot):
    """World matrix after scaling a root along its own axes with `pivot` held fixed."""
    world = root.matrix_world
    scaled = world @ Matrix.Diagonal((*factor, 1.0))
    held = world.inverted() @ pivot  # the root-space point that sits at the pivot
    return Matrix.Translation(pivot - scaled @ held) @ scaled


def apply_action(action, root):
    """Apply one action in place and return its log entry."""
    before = snapshot(root)
    entry = {"object_id": action["object_id"], "role": "target",
             "action": {k: action[k] for k in ("type", "mode", "diagnosis", "applied") if k in action}}
    if action["type"] == "scale":
        pivot = bottom_center(world_bbox(root))
        root.matrix_world = scale_matrix(root, action["applied"], pivot)
        entry["pivot"] = list(pivot)
    else:
        root.matrix_world = Matrix.Translation(Vector(action["applied"])) @ root.matrix_world
    bpy.context.view_layer.update()
    entry.update(before=before, after=snapshot(root))
    return entry


def apply_plan(plan, scene):
    """Validate the whole plan, then apply it. Returns the per-object log entries."""
    resolved = validate(plan, scene)
    bpy.context.view_layer.update()
    return [apply_action(action, root) for action, root in resolved]


def run(plan_path, out_dir):
    source = Path(bpy.data.filepath)
    if not source.is_file():
        raise RepairError("open a saved .blend before running this script")
    out_dir = Path(out_dir).resolve()
    if out_dir.exists():
        raise RepairError(f"output already exists: {out_dir}")
    started = time.perf_counter()
    source_hash = sha256(source)
    plan = json.loads(Path(plan_path).read_text())
    entries = apply_plan(plan, bpy.context.scene)
    out_dir.mkdir(parents=True)
    scene_path = out_dir / "room.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(scene_path), copy=True)
    if sha256(source) != source_hash:
        raise RepairError(f"source changed during the run: {source}")
    log = {"schema_version": 1,
           "source": {"path": str(source), "sha256": source_hash},
           "output": {"path": str(scene_path), "sha256": sha256(scene_path)},
           "plan": str(Path(plan_path).resolve()),
           "blender": bpy.app.version_string,
           "elapsed_s": round(time.perf_counter() - started, 3),
           "objects": entries}
    (out_dir / "repair_log.json").write_text(json.dumps(log, indent=1) + "\n")
    return log


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        log = run(args.plan, args.out)
    except (RepairError, OSError, ValueError) as error:
        print(f"apply_repair: {error}", file=sys.stderr)
        return 1
    print(f"apply_repair: {len(log['objects'])} object(s) changed -> {log['output']['path']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []))
