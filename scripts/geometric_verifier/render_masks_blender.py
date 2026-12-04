"""Blender CPU first-visible-surface masks; run with Blender's --python.

Uses evaluated Blender triangles and mathutils BVH ray casting, not a lighting or
GPU render engine. One ray per original integer-center source pixel; every
render-visible scene mesh remains an opaque occluder. No .blend is ever saved.
"""

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
import time
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

from component_paths import WORKSPACE, BASELINE, DEFAULT_OUTPUT as OUTPUT, ensure_output_path
AXIS_CONVERSION = np.diag([1., -1., -1., 1.])
# Archived EXP-002 v6 desk_front_1 geometry, checked only with --check-archived-desk.
ARCHIVED_DESK_TRIANGLES = 1128
ARCHIVED_DESK_PARTS = {"desk_front_1 top", "desk_front_1 apron", "desk_front_1 leg",
                  "desk_front_1 leg.001", "desk_front_1 leg.002", "desk_front_1 leg.003"}


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_gray_png(path, pixels):
    """Encode native grayscale PNG without a Pillow dependency inside Blender."""
    pixels = np.asarray(pixels, dtype=np.uint8)
    height, width = pixels.shape
    def chunk(kind, content):
        return (struct.pack(">I", len(content)) + kind + content
                + struct.pack(">I", zlib.crc32(kind + content) & 0xffffffff))
    raster = b"".join(b"\0" + row.tobytes() for row in pixels)
    encoded = (b"\x89PNG\r\n\x1a\n"
               + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(raster)) + chunk(b"IEND", b""))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(encoded)


def configure_camera(scene, row, size):
    width, height = size
    k = np.asarray(row["intrinsics"], dtype=float)
    pose = np.asarray(row["c2w"], dtype=float)
    if (k.shape != (3, 3) or pose.shape != (4, 4)
            or not np.isfinite(k).all() or not np.isfinite(pose).all()
            or min(k[0, 0], k[1, 1]) <= 0):
        raise ValueError("Invalid camera K/c2w")
    if not np.allclose(k[[0, 1, 2, 2], [1, 0, 0, 1]], 0, atol=1e-10):
        raise ValueError("Skewed/projective intrinsics are not supported")
    if not np.allclose(k[2], [0, 0, 1]) or not np.allclose(pose[3], [0, 0, 0, 1]):
        raise ValueError("Invalid homogeneous camera matrices")
    if not np.allclose(pose[:3, :3].T @ pose[:3, :3], np.eye(3), atol=1e-5):
        raise ValueError("Camera rotation is not orthonormal")
    if np.linalg.det(pose[:3, :3]) < 0.999:
        raise ValueError("Camera rotation has incorrect handedness")

    data = bpy.data.cameras.new("Verifier_source_camera")
    camera = bpy.data.objects.new("Verifier_source_camera", data)
    scene.collection.objects.link(camera)
    camera.matrix_world = Matrix((pose @ AXIS_CONVERSION).tolist())
    data.type = "PERSP"
    data.sensor_fit = "HORIZONTAL"
    data.sensor_width = 36.0
    data.lens = k[0, 0] * data.sensor_width / width
    # JSON K uses integer-index centers; Blender's raster uses pixel boundaries.
    # Add 0.5 exactly once. At this baseline's centered principal point the shifts
    # are zero, unlike the archived final renderer's integer-center shift formula.
    cx_boundary, cy_boundary = k[0, 2] + 0.5, k[1, 2] + 0.5
    ratio = k[0, 0] / k[1, 1]
    data.shift_x = (width / 2 - cx_boundary) / width
    data.shift_y = (cy_boundary - height / 2) * ratio / width
    data.clip_start, data.clip_end = 0.0001, 1000.0
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.pixel_aspect_x = max(1., 1 / ratio)
    scene.render.pixel_aspect_y = max(1., ratio)
    scene.camera = camera
    bpy.context.view_layer.update()

    # Compare actual Blender projection against source K over corners/interior.
    depsgraph = bpy.context.evaluated_depsgraph_get()
    projection = camera.calc_matrix_camera(
        depsgraph, x=width, y=height,
        scale_x=scene.render.pixel_aspect_x, scale_y=scene.render.pixel_aspect_y)
    world_to_clip = projection @ camera.matrix_world.inverted()
    errors = []
    k_inv = np.linalg.inv(k)
    for u in np.linspace(0, width - 1, 7):
        for v in np.linspace(0, height - 1, 5):
            point = pose @ np.r_[2 * (k_inv @ [u, v, 1]), 1.]
            clip = world_to_clip @ Vector(point.tolist())
            observed = np.array([(clip.x / clip.w + 1) * width / 2 - .5,
                                 (1 - clip.y / clip.w) * height / 2 - .5])
            errors.append(float(np.max(np.abs(observed - [u, v]))))
    error = max(errors)
    if error > 0.001:
        raise ValueError(f"Blender/K projection disagreement: {error:.6f} pixels")
    return camera, {
        "source_frame": row["source_frame"], "timestamp_seconds": row["timestamp_seconds"],
        "K_integer_centers": k.tolist(),
        "principal_point_boundary": [cx_boundary, cy_boundary],
        "c2w_opencv": pose.tolist(), "c2w_blender": [list(r) for r in camera.matrix_world],
        "lens_mm": data.lens, "shift_xy": [data.shift_x, data.shift_y],
        "pixel_aspect_xy": [scene.render.pixel_aspect_x, scene.render.pixel_aspect_y],
        "clip_start_end": [data.clip_start, data.clip_end],
        "projection_check_points": len(errors), "projection_max_error_pixels": error,
        "pixel_policy": "Ray K^-1 [u,v,1] at integer-index centers; Blender K boundary = JSON K principal point + 0.5",
        "world_transform_applied": False,
    }


