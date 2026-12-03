"""Export the placement boxes of a saved Blender scene as JSON.

    blender -b SCENE.blend --python scripts/repair/scene_boxes.py -- --out boxes.json

For every placement root (an object with an `instance_id` property) that has
mesh geometry, records its world bounding box, the bottom centre of that box
(`foot`), its size along the root's own axes (`local_size`) and the object it
rests on, if any (`rests_on`, same rule as apply_repair). The scene is not
modified. An existing output file is never replaced. Exits non-zero on failure.
"""
import argparse
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from apply_repair import (  # noqa: E402
    SUPPORT_TOLERANCE_M, RepairError, bottom_center, is_structure, placement_roots, riders,
    root_bounds, sha256)


def local_size(root):
    """Extent of a root's meshes along the root's own (rotated) axes, in scene metres."""
    to_root_axes = root.matrix_world.to_quaternion().inverted()
    points = [to_root_axes @ (obj.matrix_world @ Vector(corner))
              for obj in (root, *root.children_recursive) if obj.type == "MESH"
              for corner in obj.bound_box]
    return [max(p[i] for p in points) - min(p[i] for p in points) for i in range(3)]


def export(scene, tolerance=SUPPORT_TOLERANCE_M):
    """{instance_id: box record} for the placement roots of a scene."""
    duplicates = sorted(oid for oid, matches in placement_roots(scene).items() if len(matches) > 1)
    if duplicates:
        raise RepairError(f"duplicate instance_id: {', '.join(duplicates)}")
    bounds = root_bounds(scene)
    rests_on = {}
    for carrier in bounds:
        if not is_structure(carrier):
            for obj in riders(carrier, bounds, tolerance):
                rests_on.setdefault(obj, carrier["instance_id"])
    boxes = {}
    for root, (lo, hi) in bounds.items():
        boxes[root["instance_id"]] = {
            "bbox_min": list(lo), "bbox_max": list(hi),
            "foot": list(bottom_center((lo, hi))),
            "local_size": local_size(root),
            "rests_on": rests_on.get(root),
            "semantic_class": root.get("semantic_class"),
        }
    return dict(sorted(boxes.items()))


def run(out_path, tolerance=SUPPORT_TOLERANCE_M):
    source = Path(bpy.data.filepath)
    if not source.is_file():
        raise RepairError("open a saved .blend before running this script")
    out_path = Path(out_path).resolve()
    if out_path.exists():
        raise RepairError(f"output already exists: {out_path}")
    bpy.context.view_layer.update()
    document = {"schema_version": 1, "scene": str(source), "sha256": sha256(source),
                "support_tolerance_m": tolerance,
                "objects": export(bpy.context.scene, tolerance)}
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(document, indent=1) + "\n")
    return document


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--support-tolerance", type=float, default=SUPPORT_TOLERANCE_M)
    args = parser.parse_args(argv)
    try:
        document = run(args.out, args.support_tolerance)
    except (RepairError, OSError, ValueError) as error:
        print(f"scene_boxes: {error}", file=sys.stderr)
        return 1
    print(f"scene_boxes: {len(document['objects'])} object(s) -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []))
