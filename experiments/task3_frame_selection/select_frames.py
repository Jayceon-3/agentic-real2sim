"""Sample a TUM RGB sequence and optionally rank views of one masked object."""
import argparse
import bisect
import csv
import math
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import numpy as np
from PIL import Image, ImageDraw


def read_frames(dataset):
    frames = {}
    for line in (dataset / "rgb.txt").read_text().splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            stamp, path = line.split(maxsplit=1)
            if stamp in frames:
                raise ValueError(f"Duplicate RGB timestamp: {stamp}")
            frames[stamp] = dataset / path
    if not frames:
        raise ValueError("Empty RGB index")
    return frames


def sample(stamps, start, end, interval):
    times = [float(s) - float(stamps[0]) for s in stamps]
    if end is None:
        end = math.nextafter(times[-1], math.inf)
    if not (0 <= start < end and interval > 0 and
            all(map(math.isfinite, [start, end, interval]))):
        raise ValueError("Expected finite seconds, 0 <= start < end and interval > 0")
    lo, hi = bisect.bisect_left(times, start), bisect.bisect_left(times, end)
    selected = []
    # Iterate over frames, so even intervals below the camera period stay cheap.
    for i in range(lo, hi):
        left = start if i == lo else (times[i - 1] + times[i]) / 2
        right = end if i == hi - 1 else (times[i] + times[i + 1]) / 2
        k = 0 if i == lo else math.floor((left - start) / interval) + 1
        target = start + k * interval
        if target < end and target <= right:
            selected.append(stamps[i])
    return selected


def read_manifest(path, frames):
    masks = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not {"timestamp", "mask"} <= set(reader.fieldnames or []):
            raise ValueError("Manifest needs timestamp,mask columns")
        for row in reader:
            stamp = row["timestamp"].strip()
            if stamp not in frames or stamp in masks:
                raise ValueError(f"Unknown or duplicate timestamp: {stamp}")
            name = row["mask"].strip()
            masks[stamp] = path.parent / name if name else None
    return masks


def measure(gray, mask_path):
    if mask_path is None or not mask_path.is_file():
        return {"status": "missing_mask"}, None
    raw = cv2.imread(str(mask_path), cv2.IMREAD_UNCHANGED)
    if raw is None or raw.shape != gray.shape:
        return {"status": "unreadable_or_wrong_shape"}, None
    if not set(np.unique(raw)).issubset({0, 1, 255}) or (1 in raw and 255 in raw):
        return {"status": "expected_binary_mask"}, None
    mask = (raw > 0).astype(np.uint8)
    pixels = int(mask.sum())
    edge = bool(mask[0].any() or mask[-1].any() or mask[:, 0].any() or mask[:, -1].any())
    result = dict(area_fraction=pixels / mask.size, touches_edge=edge)
    interior = cv2.erode(mask, np.ones((3, 3), np.uint8),
                         borderType=cv2.BORDER_CONSTANT, borderValue=0).astype(bool)
    if interior.sum() < 9:
        result["status"] = "small_interior" if pixels else "empty_mask"
    else:
        values = cv2.Laplacian(gray, cv2.CV_64F)[interior]
        result.update(status="ok", sharpness=float(values.var()))
    return result, mask


def rank(rows):
    valid = [r for r in rows if r["status"] == "ok"]
    for key in ["area_fraction", "sharpness"]:
        values = sorted(r[key] for r in valid)
        for row in valid:
            lo = bisect.bisect_left(values, row[key])
            hi = bisect.bisect_right(values, row[key])
            row[key + "_percentile"] = (lo + hi - 1) / (2 * (len(valid) - 1)) if len(valid) > 1 else 0.5
    for row in valid:
        row["score"] = (row["area_fraction_percentile"] + row["sharpness_percentile"]) / 2
    ordered = sorted(valid, key=lambda r: (-r["score"], r["frame_id"]))
    for i, row in enumerate(ordered, 1):
        row["rank"] = i
    return ordered


def sheet(rows, previews, path, title):
    cols = min(4, len(rows))
    canvas = Image.new("RGB", (240 * cols, 30 + 220 * math.ceil(len(rows) / cols)), "white")
    draw = ImageDraw.Draw(canvas)
    draw.text((6, 7), title, fill="black")
    for i, row in enumerate(rows):
        x, y = i % cols * 240, 30 + i // cols * 220
        canvas.paste(previews[row["timestamp"]], (x, y))
        draw.text((x + 3, y + 181), f'#{row["frame_id"]}  {row["timestamp"]}', fill="black")
        label = f'{row["seconds"]:.2f}s   {row["status"]}'
        if "rank" in row:
            label += f'   rank {row["rank"]}   {row["score"]:.2f}'
        draw.text((x + 3, y + 198), label, fill="black")
    canvas.save(path)


def run(args):
    frames = read_frames(args.dataset)
    stamps = sorted(frames, key=float)
    masks = {}
    if args.manifest:
        if any(v is not None for v in (args.start, args.end, args.interval)):
            raise ValueError("Use either an exact manifest or time sampling")
        masks = read_manifest(args.manifest, frames)
        selected = sorted(masks, key=float)
    else:
        selected = sample(stamps, args.start or 0, args.end, 1 if args.interval is None else args.interval)
    if not selected:
        raise ValueError("No candidate frames in the requested input")
    if args.output.exists():
        raise ValueError("Choose a new output directory")
    ids = {stamp: i for i, stamp in enumerate(stamps)}
    rows, previews = [], {}
    for stamp in selected:
        image = cv2.imread(str(frames[stamp]))
        if image is None:
            raise ValueError(f"Cannot read RGB frame {stamp}")
        mask_path = masks.get(stamp)
        row = dict(frame_id=ids[stamp], timestamp=stamp, seconds=float(stamp)-float(stamps[0]),
                   rgb=str(frames[stamp].resolve()), mask=str(mask_path.resolve()) if mask_path else "",
                   status="sampled")
        if args.manifest:
            metrics, mask = measure(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), mask_path)
            row.update(metrics)
            if mask is not None:
                contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
                cv2.drawContours(image, contours, -1, (0, 255, 0), 2)
        preview = Image.fromarray(cv2.cvtColor(image, cv2.COLOR_BGR2RGB))
        preview.thumbnail((240, 180))
        previews[stamp] = preview
        rows.append(row)
    ordered = rank(rows)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output.parent) as temp:
        staging = Path(temp) / "result"
        staging.mkdir()
        fields = "frame_id timestamp seconds rgb mask status area_fraction sharpness touches_edge area_fraction_percentile sharpness_percentile score rank".split()
        with (staging / "candidates.csv").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        sheet(rows, previews, staging / "sampled.jpg", args.label + " | chronological")
        if ordered:
            sheet(ordered, previews, staging / "ranked.jpg", args.label + " | ranked")
        staging.rename(args.output)
    print(f"{len(rows)} candidates, {len(ordered)} scored: {args.output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path, help="Directory containing rgb.txt")
    parser.add_argument("output", type=Path, help="New directory for CSV and contact sheets")
    parser.add_argument("--start", type=float, help="Inclusive seconds from first RGB timestamp")
    parser.add_argument("--end", type=float, help="Exclusive seconds from first RGB timestamp")
    parser.add_argument("--interval", type=float, help="Sample spacing in seconds (default 1)")
    parser.add_argument("--manifest", type=Path, help="Exact timestamp,mask CSV for one object. Mask paths relative to CSV.")
    parser.add_argument("--label", default="Candidate frames", help="Contact sheet heading")
    try:
        run(parser.parse_args())
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Error: {exc}\n")
