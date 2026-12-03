"""Prepare the Office48 five-object bundle for selection, repair and the main comparison.

    python scripts/pipeline/office48_views.py --bundle BUNDLE_DIR --out NEW_DIR

BUNDLE_DIR is the extracted Task 1 handoff (README.md, source_views.csv,
all_scenes.csv, outputs/...). Nothing in it is modified. NEW_DIR receives:

    views/                    prepared views for the silhouette verifier
      cameras.json            per-frame K and camera-to-world from camera.npz
      views.json, source_frames/NNNNNN.png
    masks/OBJECT/dev/         alignment-view masks (NNNNNN.png): selection and repair
    masks/OBJECT/eval/        evaluation-view masks: scoring only
    masks/OBJECT/generation/  the generation-view mask; not part of the main comparison
    masks/OBJECT/*/ignore/    ignore regions of a view, where the bundle has one
    manifest.json             input of compare_policies.py: per object the
                              procedural (A) and SAM 3D (B, --seed) room scenes

Roles come from source_views.csv: `alignment` views become development views
and `evaluation` views stay held out. The `generation` view (the image SAM 3D
was given) is prepared too, for studies that use every annotated view
(view_count_study.py); the manifest does not refer to it.
Scenes come from the `original_five_object_study` rows of all_scenes.csv.

camera.npz stores K with the principal point in pixel-boundary coordinates
(640, 360 for 1280 x 720); the verifier's cameras.json uses integer pixel
centres, so 0.5 is subtracted from cx and cy.
"""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import shutil
import sys

import numpy as np
from PIL import Image

COHORT = "original_five_object_study"
ROLES = {"alignment": "dev", "evaluation": "eval", "generation": "generation"}
CAMERA_NPZ = "outputs/office48-baseline-001/inputs/camera-v001/camera.npz"
CONVENTION = "camera-to-world OpenCV (right,down,forward); room world Z up"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_csv(path):
    with open(path, newline="") as handle:
        return list(csv.DictReader(handle))


def mask_name(frame):
    return f"{frame:06d}.png"


def camera_rows(npz_path, frames):
    """cameras.json frame records for `frames`, in the verifier's pixel-centre convention."""
    with np.load(npz_path, allow_pickle=False) as data:
        c2w, intrinsics, seconds = data["c2w"], data["K"], data["time_seconds"]
        size = [int(v) for v in data["image_size"]]
    rows = []
    for frame in frames:
        if not 0 <= frame < len(c2w):
            raise ValueError(f"frame {frame} is outside the {len(c2w)} cameras of {npz_path}")
        k = intrinsics[frame].copy()
        k[0, 2] -= 0.5
        k[1, 2] -= 0.5
        rows.append({"source_frame": frame, "timestamp_seconds": float(seconds[frame]),
                     "c2w": c2w[frame].tolist(), "intrinsics": k.tolist()})
    return size, rows


def check_mask(path, size):
    with Image.open(path) as image:
        if list(image.size) != size:
            raise ValueError(f"{path}: size {image.size}, expected {size}")
        values = set(np.unique(np.asarray(image.convert("L"))).tolist())
    if not values <= {0, 255}:
        raise ValueError(f"{path}: not a binary 0/255 mask")
    return bool(values - {0})