def target_meshes(root):
    """Mesh components of one authored instance: the root itself and its descendants."""
    return {o.name for o in [root, *root.children_recursive] if o.type == "MESH"}


def collect_geometry(scene, root, expected_parts=None, excluded=()):
    """`excluded`: name prefixes of collections to treat as hidden from render."""
    allowed = set()
    def visit(collection, hidden=False):
        hidden = (hidden or collection.hide_render
                  or collection.name.startswith(tuple(excluded)))
        if not hidden:
            allowed.update(o.name for o in collection.objects)
        for child in collection.children:
            visit(child, hidden)
    visit(scene.collection)
    meshes = sorted((o for o in scene.objects if o.type == "MESH"
                     and not o.hide_render and o.name in allowed), key=lambda o: o.name)
    target_names = target_meshes(root)
    if not target_names:
        raise ValueError(f"Instance {root.name!r} has no mesh components")
    if expected_parts is not None and target_names != expected_parts:
        raise ValueError(f"Unexpected target components: {sorted(target_names)}")
    if not target_names.issubset({o.name for o in meshes}):
        raise ValueError("Some target components are not render-visible")
    depsgraph = bpy.context.evaluated_depsgraph_get()
    vertices, triangles, face_ids, records = [], [], [], []
    transforms = {}
    for component_id, obj in enumerate(meshes):
        if not obj.visible_get():
            raise ValueError(f"Viewport-hidden render mesh needs explicit evaluation: {obj.name}")
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        try:
            mesh.calc_loop_triangles()
            offset = len(vertices)
            vertices.extend(tuple(evaluated.matrix_world @ vertex.co) for vertex in mesh.vertices)
            triangles.extend(tuple(offset + i for i in triangle.vertices) for triangle in mesh.loop_triangles)
            face_ids.extend([component_id] * len(mesh.loop_triangles))
            records.append({"component_id": component_id, "name": obj.name,
                            "target": obj.name in target_names, "vertices": len(mesh.vertices),
                            "triangles": len(mesh.loop_triangles)})
            transforms[obj.name] = [list(row) for row in obj.matrix_world]
        finally:
            evaluated.to_mesh_clear()
    bvh = BVHTree.FromPolygons(vertices, triangles, all_triangles=True, epsilon=0.0)
    target_ids = {r["component_id"] for r in records if r["target"]}
    target_faces = [t for t, index in zip(triangles, face_ids) if index in target_ids]
    solo = BVHTree.FromPolygons(vertices, target_faces, all_triangles=True, epsilon=0.0)
    return bvh, solo, np.asarray(face_ids, dtype=np.int32), target_ids, records, transforms


def cast_pixels(bvh, solo, face_ids, target_ids, camera, k, size):
    width, height = size
    inverse_k = np.linalg.inv(k)
    matrix = camera.matrix_world
    rotation = matrix.to_3x3()
    origin = matrix.translation
    near, far = camera.data.clip_start, camera.data.clip_end
    hits = np.full((height, width), -1, dtype=np.int32)
    depth = np.full((height, width), np.nan, dtype=np.float32)
    alone = np.zeros((height, width), dtype=bool)
    # Convert OpenCV local rays to Blender local axes, then use the actual camera.
    # No raw-to-aligned world transform is applied to either rays or mesh vertices.
    for y in range(height):
        for x in range(width):
            cv_ray = inverse_k @ [x, y, 1.]
            direction_z_one = rotation @ Vector((cv_ray[0], -cv_ray[1], -cv_ray[2]))
            length = direction_z_one.length
            direction = direction_z_one / length
            start = origin + direction_z_one * near
            distance_max = (far - near) * length
            _, _, face, distance = bvh.ray_cast(start, direction, distance_max)
            if face is not None:
                hits[y, x] = face_ids[face]
                depth[y, x] = near + distance / length
            alone[y, x] = solo.ray_cast(start, direction, distance_max)[2] is not None
    visible = np.isin(hits, list(target_ids))
    if np.any(visible & ~alone):
        raise ValueError("Visible target pixels must be a subset of target-only projection")
    return visible.astype(np.uint8) * 255, hits, depth, alone


