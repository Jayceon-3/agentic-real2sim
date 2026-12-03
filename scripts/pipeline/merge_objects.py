"""Collect objects from several saved rooms into one room.

    blender -b BASE.blend --python scripts/pipeline/merge_objects.py -- \\
        --take chair_front_guest=chair/repaired.blend \\
        --take desk_front_1=desk/repaired.blend --out NEW_DIR

Selection and repair work on one object at a time, each in its own copy of the
room. This puts the chosen versions together: for every --take ID=SOURCE.blend
the object whose `instance_id` is ID is copied from SOURCE, with its child
parts, materials and world placement, into BASE, where it replaces the object
with the same ID (or is added if BASE has none). NEW_DIR receives:

    room.blend       BASE with the taken objects
    merge_log.json   what was taken from where, and each object's world box

No input file is modified, and nothing else in BASE changes: an object that
rested on a replaced one stays where BASE had it. Exits non-zero on failure.
"""
import argparse
import json
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "repair"))
from apply_repair import RepairError, placement_roots, sha256, world_bbox  # noqa: E402


class MergeError(Exception):
    pass


def hierarchy(root):
    return [root, *root.children_recursive]


def saved_world(obj):
    """World matrix from the saved local transforms up the parent chain.

    `matrix_world` of an object that was just loaded is not evaluated yet, so it
    cannot be read. Constraints and bone parents are not followed.
    """
    local = obj.matrix_parent_inverse @ obj.matrix_basis
    return saved_world(obj.parent) @ local if obj.parent else obj.matrix_basis.copy()


def take(scene, object_id, source):
    """Replace (or add) the object `object_id` of `scene` with the one saved in `source`."""
    existing = placement_roots(scene).get(object_id, [])
    if len(existing) > 1:
        raise MergeError(f"the base room has {len(existing)} objects with instance_id {object_id!r}")
    collections, parent = [scene.collection], None
    if existing:
        old = existing[0]
        collections, parent = list(old.users_collection) or collections, old.parent
        for obj in hierarchy(old):  # removed first, so the incoming parts keep their names
            bpy.data.objects.remove(obj, do_unlink=True)

    with bpy.data.libraries.load(str(source), link=False) as (data_from, data_to):
        data_to.objects = list(data_from.objects)
    loaded = [obj for obj in data_to.objects if obj is not None]
    roots = [obj for obj in loaded if obj.get("instance_id") == object_id]
    if len(roots) != 1:
        raise MergeError(f"{source} has {len(roots)} objects with instance_id {object_id!r}")
    root = roots[0]
    kept = hierarchy(root)
    world = {obj: saved_world(obj) for obj in kept}
    for obj in loaded:
        if obj not in kept:
            bpy.data.objects.remove(obj)
    for obj in kept:
        for collection in collections:
            collection.objects.link(obj)
    # The source's parent (if any) was not taken; attach to the base's and keep the world placement.
    root.parent = parent
    bpy.context.view_layer.update()
    root.matrix_world = world[root]
    bpy.context.view_layer.update()
    drift = max(abs(a - b) for obj in kept for row_a, row_b in zip(obj.matrix_world, world[obj])
                for a, b in zip(row_a, row_b))
    if drift > 1e-5:
        raise MergeError(f"{object_id!r} moved by {drift:.2g} while being placed in the base room")
    try:
        low, high = world_bbox(root)
    except RepairError as error:
        raise MergeError(str(error)) from error
    return {"object_id": object_id, "source": str(source), "source_sha256": sha256(source),
            "replaced": bool(existing), "root": root.name,
            "parts": sorted(obj.name for obj in kept),
            "mesh_parts": sum(obj.type == "MESH" for obj in kept),
            "bbox_min": list(low), "bbox_max": list(high)}


def parse_takes(items):
    takes = []
    for item in items:
        object_id, separator, source = item.partition("=")
        if not separator or not object_id or not source:
            raise MergeError(f"--take must be ID=SOURCE.blend, got {item!r}")
        if object_id in (t[0] for t in takes):
            raise MergeError(f"{object_id!r} is taken twice")
        source = Path(source).resolve()
        if not source.is_file():
            raise MergeError(f"no scene at {source}")
        takes.append((object_id, source))
    if not takes:
        raise MergeError("nothing to merge: pass --take ID=SOURCE.blend")
    return takes


def run(takes, out_dir):
    base = Path(bpy.data.filepath)
    if not base.is_file():
        raise MergeError("open the saved base room before running this script")
    out_dir = Path(out_dir).resolve()
    if out_dir.exists():
        raise MergeError(f"output already exists: {out_dir}")
    scene = bpy.context.scene
    base_hash = sha256(base)
    entries = [take(scene, object_id, source) for object_id, source in takes]
    duplicates = sorted(oid for oid, found in placement_roots(scene).items() if len(found) > 1)
    if duplicates:
        raise MergeError(f"duplicate instance_id after merging: {', '.join(duplicates)}")
    bpy.data.orphans_purge(do_recursive=True)
    out_dir.mkdir(parents=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out_dir / "room.blend"), copy=True)
    log = {"schema_version": 1, "base": str(base), "base_sha256": base_hash,
           "room": "room.blend", "room_sha256": sha256(out_dir / "room.blend"), "taken": entries}
    (out_dir / "merge_log.json").write_text(json.dumps(log, indent=1) + "\n")
    return log


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--take", action="append", default=[], metavar="ID=SOURCE.blend",
                        help="copy the object with this instance_id from SOURCE (repeatable)")
    parser.add_argument("--out", type=Path, required=True, help="new directory for room.blend")
    args = parser.parse_args(argv)
    try:
        log = run(parse_takes(args.take), args.out)
    except (MergeError, OSError, ValueError) as error:
        print(f"merge_objects: {error}", file=sys.stderr)
        return 1
    for entry in log["taken"]:
        print(f"merge_objects: {entry['object_id']} ({entry['mesh_parts']} mesh parts, "
              f"{'replaced' if entry['replaced'] else 'added'}) <- {entry['source']}")
    print(f"merge_objects: {len(log['taken'])} object(s) -> {args.out / 'room.blend'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []))
