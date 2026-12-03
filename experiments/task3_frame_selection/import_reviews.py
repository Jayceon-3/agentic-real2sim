"""Convert Direction 1 review directories for the team's TUM clip to a selector manifest."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path


CLIP_SHA = "fd88747b3c22929e58c9e7a319902cefabe6bfe81229300605c9671296467973"
MAP_SHA = "f4f932aff3a35a6f801118673690f8964f228278f51f3fc88f30f5e0dc12f2f4"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def import_reviews(frame_map, object_id, reviews, output):
    mapping = frame_map.read_bytes()
    if digest(mapping) != MAP_SHA:
        raise ValueError("Supply the original frame map from the team's videos.zip")
    stamps = {row["video_frame"]: Path(row["file"]).stem
              for row in json.loads(mapping)["frames"]}
    rows = {}
    for directory in reviews:
        metadata = (directory / "source.json").read_bytes()
        source = json.loads(metadata)
        receipt = json.loads((directory / "review.json").read_bytes())
        mask = directory / "mask.png"
        if (digest(metadata) != receipt["source_metadata_sha256"]
                or digest(mask.read_bytes()) != receipt["mask_sha256"]
                or source["mask_sha256"] != receipt["mask_sha256"]
                or source["image_sha256"] != receipt["image_sha256"]
                or source["selected_variant"] != receipt["variant"]):
            raise ValueError(f"Review files disagree in {directory}")
        if (source["id"] != object_id or source["source_sha256"] != CLIP_SHA
                or source["mask_review"] != "human_visual_review"):
            raise ValueError(f"Unexpected object, video or review status in {directory}")
        frame = source["source_frame"]
        if type(frame) is not int or frame not in stamps or frame in rows:
            raise ValueError(f"Invalid or duplicate clip frame {frame} in {directory}")
        rows[frame] = os.path.relpath(mask.resolve(), output.parent.resolve())
    with output.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("timestamp", "mask"))
        writer.writerows((stamps[i], rows[i]) for i in sorted(rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frame_map", type=Path)
    parser.add_argument("object_id", help="Shared Direction 1 object ID across candidate cases")
    parser.add_argument("output", type=Path, help="New manifest CSV")
    parser.add_argument("reviews", type=Path, nargs="+", help="Selected review-mask stage directories")
    args = parser.parse_args()
    import_reviews(args.frame_map, args.object_id, args.reviews, args.output)
