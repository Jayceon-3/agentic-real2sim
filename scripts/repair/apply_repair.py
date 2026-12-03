"""Apply a repair plan to a saved Blender scene and write a new candidate.

    blender -b SOURCE.blend --python scripts/repair/apply_repair.py -- \\
        --plan plan.json --out NEW_DIR

The plan is the output of policy.plan(): {"actions": [{"object_id", "type",
"applied", ...}]}. Each action edits one placement root (an object with an
`instance_id` property); its children follow.

- scale: `applied` is a per-axis factor along the root's own axes. The bottom
  centre of the object's world bounding box stays fixed.
- translate: `applied` is a world-frame offset in scene metres.

Objects resting on an edited object are carried with it: they keep their size
and are moved so that they stay at the same relative spot on its top. "Resting
on" means the bottom of one root is within --support-tolerance of the top of
the other and its bottom centre lies inside the other's footprint. Supports
that are not top surfaces (a chair seat, a shelf board, a wall mount) are not
detected, and structure such as the floor carries nothing.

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
SUPPORT_TOLERANCE_M = 0.02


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


def _related(a, b):
    """Whether one object is the other or sits below it in the parent hierarchy."""
    return a == b or a in b.children_recursive or b in a.children_recursive


def is_structure(root):
    return str(root.get("semantic_class", "")).startswith("structure")


def root_bounds(scene):
    """World bounds of every placement root that has geometry: {root: (min, max)}."""
    bounds = {}
    for matches in placement_roots(scene).values():
        for obj in matches:
            try:
                bounds[obj] = world_bbox(obj)
            except RepairError:
                pass  # a root without geometry neither carries nor is carried
    return bounds


def riders(carrier, bounds, tolerance):
    """Roots resting directly on top of `carrier`."""
    lo, hi = bounds[carrier]
    found = []
    for obj, obj_bounds in bounds.items():
        if _related(obj, carrier):
            continue
        foot = bottom_center(obj_bounds)
        on_top = abs(foot.z - hi.z) <= tolerance
        if on_top and lo.x <= foot.x <= hi.x and lo.y <= foot.y <= hi.y:
            found.append(obj)
    return found


def support_tree(root, scene, tolerance):
    """Roots resting on `root`, directly or through each other: {carrier: [carried]}."""
    bounds = root_bounds(scene)
    if is_structure(root) or root not in bounds:
        return {}
    tree, seen, queue = {}, {root}, [root]
    while queue:
        carrier = queue.pop(0)
        for obj in riders(carrier, bounds, tolerance):
            if obj not in seen:
                tree.setdefault(carrier, []).append(obj)
                seen.add(obj)
                queue.append(obj)
    return tree


def _carry(obj, carrier, offset, tree, entries):
    """Move `obj` and everything resting on it by `offset`."""
    before = snapshot(obj)
    obj.matrix_world = Matrix.Translation(offset) @ obj.matrix_world
    bpy.context.view_layer.update()
    entries.append({"object_id": obj["instance_id"], "role": "carried",
                    "carried_by": carrier["instance_id"], "offset": list(offset),
                    "before": before, "after": snapshot(obj)})
    for rider in tree.get(obj, []):
        _carry(rider, obj, offset, tree, entries)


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


def apply_action(action, root, scene, tolerance=SUPPORT_TOLERANCE_M):
    """Apply one action in place; return log entries for the root and what it carried."""
    before = snapshot(root)
    tree = support_tree(root, scene, tolerance)
    feet = {obj: bottom_center(world_bbox(obj)) for obj in tree.get(root, [])}
    old = root.matrix_world.copy()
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
    entries = [entry]
    change = root.matrix_world @ old.inverted()  # world-space map applied to the root
    for obj in tree.get(root, []):
        # Follow the point the object stands on; keep its own size and rotation.
        _carry(obj, root, change @ feet[obj] - feet[obj], tree, entries)
    return entries


def apply_plan(plan, scene, tolerance=SUPPORT_TOLERANCE_M):
    """Validate the whole plan, then apply it. Returns the per-object log entries."""
    resolved = validate(plan, scene)
    bpy.context.view_layer.update()
    return [entry for action, root in resolved
            for entry in apply_action(action, root, scene, tolerance)]


def run(plan_path, out_dir, tolerance=SUPPORT_TOLERANCE_M):
    source = Path(bpy.data.filepath)
    if not source.is_file():
        raise RepairError("open a saved .blend before running this script")
    out_dir = Path(out_dir).resolve()
    if out_dir.exists():
        raise RepairError(f"output already exists: {out_dir}")
    started = time.perf_counter()
    source_hash = sha256(source)
    plan = json.loads(Path(plan_path).read_text())
    entries = apply_plan(plan, bpy.context.scene, tolerance)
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
           "support_tolerance_m": tolerance,
           "elapsed_s": round(time.perf_counter() - started, 3),
           "objects": entries}
    (out_dir / "repair_log.json").write_text(json.dumps(log, indent=1) + "\n")
    return log


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--support-tolerance", type=float, default=SUPPORT_TOLERANCE_M,
                        help="max gap in metres for an object to count as resting on another")
    args = parser.parse_args(argv)
    try:
        log = run(args.plan, args.out, args.support_tolerance)
    except (RepairError, OSError, ValueError) as error:
        print(f"apply_repair: {error}", file=sys.stderr)
        return 1
    carried = sum(o["role"] == "carried" for o in log["objects"])
    print(f"apply_repair: {len(log['objects']) - carried} repaired, {carried} carried "
          f"-> {log['output']['path']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []))