def self_test(scene):
    """Check off-center K, first-hit occlusion, holes, and disconnected regions."""
    row = {"source_frame": -1, "timestamp_seconds": 0,
           "intrinsics": [[450., 0, 200.1], [0, 470., 180.2], [0, 0, 1]],
           "c2w": np.eye(4).tolist()}
    _, result = configure_camera(scene, row, [574, 434])
    row["intrinsics"] = [[2., 0, 1.5], [0, 2., 1.5], [0, 0, 1]]
    camera, _ = configure_camera(scene, row, [4, 4])
    # Geometry in world/OpenCV coordinates; camera conversion points toward +Z.
    vertices = [(-2,-2,2),(2,-2,2),(2,2,2),(-2,2,2),
                (-.3,-.3,1),(.3,-.3,1),(.3,.3,1),(-.3,.3,1)]
    target = [(0,1,2),(0,2,3)]
    triangles = target + [(4,5,6),(4,6,7)]
    bvh = BVHTree.FromPolygons(vertices, triangles, all_triangles=True)
    solo = BVHTree.FromPolygons(vertices, target, all_triangles=True)
    mask, _, _, _ = cast_pixels(bvh, solo, np.array([0,0,1,1]), {0}, camera,
                                 np.asarray(row["intrinsics"]), [4,4])
    expected = np.full((4,4), 255, dtype=np.uint8)
    expected[1:3,1:3] = 0
    if not np.array_equal(mask, expected):
        raise ValueError(f"First-hit/hole self-test failed: {mask}")
    vertices[4:] = [(-.3,-2,1),(.3,-2,1),(.3,2,1),(-.3,2,1)]
    bvh = BVHTree.FromPolygons(vertices, triangles, all_triangles=True)
    mask, _, _, _ = cast_pixels(bvh, solo, np.array([0,0,1,1]), {0}, camera,
                                 np.asarray(row["intrinsics"]), [4,4])
    expected[:,1:3] = 0
    if not np.array_equal(mask, expected):
        raise ValueError("Disconnected-region self-test failed")
    print(f"SELF_TEST_PASS: off-center K ({result['projection_max_error_pixels']:.6g} px), occlusion, holes, disconnected regions", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", type=Path, default=BASELINE / "scenes/tum_office/blender/whitebox_v6.blend")
    parser.add_argument("--cameras", type=Path,
                        help="cameras.json; default: the file named in views.json, else the EXP-002 archive")
    parser.add_argument("--object-id", default="desk_front_1", help="authored instance_id of the target root")
    parser.add_argument("--frames", help="comma-separated source frames; default: every prepared view")
    parser.add_argument("--check-archived-desk", action="store_true",
                        help="also require the archived EXP-002 v6 desk_front_1 parts and triangle count")
    parser.add_argument("--exclude-collection", action="append", default=[], metavar="PREFIX",
                        help="treat collections whose name starts with PREFIX as hidden, e.g. reference-only geometry (repeatable)")
    parser.add_argument("--out", type=Path, default=OUTPUT)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    ensure_output_path(args.out)
    views = json.loads((args.out / "views.json").read_text())
    prepared_frames = [v["source_frame"] for v in views["views"]]
    frames = [int(f) for f in args.frames.split(",")] if args.frames else prepared_frames
    if len(set(frames)) != len(frames) or not set(frames).issubset(prepared_frames):
        raise ValueError(f"Select unique source frames from the prepared views {prepared_frames}")
    if args.cameras is None:
        named = Path(views.get("cameras", ""))
        args.cameras = (named if views.get("cameras") and named.is_file()
                        else BASELINE / "runs/tum_office/reference32/alignment/cameras.json")
    scene_hash, cameras_hash = sha(args.scene), sha(args.cameras)
    if Path(bpy.data.filepath).resolve() != args.scene.resolve():
        bpy.ops.wm.open_mainfile(filepath=str(args.scene.resolve()), use_scripts=False)
    scene = bpy.context.scene
    scene.frame_set(1)
    if args.self_test:
        self_test(scene)
    roots = [o for o in scene.objects if o.get("instance_id") == args.object_id]
    if len(roots) != 1:
        raise ValueError(f"Expected one authored instance_id root, found {len(roots)}")
    root = roots[0]
    cameras = json.loads(args.cameras.read_text())
    size = [int(v) for v in cameras["processed_size_wh"]]
    if len(size) != 2 or min(size) <= 0 or "OpenCV" not in cameras["convention"]:
        raise ValueError("Unexpected camera raster/convention")
    if views.get("image_size_wh", size) != size:
        raise ValueError("Prepared views and cameras disagree on the raster size")
    if views["cameras_sha256"] != cameras_hash:
        raise ValueError("Prepared RGB provenance refers to different cameras")
    start = time.monotonic()
    bvh, solo, face_ids, target_ids, components, transforms = collect_geometry(
        scene, root, ARCHIVED_DESK_PARTS if args.check_archived_desk else None,
        args.exclude_collection)
    target_parts = [c for c in components if c["target"]]
    if args.check_archived_desk and sum(c["triangles"] for c in target_parts) != ARCHIVED_DESK_TRIANGLES:
        raise ValueError("Evaluated desk differs from archived 1,128-triangle export")
    print(f"INSTANCE: {root.name}; {len(target_parts)} target components; {len(components)} scene meshes retained", flush=True)
    for frame in frames:
        rows = [row for row in cameras["frames"] if row["source_frame"] == frame]
        prepared = [v for v in views["views"] if v["source_frame"] == frame]
        if len(rows) != 1 or len(prepared) != 1 or prepared[0]["camera"] != rows[0]:
            raise ValueError(f"Frame {frame}: source/camera mapping mismatch")
        row = rows[0]
        if sha(args.out / prepared[0]["image"]) != prepared[0]["image_sha256"]:
            raise ValueError("Prepared source RGB changed")
        camera, camera_report = configure_camera(scene, row, size)
        frame_start = time.monotonic()
        mask, hits, depth, alone = cast_pixels(bvh, solo, face_ids, target_ids, camera,
                                              np.asarray(row["intrinsics"]), size)
        count = int(np.count_nonzero(mask))
        if not count:
            raise ValueError(f"Frame {frame}: empty target projection")
        name = f"{frame:06d}"
        destination = args.out / "rendered_masks" / (name + ".png")
        write_gray_png(destination, mask)
        visibility = args.out / "visibility" / (name + ".npz")
        visibility.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(visibility, component_id=hits, depth_camera_z=depth,
                            target_alone=alone, target_component_ids=sorted(target_ids))
        if scene_hash != sha(args.scene) or cameras_hash != sha(args.cameras):
            raise ValueError("Read-only scene/camera input changed")
        if any(transforms[obj.name] != [list(row) for row in obj.matrix_world]
               for obj in scene.objects if obj.name in transforms):
            raise ValueError("An original mesh transform changed in memory")
        report = {
            "schema_version": 1, "blender_version": bpy.app.version_string,
            "backend": "Blender mathutils.bvhtree CPU first-visible-surface rays",
            "gpu_required": False, "source_frame": frame,
            "source_rgb_array_slot": prepared[0]["array_slot"],
            "scene": str(args.scene.resolve()), "scene_sha256_before": scene_hash,
            "scene_sha256_after": sha(args.scene), "cameras_sha256": cameras_hash,
            "authored_instance_id": root["instance_id"], "root_name": root.name,
            "target_components": target_parts, "scene_components": components,
            "all_geometry_occludes": True, "excluded_collections": args.exclude_collection, "shader_transparency": "Opaque first-hit surfaces",
            "world_transform_applied": False, "original_mesh_transforms_unchanged": True,
            "image_size_wh": size, "frame_in_blend": 1, "camera": camera_report,
            "target_foreground_pixels": count, "target_alone_pixels": int(alone.sum()),
            "occluded_target_pixels": int(alone.sum()) - count,
            "mask": str(destination.relative_to(args.out)), "mask_sha256": sha(destination),
            "visibility": str(visibility.relative_to(args.out)),
            "mask_values": np.unique(mask).tolist(), "rays_per_pixel": 1,
            "seconds": time.monotonic() - frame_start,
            "limitations": ["Pixel-center binary coverage; no subpixel antialiasing",
                            "Only modeled geometry occludes; unmodeled source clutter remains a mismatch",
                            "Estimated baseline cameras and original geometry held fixed"],
        }
        report_path = args.out / "render_reports" / (name + ".json")
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, indent=2) + "\n")
        print(f"RENDER_PASS frame={frame} slot={prepared[0]['array_slot']} foreground={count} "
              f"occluded={report['occluded_target_pixels']} projection_error={camera_report['projection_max_error_pixels']:.6g}px "
              f"seconds={report['seconds']:.3f} output={destination}", flush=True)
    print(f"Done in {time.monotonic() - start:.3f}s; no Blender file saved.", flush=True)


if __name__ == "__main__":
    main()
