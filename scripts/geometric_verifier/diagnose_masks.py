"""Overlay unchanged manual and rendered masks on source RGB; no geometry edits."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from mask_utils import read_mask
from prepare_views import DEFAULT_OUTPUT

COLORS = {"source_only": [255, 180, 0], "rendered_only": [235, 65, 210],
          "intersection": [35, 220, 115]}


def diagnose(root, frames):
    root = Path(root)
    (root / "overlays").mkdir(parents=True, exist_ok=True)
    results = {}
    for frame in frames:
        name = f"{frame:06d}.png"
        source_image, source_count = read_mask(root / "source_masks" / name)
        rendered_image, rendered_count = read_mask(root / "rendered_masks" / name)
        source, rendered = np.asarray(source_image) == 255, np.asarray(rendered_image) == 255
        with Image.open(root / "source_frames" / name) as image:
            if image.size != (574, 434) or image.mode != "RGB":
                raise ValueError("Expected original 574 x 434 source RGB")
            rgb = np.asarray(image).astype(float)
        regions = {"source_only": source & ~rendered, "rendered_only": rendered & ~source,
                   "intersection": source & rendered}
        for key, mask in regions.items():
            rgb[mask] = 0.4 * rgb[mask] + 0.6 * np.asarray(COLORS[key])
        overlay = Image.fromarray(np.rint(rgb).astype(np.uint8))
        draw = ImageDraw.Draw(overlay)
        # Keep the diagnostic raster at exactly the original image dimensions.
        # The legend is visual only and never touches either underlying mask.
        draw.rectangle((0, 412, 573, 433), fill=(247, 249, 247))
        for x, key, text in [(7, "source_only", "Source only"),
                             (181, "rendered_only", "Rendered only"),
                             (381, "intersection", "Intersection")]:
            draw.rectangle((x, 418, x + 10, 428), fill=tuple(COLORS[key]))
            draw.text((x + 16, 416), text, fill=(20, 30, 25))
        overlay_path = root / "overlays" / name
        overlay.save(overlay_path)
        results[str(frame)] = {
            "source_frame": frame, "image_size_wh": [574, 434],
            "source_foreground_pixels": source_count, "rendered_foreground_pixels": rendered_count,
            **{key + "_pixels": int(mask.sum()) for key, mask in regions.items()},
            "colors_rgb": COLORS,
            "source_mask_sha256": hashlib.sha256((root / "source_masks" / name).read_bytes()).hexdigest(),
            "rendered_mask_sha256": hashlib.sha256((root / "rendered_masks" / name).read_bytes()).hexdigest(),
            "overlay": str(overlay_path.relative_to(root)),
            "annotation_review": "Plausibly the same desk_front_1 in both views. Some tabletop clutter is included in manual foreground; labels are preserved unchanged.",
            "legend_rows": [412, 433],
        }
        (root / "overlays" / f"{frame:06d}.json").write_text(json.dumps(results[str(frame)], indent=2) + "\n")
        print(f"Frame {frame}: source={source_count}, rendered={rendered_count}, "
              f"intersection={int(regions['intersection'].sum())}; overlay={overlay_path}")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--frames", default="0,193")
    args = parser.parse_args()
    diagnose(args.root, [int(f) for f in args.frames.split(",")])


if __name__ == "__main__":
    main()
