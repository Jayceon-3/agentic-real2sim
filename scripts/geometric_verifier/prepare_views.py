"""Extract cached source RGB using explicit source-frame IDs, without resampling."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

from component_paths import WORKSPACE, BASELINE, DEFAULT_OUTPUT


def prepare(inputs, cameras, out, frames=(0, 193), object_id="desk_front_1"):
    inputs, cameras, out = map(Path, (inputs, cameras, out))
    camera_data = json.loads(cameras.read_text())
    if camera_data["processed_size_wh"] != [574, 434]:
        raise ValueError("Expected camera resolution 574 x 434")
    if len(set(frames)) != len(frames):
        raise ValueError("Requested source-frame IDs must be unique")
    selected = []
    with np.load(inputs, allow_pickle=False) as archive:
        ids, rgb = archive["frame_indices"], archive["rgb"]
        if ids.ndim != 1 or len(set(ids.tolist())) != len(ids):
            raise ValueError("frame_indices must be a unique one-dimensional mapping")
        if rgb.shape != (len(ids), 434, 574, 3) or rgb.dtype != np.uint8:
            raise ValueError("Expected uint8 RGB with shape (N, 434, 574, 3)")
        for frame in frames:
            slots = np.flatnonzero(ids == frame)
            rows = [r for r in camera_data["frames"] if r["source_frame"] == frame]
            if len(slots) != 1 or len(rows) != 1:
                raise ValueError(f"Frame {frame} needs exactly one RGB and camera match")
            slot = int(slots[0])
            timestamp = float(archive["timestamps_seconds"][slot])
            if abs(timestamp - rows[0]["timestamp_seconds"]) > 1e-8:
                raise ValueError(f"RGB/camera timestamp mismatch for frame {frame}")
            selected.append((frame, slot, rgb[slot].copy(), rows[0]))

    # Refuse to replace conflicting annotations or source images on a repeated run.
    for frame, _, pixels, _ in selected:
        destination = out / "source_frames" / f"{frame:06d}.png"
        if destination.exists():
            with Image.open(destination) as existing:
                if existing.mode != "RGB" or not np.array_equal(np.asarray(existing), pixels):
                    raise ValueError(f"Refusing to replace different image: {destination}")

    (out / "source_frames").mkdir(parents=True, exist_ok=True)
    views = []
    for frame, slot, pixels, camera in selected:
        name = f"source_frames/{frame:06d}.png"
        destination = out / name
        if not destination.exists():
            Image.fromarray(pixels).save(destination)
        # Check encoded PNG pixels, not only the array selected before encoding.
        with Image.open(destination) as saved:
            if not np.array_equal(np.asarray(saved), pixels):
                raise ValueError(f"PNG round-trip changed pixels: {destination}")
        views.append({"source_frame": frame, "array_slot": slot, "image": name,
                      "image_sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
                      "camera": camera})
        print(f"Frame {frame}: slot {slot} -> {destination} (574 x 434, exact RGB)")
    manifest = {
        "schema_version": 1, "object_id": object_id, "image_size_wh": [574, 434],
        "inputs": str(inputs.resolve()), "cameras": str(cameras.resolve()),
        "inputs_sha256": hashlib.sha256(inputs.read_bytes()).hexdigest(),
        "cameras_sha256": hashlib.sha256(cameras.read_bytes()).hexdigest(),
        "pixel_policy": "Exact cached RGB; no crop, resize, or coordinate conversion",
        "annotation_policy": "Manual visible-instance polygons from source RGB only",
        "views": views,
    }
    manifest_path = out / "views.json"
    encoded = json.dumps(manifest, indent=2) + "\n"
    if not manifest_path.exists() or manifest_path.read_text() != encoded:
        manifest_path.write_text(encoded)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, default=BASELINE / "runs/tum_office/reference32/pi3x/inputs.npz")
    parser.add_argument("--cameras", type=Path, default=BASELINE / "runs/tum_office/reference32/alignment/cameras.json")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--frames", default="0,193")
    parser.add_argument("--object-id", default="desk_front_1")
    args = parser.parse_args()
    try:
        prepare(args.inputs, args.cameras, args.out,
                tuple(int(f) for f in args.frames.split(",")), args.object_id)
    except (ValueError, KeyError, OSError) as exc:
        parser.exit(1, f"Extraction failed: {exc}\n")


if __name__ == "__main__":
    main()
