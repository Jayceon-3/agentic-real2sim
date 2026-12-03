"""Run controlled, independent perturbations without writing any Blender scene."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

from component_paths import (WORKSPACE, COMPONENT_DIR, BASELINE, DEFAULT_OUTPUT as ROOT,
                             DEFAULT_BLENDER, ensure_output_path, resolve_input_path, inventory_path, ARCHIVE_ROOT)
PROTOCOL_FOLDERS = {"synthetic_controlled": "rendered_masks", "real_source": "source_masks"}


def digest(path):
    result = hashlib.sha256()
    with resolve_input_path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def configurations():
    result = []
    for family, values, identity, units in [
        ("scale", [.8, .9, 1., 1.1, 1.2], 1., "uniform_factor"),
        ("translation_x", [-.2, -.1, 0., .1, .2], 0., "Blender_scene_units"),
        ("rotation_z", [-20., -10., 0., 10., 20.], 0., "degrees"),
    ]:
        for value in values:
            tag = f"{value:.3f}".replace("-", "m").replace(".", "p")
            result.append({"experiment_id": f"{family}_{tag}", "family": family,
                           "parameter": value, "parameter_units": units, "is_identity": value == identity})
    return result


def perturbation_matrix(family, parameter, pivot):
    pivot = np.asarray(pivot, dtype=float)
    if pivot.shape != (3,) or not np.isfinite(pivot).all() or not np.isfinite(parameter):
        raise ValueError("Finite parameter and 3D pivot required")
    transform = np.eye(4)
    if family == "scale":
        if parameter <= 0:
            raise ValueError("Scale must be positive")
        transform[:3, :3] *= parameter
        transform[:3, 3] = pivot - transform[:3, :3] @ pivot
    elif family == "translation_x":
        transform[0, 3] = parameter
    elif family == "rotation_z":
        angle = np.deg2rad(parameter)
        c, s = np.cos(angle), np.sin(angle)
        transform[:3, :3] = [[c, -s, 0], [s, c, 0], [0, 0, 1]]
        transform[:3, 3] = pivot - transform[:3, :3] @ pivot
    else:
        raise ValueError(f"Unknown perturbation family: {family}")
    return transform


def reference_paths(root, protocol):
    if protocol not in PROTOCOL_FOLDERS:
        raise ValueError("Unknown evaluation protocol")
    return {f: Path(root) / PROTOCOL_FOLDERS[protocol] / f"{f:06d}.png" for f in [0,193]}


def verify_reference_paths(root, protocol, paths):
    expected = reference_paths(root, protocol)
    if set(paths) != set(expected) or any(resolve_input_path(paths[f], run_root=root) != expected[f].resolve() for f in expected):
        raise ValueError("Synthetic and real reference masks must not be mixed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--blender", type=Path, default=DEFAULT_BLENDER)
    parser.add_argument("--audit-inputs", action="store_true")
    args = parser.parse_args()
    root = args.root.resolve()
    ensure_output_path(root)
    out = root / "sensitivity"
    out.mkdir(parents=True, exist_ok=True)
    immutable = [p for p in root.rglob("*") if p.is_file() and not p.is_relative_to(out)]
    immutable += [BASELINE / "scenes/tum_office/blender/whitebox_v6.blend",
                  BASELINE / "runs/tum_office/reference32/alignment/cameras.json"]
    before = {str(p.resolve()): digest(p) for p in immutable}
    (out / "input_hashes.json").write_text(json.dumps(before, indent=2) + "\n")
    spec = {"object_id": "desk_front_1", "frames": [0,193], "image_size_wh": [574,434],
            "scene": str((BASELINE / "scenes/tum_office/blender/whitebox_v6.blend").resolve()),
            "cameras": str((BASELINE / "runs/tum_office/reference32/alignment/cameras.json").resolve()),
            "root": str(root), "output": str(out), "experiments": configurations(), "render_repetitions": 2,
            "pivot_policy": "Original evaluated target world bounding-box bottom-center; fixed for all configurations",
            "translation_axis_world": [1,0,0], "vertical_axis_world": [0,0,1],
            "rotation_sign": "Positive counterclockwise when viewed from +world Z",
            "length_reporting": "Blender scene units; absolute reconstruction scale is uncalibrated"}
    manifest = out / "experiment_manifest.json"
    manifest.write_text(json.dumps(spec, indent=2) + "\n")
    command = [str(args.blender), "--background", "--factory-startup", "--disable-autoexec",
               "--python-exit-code", "1", "--python", str(COMPONENT_DIR / "render_perturbations_blender.py"),
               "--", "--manifest", str(manifest)]
    (out / "commands.json").write_text(json.dumps({"working_directory": str(WORKSPACE),
        "driver": [sys.executable, "-B", "scripts/geometric_verifier/inject_errors.py", *( ["--audit-inputs"] if args.audit_inputs else [])],
        "blender_argv": command}, indent=2) + "\n")
    print("Running 15 independent configurations, two views, two fresh-load repetitions each.", flush=True)
    with (out / "blender.log").open("w") as log:
        completed = subprocess.run(command, cwd=WORKSPACE, stdout=log, stderr=subprocess.STDOUT)
    if completed.returncode:
        print((out / "blender.log").read_text()[-7000:], file=sys.stderr)
        parser.exit(completed.returncode, "Blender perturbation run failed; inspect sensitivity/blender.log\n")
    changed = [p for p, h in before.items() if not Path(p).is_file() or digest(p) != h]
    integrity = {"direct_files_checked": len(before), "changed_or_missing": changed, "archive_audit": None}
    if args.audit_inputs:
        snapshot = json.loads((root / "stage2_input_hashes.json").read_text())
        modified = [p for p, h in snapshot.items() if not inventory_path(p).is_file() or digest(inventory_path(p)) != h["sha256"]]
        added = []
        for folder in ["EXP-002-baseline-tum-office-auto/worktree_outputs", "EXP-003-baseline-tum-office-auto-r2/worktree_outputs"]:
            added += [str(p.relative_to(ARCHIVE_ROOT)) for p in (ARCHIVE_ROOT / folder).rglob("*")
                      if p.is_file() and str(p.relative_to(ARCHIVE_ROOT)) not in snapshot]
        integrity["archive_audit"] = {"files_checked": len(snapshot), "changed_or_missing": modified, "added_files": added}
        changed += modified + added
    integrity["inputs_unchanged"] = not changed
    (out / "input_integrity.json").write_text(json.dumps(integrity, indent=2) + "\n")
    if changed:
        parser.exit(1, f"Immutable inputs changed: {changed}\n")
    from evaluate_sensitivity import evaluate
    evaluate(root)
    print("Completed controlled sensitivity experiments:", out, flush=True)


if __name__ == "__main__":
    main()
