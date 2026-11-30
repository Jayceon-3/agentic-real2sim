"""Fresh-load Blender perturbations using the unchanged Stage 2 CPU functions."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy
import numpy as np
from mathutils import Matrix

from inject_errors import perturbation_matrix
from render_masks_blender import collect_geometry, configure_camera, cast_pixels, write_gray_png, EXPECTED_PARTS, sha


def geometry_snapshot(scene):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    result = {}
    for obj in sorted((o for o in scene.objects if o.type == "MESH"), key=lambda o:o.name):
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        try:
            points = np.array([tuple(evaluated.matrix_world @ v.co) for v in mesh.vertices])
            result[obj.name] = {"vertices": points, "matrix": np.array(obj.matrix_world),
                                "local_matrix": np.array(obj.matrix_local),
                                "fingerprint": hashlib.sha256(points.tobytes()).hexdigest()}
        finally:
            evaluated.to_mesh_clear()
    return result


def render_experiment(spec, experiment, repetition):
    bpy.ops.wm.open_mainfile(filepath=spec["scene"], use_scripts=False)
    scene = bpy.context.scene
    scene.frame_set(1)
    roots = [o for o in scene.objects if o.get("instance_id") == spec["object_id"]]
    if len(roots) != 1:
        raise ValueError("Expected one authored desk instance root")
    root = roots[0]
    parts = {o.name for o in root.children_recursive if o.type == "MESH"}
    if parts != EXPECTED_PARTS:
        raise ValueError("Wrong six mesh components")
    cameras = json.loads(Path(spec["cameras"]).read_text())
    if "uncalibrated" not in cameras["units"]:
        raise ValueError("Recheck the unit-reporting assumption")
    original = geometry_snapshot(scene)
    target_points = np.concatenate([original[name]["vertices"] for name in sorted(parts)])
    low, high = target_points.min(axis=0), target_points.max(axis=0)
    pivot = np.array([(low[0]+high[0])/2, (low[1]+high[1])/2, low[2]])
    delta = perturbation_matrix(experiment["family"], experiment["parameter"], pivot)
    before_root = np.array(root.matrix_world)
    if not experiment["is_identity"]:
        root.matrix_world = Matrix((delta @ before_root).tolist())
    bpy.context.view_layer.update()
    altered = geometry_snapshot(scene)
    checks = {}
    for name in sorted(parts):
        expected_vertices = original[name]["vertices"] @ delta[:3,:3].T + delta[:3,3]
        error = float(np.max(np.abs(expected_vertices - altered[name]["vertices"])))
        matrix_error = float(np.max(np.abs(delta @ original[name]["matrix"] - altered[name]["matrix"])))
        local_error = float(np.max(np.abs(original[name]["local_matrix"] - altered[name]["local_matrix"])))
        if error > 1e-6 or matrix_error > 1e-6 or local_error > 1e-6:
            raise ValueError(f"Whole-instance transform failed for {name}: {error}, {matrix_error}, {local_error}")
        checks[name] = {"world_matrix_before": original[name]["matrix"].tolist(),
                        "world_matrix_after": altered[name]["matrix"].tolist(),
                        "max_vertex_transform_error": error, "max_matrix_transform_error": matrix_error,
                        "max_local_matrix_change": local_error}
    unchanged = [n for n in original if n not in parts and original[n]["fingerprint"] == altered[n]["fingerprint"]]
    if len(unchanged) != len(original) - 6:
        raise ValueError("Non-target geometry changed")
    bvh, solo, face_ids, target_ids, components, _ = collect_geometry(scene, root)
    out = Path(spec["output"]) / "runs" / experiment["experiment_id"]
    out.mkdir(parents=True, exist_ok=True)
    frames = {}
    for frame in spec["frames"]:
        row = next(r for r in cameras["frames"] if r["source_frame"] == frame)
        camera, camera_report = configure_camera(scene, row, [574,434])
        baseline_report = json.loads((Path(spec["root"]) / "render_reports" / f"{frame:06d}.json").read_text())
        if camera_report != baseline_report["camera"]:
            raise ValueError("Camera parameters changed from Stage 2")
        mask, _, _, alone = cast_pixels(bvh, solo, face_ids, target_ids, camera,
                                       np.asarray(row["intrinsics"]), [574,434])
        if not np.count_nonzero(mask) or not np.all((mask == 0) | (mask == 255)):
            raise ValueError("Empty or nonbinary perturbation render")
        destination = out / ("rendered_masks" if repetition == 0 else "repeat_masks") / f"{frame:06d}.png"
        write_gray_png(destination, mask)
        if experiment["is_identity"] and sha(destination) != sha(Path(spec["root"]) / "rendered_masks" / f"{frame:06d}.png"):
            raise ValueError("Identity perturbation failed exact baseline PNG reproduction")
        if repetition and sha(destination) != sha(out / "rendered_masks" / f"{frame:06d}.png"):
            raise ValueError("Repeated rendering is not deterministic")
        frames[str(frame)] = {"camera": camera_report, "mask": str(destination.relative_to(Path(spec["output"]))),
                               "mask_sha256": sha(destination), "foreground_pixels": int(np.count_nonzero(mask)),
                               "target_alone_pixels": int(alone.sum()), "identity_matches_baseline": experiment["is_identity"],
                               "image_size_wh": [574,434], "mask_values": np.unique(mask).tolist()}
    report = {**experiment, "fresh_load_original_scene": True, "repetition": repetition,
              "blender_version": bpy.app.version_string, "authored_instance_id": root["instance_id"],
              "pivot_world": pivot.tolist(), "pivot_policy": spec["pivot_policy"],
              "world_delta_matrix": delta.tolist(), "root_matrix_before": before_root.tolist(),
              "root_matrix_after": [list(r) for r in root.matrix_world], "components": checks,
              "untouched_occluder_meshes": len(unchanged), "scene_mesh_count": len(components),
              "original_geometry_fingerprints": {n:v["fingerprint"] for n,v in original.items()},
              "units": {"blender_system": scene.unit_settings.system,
                        "blender_length_unit": scene.unit_settings.length_unit,
                        "blender_scale_length": scene.unit_settings.scale_length,
                        "camera_metadata_units": cameras["units"],
                        "reported_translation_units": "Blender scene units; not calibrated physical meters"},
              "frames": frames, "backend": "Stage 2 Blender CPU first-visible-surface BVH",
              "scene_file_sha256": sha(spec["scene"]), "cameras_file_sha256": sha(spec["cameras"])}
    report_path = out / ("render_report.json" if repetition == 0 else "repeat_report.json")
    report_path.write_text(json.dumps(report, indent=2) + "\n")
    print(f"COMPLETED {experiment['experiment_id']} repetition={repetition} counts="
          f"{[frames[str(f)]['foreground_pixels'] for f in spec['frames']]}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    spec = json.loads(args.manifest.read_text())
    scene_hash, cameras_hash = sha(spec["scene"]), sha(spec["cameras"])
    experiments = sorted(spec["experiments"], key=lambda e: not e["is_identity"])
    for experiment in experiments:
        for repetition in range(spec["render_repetitions"]):
            render_experiment(spec, experiment, repetition)
            if scene_hash != sha(spec["scene"]) or cameras_hash != sha(spec["cameras"]):
                raise ValueError("Original scene/camera file changed")
    print("All fresh-load, identity, whole-instance, camera, occluder and repeat checks passed; no .blend saved.", flush=True)


if __name__ == "__main__":
    main()
