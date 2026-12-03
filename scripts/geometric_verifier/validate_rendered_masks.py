"""Validate Stage 2 masks, provenance, cameras, and unchanged archived inputs."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

from mask_utils import EXPECTED_FRAMES, read_mask
from component_paths import DEFAULT_OUTPUT, WORKSPACE, resolve_input_path, inventory_path, ARCHIVE_ROOT


def sha(path):
    digest = hashlib.sha256()
    with resolve_input_path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def validate(root, audit=False):
    root = Path(root)
    errors, results = [], {}
    prepared = json.loads((root / "views.json").read_text())
    cameras = json.loads(resolve_input_path(prepared["cameras"]).read_text())
    expected_parts = {"desk_front_1 " + part for part in ["top", "apron", "leg", "leg.001", "leg.002", "leg.003"]}
    for frame in EXPECTED_FRAMES:
        try:
            name = f"{frame:06d}"
            report = json.loads((root / "render_reports" / (name + ".json")).read_text())
            pixels_image, count = read_mask(root / "rendered_masks" / (name + ".png"))
            read_mask(root / "source_masks" / (name + ".png"))
            pixels = np.asarray(pixels_image) == 255
            row = next(row for row in cameras["frames"] if row["source_frame"] == frame)
            view = next(v for v in prepared["views"] if v["source_frame"] == frame)
            def check(condition, message):
                if not condition:
                    raise ValueError(message)
            check(report["source_frame"] == frame and report["camera"]["source_frame"] == frame,
                  "Wrong camera/frame mapping")
            check(report["source_rgb_array_slot"] == view["array_slot"], "Wrong source RGB array slot")
            check(report["authored_instance_id"] == "desk_front_1", "Wrong authored instance")
            check({c["name"] for c in report["target_components"]} == expected_parts, "Wrong six components")
            check(sum(c["triangles"] for c in report["target_components"]) == 1128, "Wrong target geometry")
            check(len(report["scene_components"]) == 88 and report["all_geometry_occludes"], "Missing scene occluders")
            check(np.allclose(report["camera"]["c2w_opencv"], row["c2w"], atol=1e-8), "Wrong OpenCV pose")
            check(np.allclose(report["camera"]["K_integer_centers"], row["intrinsics"], atol=1e-8), "Wrong K")
            expected_pose = np.asarray(row["c2w"]) @ np.diag([1, -1, -1, 1])
            check(np.allclose(report["camera"]["c2w_blender"], expected_pose, atol=1e-6), "Wrong camera-axis conversion")
            check(np.allclose(report["camera"]["principal_point_boundary"],
                              [row["intrinsics"][0][2] + .5, row["intrinsics"][1][2] + .5]), "Wrong pixel-center convention")
            check(report["camera"]["projection_max_error_pixels"] < .001, "Projection check failed")
            check(not report["world_transform_applied"] and not report["camera"]["world_transform_applied"],
                  "Unexpected world transform")
            check(not report["gpu_required"] and "CPU" in report["backend"], "CPU backend not confirmed")
            check(report["original_mesh_transforms_unchanged"], "Original geometry transforms changed")
            scene_digest = sha(report["scene"])
            check(scene_digest == report["scene_sha256_before"] == report["scene_sha256_after"], "Scene file changed")
            check(sha(prepared["cameras"]) == report["cameras_sha256"] == prepared["cameras_sha256"], "Camera file changed")
            check(sha(root / view["image"]) == view["image_sha256"], "Source RGB changed")
            check(sha(root / "rendered_masks" / (name + ".png")) == report["mask_sha256"], "Rendered mask differs from receipt")
            check(count == report["target_foreground_pixels"], "Foreground count differs from receipt")
            with np.load(root / report["visibility"], allow_pickle=False) as z:
                check(np.array_equal(pixels, np.isin(z["component_id"], z["target_component_ids"])),
                      "Mask does not match first-hit target component IDs")
                check(not np.any(pixels & ~z["target_alone"]), "Invalid visible/target-only relationship")
                check(np.isfinite(z["depth_camera_z"][pixels]).all()
                      and (z["depth_camera_z"][pixels] > 0).all(), "Invalid target depth")
            with Image.open(root / "overlays" / (name + ".png")) as overlay:
                check(overlay.size == (574,434), "Wrong overlay dimensions")
            diagnostic = json.loads((root / "overlays" / (name + ".json")).read_text())
            check(diagnostic["source_mask_sha256"] == sha(root / "source_masks" / (name + ".png")), "Stale source overlay")
            check(diagnostic["rendered_mask_sha256"] == report["mask_sha256"], "Stale rendered overlay")
            results[str(frame)] = {"status": "pass", "foreground_pixels": count,
                                   "projection_max_error_pixels": report["camera"]["projection_max_error_pixels"]}
            print(f"PASS frame {frame}: binary 574 x 434, {count} foreground pixels; instance, first-hit visibility, camera and provenance verified")
        except (KeyError, OSError, ValueError, StopIteration) as exc:
            errors.append(f"Frame {frame}: {exc}")
            print("FAIL", errors[-1])
    audit_result = None
    if audit:
        snapshot = json.loads((root / "stage2_input_hashes.json").read_text())
        changed = []
        for name, before in snapshot.items():
            path = inventory_path(name)
            if not path.is_file() or path.stat().st_size != before["size"] or sha(path) != before["sha256"]:
                changed.append(name)
        added = []
        for name in ["EXP-002-baseline-tum-office-auto/worktree_outputs", "EXP-003-baseline-tum-office-auto-r2/worktree_outputs"]:
            added.extend(str(p.relative_to(ARCHIVE_ROOT)) for p in inventory_path(name).rglob("*")
                         if p.is_file() and str(p.relative_to(ARCHIVE_ROOT)) not in snapshot)
        audit_result = {"files_checked": len(snapshot), "changed_or_missing": changed,
                        "added_archive_files": added, "status": "pass" if not changed and not added else "fail"}
        if changed or added:
            errors.append("Archived inputs or source annotations changed; see audit details")
        print(f"Input audit: {len(snapshot)} files, {len(changed)} changed/missing, {len(added)} added archive files")
    result = {"status": "pass" if not errors else "fail", "frames": results,
              "input_audit": audit_result, "errors": errors}
    (root / "stage2_validation.json").write_text(json.dumps(result, indent=2) + "\n")
    return not errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--audit-inputs", action="store_true")
    args = parser.parse_args()
    raise SystemExit(0 if validate(args.root, args.audit_inputs) else 1)


if __name__ == "__main__":
    main()