def prepare(bundle, out, seed=42):
    bundle, out = Path(bundle).resolve(), Path(out).resolve()
    if out.exists():
        raise ValueError(f"output already exists: {out}")
    views = [row for row in read_csv(bundle / "source_views.csv") if row["role"] in ROLES]
    if not views:
        raise ValueError(f"no annotated views in {bundle / 'source_views.csv'}")
    scenes = [row for row in read_csv(bundle / "all_scenes.csv") if row["cohort"] == COHORT]
    frames = sorted({int(row["frame"]) for row in views})
    size, cameras = camera_rows(bundle / CAMERA_NPZ, frames)

    # Source frames: several objects share a frame; their copies must be the same image.
    images = {}
    for row in views:
        frame, image = int(row["frame"]), bundle / row["image"]
        digest = sha(image)
        if images.setdefault(frame, (image, digest))[1] != digest:
            raise ValueError(f"frame {frame}: {image} differs from {images[frame][0]}")
    (out / "views" / "source_frames").mkdir(parents=True)
    cameras_path = out / "views" / "cameras.json"
    cameras_path.write_text(json.dumps({
        "schema_version": 1, "convention": CONVENTION, "units": "predicted metres; uncalibrated",
        "processed_size_wh": size, "source": str(bundle / CAMERA_NPZ),
        "source_sha256": sha(bundle / CAMERA_NPZ),
        "principal_point": "integer pixel centres (camera.npz value minus 0.5)",
        "frames": cameras}, indent=1) + "\n")
    records = []
    for slot, camera in enumerate(cameras):
        frame = camera["source_frame"]
        name = f"source_frames/{mask_name(frame)}"
        with Image.open(images[frame][0]) as image:
            if list(image.size) != size:
                raise ValueError(f"{images[frame][0]}: size {image.size}, expected {size}")
        shutil.copyfile(images[frame][0], out / "views" / name)
        records.append({"source_frame": frame, "array_slot": slot, "image": name,
                        "image_sha256": images[frame][1], "camera": camera})
    (out / "views" / "views.json").write_text(json.dumps({
        "schema_version": 1, "image_size_wh": size, "cameras": cameras_path.name,  # relative: the folder can be copied
        "cameras_sha256": sha(cameras_path),
        "pixel_policy": "Bundle source frames copied unchanged", "views": records}, indent=2) + "\n")

    objects = []
    for name in dict.fromkeys(row["object"] for row in views):
        rows = [row for row in views if row["object"] == name]
        ids = {row["target_id"] for row in rows}
        if len(ids) != 1:
            raise ValueError(f"{name}: more than one target_id: {sorted(ids)}")
        role_frames = {"dev": [], "eval": [], "generation": []}
        for row in rows:
            role, frame = ROLES[row["role"]], int(row["frame"])
            folder = out / "masks" / name / role
            folder.mkdir(parents=True, exist_ok=True)
            if not check_mask(bundle / row["mask"], size):
                raise ValueError(f"{name} frame {frame}: empty reference mask")
            shutil.copyfile(bundle / row["mask"], folder / mask_name(frame))
            if row["ignore"]:
                check_mask(bundle / row["ignore"], size)
                (folder / "ignore").mkdir(exist_ok=True)
                shutil.copyfile(bundle / row["ignore"], folder / "ignore" / mask_name(frame))
            role_frames[role].append(frame)
        if not role_frames["dev"] or not role_frames["eval"]:
            raise ValueError(f"{name}: needs alignment and evaluation views")
        candidates = {}
        for key, condition, wanted in (("procedural", "A", ""), ("sam3d", "B", str(seed))):
            found = [row for row in scenes if row["object"] == name
                     and row["condition"] == condition and row["seed"] == wanted]
            if len(found) != 1:
                raise ValueError(f"{name}: {len(found)} {condition} scenes"
                                 + (f" with seed {seed}" if wanted else "") + " in all_scenes.csv")
            scene = bundle / found[0]["scene"]
            if not scene.is_file():
                raise ValueError(f"{name}: no scene at {scene}")
            candidates[key] = str(scene)
        objects.append({"name": name, "object_id": ids.pop(), "candidates": candidates,
                        "dev_masks": f"masks/{name}/dev", "eval_masks": f"masks/{name}/eval",
                        "dev_frames": sorted(role_frames["dev"]),
                        "eval_frames": sorted(role_frames["eval"])})
    manifest = {"schema_version": 1, "bundle": str(bundle), "sam3d_seed": seed,
                "views": "views", "objects": objects}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--bundle", type=Path, required=True, help="extracted Office48 handoff")
    parser.add_argument("--out", type=Path, required=True, help="new directory")
    parser.add_argument("--seed", type=int, default=42, help="SAM 3D seed of the B scenes (default 42)")
    args = parser.parse_args(argv)
    try:
        manifest = prepare(args.bundle, args.out, args.seed)
    except (OSError, ValueError, KeyError) as error:
        print(f"office48_views: {error!r}" if isinstance(error, KeyError)
              else f"office48_views: {error}", file=sys.stderr)
        return 1
    for obj in manifest["objects"]:
        print(f"office48_views: {obj['name']} ({obj['object_id']}): dev {obj['dev_frames']}, "
              f"eval {obj['eval_frames']}")
    print(f"office48_views: manifest -> {args.out / 'manifest.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
