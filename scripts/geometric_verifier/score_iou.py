"""Evaluate fixed, independently labeled source masks against rendered masks.

Raw scores are always computed first. Ignore masks are read only when explicitly
requested, with provenance declaring manual annotation from source RGB alone.
"""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from diagnose_masks import COLORS
from mask_utils import EXPECTED_FRAMES, EXPECTED_SIZE, read_mask
from component_paths import DEFAULT_OUTPUT, WORKSPACE, ensure_output_path, resolve_input_path, inventory_path, ARCHIVE_ROOT

DEFINITIONS = {
    "silhouette_iou": "intersection / union",
    "area_ratio": "rendered foreground / source foreground",
    "precision": "intersection / rendered foreground",
    "recall": "intersection / source foreground",
    "dice_coefficient": "2 * intersection / (source foreground + rendered foreground)",
    "centroid_displacement_pixels": "Euclidean distance between foreground pixel-center centroids",
    "centroid_coordinates": "Original raster integer-index centers; x right, y down",
    "bbox_xyxy": "[xmin, ymin, xmax_exclusive, ymax_exclusive]; width=xmax-xmin, height=ymax-ymin",
    "bbox_differences": "Signed rendered minus source; absolute differences also supplied",
    "empty_policy": "One-sided empty: valid IoU 0. Both empty or no evaluated pixels: invalid, excluded from aggregates. Undefined denominators/centroids/bboxes are null, never NaN.",
    "ignore_policy": "Remove explicitly annotated ignore pixels from BOTH masks without cropping or shifting; raw results remain unchanged",
    "correspondence_scope": "Authored instance, frame/camera rows and input hashes verified; source-mask instance correspondence rests on the manual review in Stage 2, not automatic semantic recognition",
}
LIMITATIONS = [
    "The unmodeled teddy bear occludes the real desk in frame 0; the render cannot reproduce this source occlusion.",
    "Manual source labels include some tabletop clutter; source foreground is not a perfectly isolated visible furniture silhouette.",
    "Original desk boundaries, legs and apron differ between reconstruction and source observations.",
    "Scores combine geometry, estimated camera, modeled/unmodeled occlusion and annotation effects; they do not isolate geometry error.",
    "Two views of one desk establish only this baseline's 2D projected agreement, not 3D accuracy, metric scale, hidden geometry, other objects, or generalization.",
]
SCALAR_FIELDS = [
    "intersection_pixels", "union_pixels", "silhouette_iou", "source_foreground_pixels",
    "rendered_foreground_pixels", "area_ratio", "precision", "recall", "dice_coefficient",
    "centroid_displacement_pixels", "centroid_dx_pixels", "centroid_dy_pixels",
    "source_bbox_width_pixels", "source_bbox_height_pixels", "rendered_bbox_width_pixels",
    "rendered_bbox_height_pixels", "bbox_width_difference_pixels", "bbox_height_difference_pixels",
    "bbox_width_absolute_difference_pixels", "bbox_height_absolute_difference_pixels",
    "source_only_pixels", "rendered_only_pixels", "ignored_pixels", "evaluated_pixels",
]


def sha(path):
    digest = hashlib.sha256()
    with resolve_input_path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def binary_array(value, name):
    array = np.asarray(value)
    if array.ndim != 2 or not array.size:
        raise ValueError(f"{name} must be a nonzero-size 2D mask")
    if array.dtype == np.bool_:
        return array
    if array.dtype != np.uint8 or not np.all((array == 0) | (array == 255)):
        raise ValueError(f"{name} must be Boolean or uint8 binary 0/255")
    return array == 255


def mask_geometry(mask):
    y, x = np.nonzero(mask)
    if not len(x):
        return None, None
    return [float(x.mean()), float(y.mean())], [int(x.min()), int(y.min()), int(x.max()) + 1, int(y.max()) + 1]


def score_masks(source, rendered, ignore=None, *, expected_size=None):
    """Pure metrics; input arrays are never mutated. Sizes are (width, height)."""
    source, rendered = binary_array(source, "source"), binary_array(rendered, "rendered")
    if source.shape != rendered.shape:
        raise ValueError("Source/rendered dimensions differ")
    if expected_size is not None and source.shape[::-1] != tuple(expected_size):
        raise ValueError(f"Expected dimensions {tuple(expected_size)}, got {source.shape[::-1]}")
    excluded = np.zeros_like(source) if ignore is None else binary_array(ignore, "ignore")
    if excluded.shape != source.shape:
        raise ValueError("Ignore dimensions differ from source")
    s, r = source & ~excluded, rendered & ~excluded
    sa, ra = int(s.sum()), int(r.sum())
    intersection, union = int((s & r).sum()), int((s | r).sum())
    evaluated = int((~excluded).sum())
    sc, sb = mask_geometry(s)
    rc, rb = mask_geometry(r)
    dx, dy = (rc[0] - sc[0], rc[1] - sc[1]) if sc is not None and rc is not None else (None, None)
    sw, sh = (sb[2] - sb[0], sb[3] - sb[1]) if sb else (None, None)
    rw, rh = (rb[2] - rb[0], rb[3] - rb[1]) if rb else (None, None)
    dw, dh = (rw - sw, rh - sh) if sb and rb else (None, None)
    return {
        "valid": union > 0 and evaluated > 0,
        "invalid_reason": "no_evaluated_pixels" if not evaluated else ("empty_union" if not union else None),
        "image_size_wh": list(source.shape[::-1]),
        "intersection_pixels": intersection, "union_pixels": union,
        "silhouette_iou": intersection / union if union else None,
        "source_foreground_pixels": sa, "rendered_foreground_pixels": ra,
        "area_ratio": ra / sa if sa else None,
        "precision": intersection / ra if ra else None,
        "recall": intersection / sa if sa else None,
        "dice_coefficient": 2 * intersection / (sa + ra) if sa + ra else None,
        "source_only_pixels": sa - intersection, "rendered_only_pixels": ra - intersection,
        "source_centroid_xy": sc, "rendered_centroid_xy": rc,
        "centroid_dx_pixels": dx, "centroid_dy_pixels": dy,
        "centroid_displacement_pixels": float(np.hypot(dx, dy)) if dx is not None else None,
        "source_bbox_xyxy": sb, "rendered_bbox_xyxy": rb,
        "source_bbox_width_pixels": sw, "source_bbox_height_pixels": sh,
        "rendered_bbox_width_pixels": rw, "rendered_bbox_height_pixels": rh,
        "bbox_width_difference_pixels": dw, "bbox_height_difference_pixels": dh,
        "bbox_width_absolute_difference_pixels": abs(dw) if dw is not None else None,
        "bbox_height_absolute_difference_pixels": abs(dh) if dh is not None else None,
        "ignored_pixels": int(excluded.sum()), "evaluated_pixels": evaluated,
        "source_foreground_pixels_before_ignore": int(source.sum()),
        "rendered_foreground_pixels_before_ignore": int(rendered.sum()),
    }


def aggregate_metrics(views):
    valid = [v for v in views if v["valid"]]
    intersection = sum(v["intersection_pixels"] for v in valid)
    union = sum(v["union_pixels"] for v in valid)
    return {
        "equal_view_mean_iou": sum(v["silhouette_iou"] for v in valid) / len(valid) if valid else None,
        "minimum_view_iou": min(v["silhouette_iou"] for v in valid) if valid else None,
        "pooled_intersection_over_union": intersection / union if union else None,
        "pooled_intersection_pixels": intersection, "pooled_union_pixels": union,
        "valid_view_count": len(valid), "invalid_view_count": len(views) - len(valid),
        "aggregation_policy": "Valid requested views only; equal mean weights views equally; pooled IoU weights by union area",
    }


def validate_frame_ids(frames):
    if any(type(f) is not int for f in frames) or len(set(frames)) != len(frames):
        raise ValueError("Frame IDs must be unique integers")
    if set(frames) != set(EXPECTED_FRAMES):
        raise ValueError("This experiment requires exactly frames 0 and 193")


def remember(path, hashes):
    path = resolve_input_path(path)
    digest = sha(path)
    key = str(path)
    if key in hashes and hashes[key] != digest:
        raise ValueError(f"Input changed while scoring: {path}")
    hashes[key] = digest
    return digest


def load_json(path, hashes):
    remember(path, hashes)
    return json.loads(resolve_input_path(path).read_text())


def validate_view_provenance(root, view, report, diagnostic, cameras, object_id, hashes):
    """Verify source/frame binding and authored render identity, not pixel semantics."""
    frame = view["source_frame"]
    stem = f"{frame:06d}"
    def require(condition, message):
        if not condition:
            raise ValueError(message)
    require(view["image"] == f"source_frames/{stem}.png", "Source-image/frame filename mismatch")
    require(report["source_frame"] == frame == report["camera"]["source_frame"] == diagnostic["source_frame"], "Frame IDs disagree")
    require(type(view["array_slot"]) is int and view["array_slot"] >= 0
            and view["array_slot"] == report["source_rgb_array_slot"], "Source RGB slots disagree")
    require(report["authored_instance_id"] == object_id == report["root_name"], "Rendered object correspondence mismatch")
    expected = {object_id + " " + p for p in ["top", "apron", "leg", "leg.001", "leg.002", "leg.003"]}
    require({c["name"] for c in report["target_components"]} == expected
            and len(report["target_components"]) == 6
            and all(c["target"] for c in report["target_components"])
            and sum(c["triangles"] for c in report["target_components"]) == 1128, "Wrong six target components")
    require(Path(report["scene"]).name == "whitebox_v6.blend", "Wrong baseline scene revision")
    require(report["image_size_wh"] == list(EXPECTED_SIZE), "Wrong rendered raster metadata")
    require(report["mask"] == f"rendered_masks/{stem}.png", "Rendered-mask/frame filename mismatch")
    rows = [r for r in cameras["frames"] if r["source_frame"] == frame]
    require(len(rows) == 1 and view["camera"] == rows[0], "Prepared camera/source-frame mapping mismatch")
    row = rows[0]
    require(np.array_equal(report["camera"]["c2w_opencv"], row["c2w"])
            and np.array_equal(report["camera"]["K_integer_centers"], row["intrinsics"])
            and report["camera"]["timestamp_seconds"] == row["timestamp_seconds"], "Render camera differs from prepared camera")
    require(remember(root / view["image"], hashes) == view["image_sha256"], "Source RGB differs from prepared pixels")
    require(remember(root / "source_masks" / f"{stem}.png", hashes) == diagnostic["source_mask_sha256"], "Manual mask differs from reviewed Stage 2 annotation")
    require(remember(root / report["mask"], hashes) == report["mask_sha256"] == diagnostic["rendered_mask_sha256"], "Rendered mask differs from Stage 2 receipt")
    require(remember(report["scene"], hashes) == report["scene_sha256_before"] == report["scene_sha256_after"], "Scene file differs from rendered geometry")


def read_ignore_manifest(directory, object_id, frames, root, hashes):
    """A declaration can document provenance; it cannot prove human independence."""
    directory = Path(directory).resolve()
    manifest = load_json(directory / "annotations.json", hashes)
    if (manifest.get("object_id") != object_id
            or manifest.get("annotation_source") != "manual_source_rgb"
            or manifest.get("derived_from_rendered_mismatches") is not False):
        raise ValueError("Ignore annotations must declare the same object, manual_source_rgb, and derived_from_rendered_mismatches=false")
    rows = manifest["views"]
    validate_frame_ids([v["source_frame"] for v in rows])
    mapping = {v["source_frame"]: v for v in rows}
    for frame in frames:
        row, name = mapping[frame], f"{frame:06d}.png"
        if row["mask"] != name or row["source_image_sha256"] != remember(root / "source_frames" / name, hashes):
            raise ValueError("Ignore mask/source-frame provenance mismatch")
        if remember(directory / name, hashes) != row["mask_sha256"]:
            raise ValueError("Ignore mask hash mismatch")
    return directory, manifest


def comparison_panel(rgb, source, rendered, metrics, object_id, path):
    """Four native-resolution tiles; all titles and legend lie outside image pixels."""
    width, height = EXPECTED_SIZE
    margin, gap, title_height, header = 20, 16, 32, 95
    panel = Image.new("RGB", (1204, 1108), (242, 245, 243))
    draw = ImageDraw.Draw(panel)
    def font(size):
        try:
            return ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", size)
        except OSError:
            return ImageFont.load_default()
    title_font, text_font = font(24), font(18)
    frame = metrics["frame_id"]
    draw.text((margin, 15), f"EXP-002 v6  /  {object_id}  /  frame {frame:06d}", fill=(22, 50, 39), font=title_font)
    iou = f"{metrics['silhouette_iou']:.6f} ({metrics['silhouette_iou']:.2%})" if metrics.get("silhouette_iou") is not None else "undefined"
    ratio = f"{metrics['area_ratio']:.6f}" if metrics.get("area_ratio") is not None else "undefined"
    draw.text((margin, 52), f"Raw silhouette IoU: {iou}     Area ratio (rendered/source): {ratio}", fill=(40, 58, 48), font=text_font)
    rgba = np.asarray(rgb).astype(float).copy()
    regions = {"source_only": source & ~rendered, "rendered_only": rendered & ~source, "intersection": source & rendered}
    for key, region in regions.items():
        rgba[region] = .4 * rgba[region] + .6 * np.asarray(COLORS[key])
    overlay = Image.fromarray(np.rint(rgba).astype(np.uint8))
    tiles = [("1  Source RGB", rgb),
             ("2  Manual source mask", Image.fromarray(source.astype(np.uint8) * 255).convert("RGB")),
             ("3  Blender visible-object mask", Image.fromarray(rendered.astype(np.uint8) * 255).convert("RGB")),
             ("4  Raw mismatch overlay", overlay)]
    for index, (title, image) in enumerate(tiles):
        x = margin + (index % 2) * (width + gap)
        y = header + (index // 2) * (height + title_height + gap)
        draw.text((x, y + 3), title, fill=(30, 50, 39), font=text_font)
        panel.paste(image, (x, y + title_height))
    for x, key, title in [(20, "source_only", "Amber: source only"), (355, "rendered_only", "Magenta: rendered only"), (760, "intersection", "Green: intersection")]:
        draw.rectangle((x, 1070, x + 16, 1086), fill=tuple(COLORS[key]))
        draw.text((x + 25, 1067), title, fill=(30, 50, 39), font=text_font)
    panel.save(path)


def write_csv(path, views):
    geometry = ["source_centroid_x", "source_centroid_y", "rendered_centroid_x", "rendered_centroid_y",
                "source_bbox_xmin", "source_bbox_ymin", "source_bbox_xmax_exclusive", "source_bbox_ymax_exclusive",
                "rendered_bbox_xmin", "rendered_bbox_ymin", "rendered_bbox_xmax_exclusive", "rendered_bbox_ymax_exclusive"]
    fields = ["frame_id", "object_id", "valid", "invalid_reason", *SCALAR_FIELDS, *geometry]
    with Path(path).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for view in views:
            row = {k: view.get(k) for k in fields}
            for name in ["source", "rendered"]:
                for suffix, value in zip(["x", "y"], view.get(name + "_centroid_xy") or [None, None]):
                    row[name + "_centroid_" + suffix] = value
                for suffix, value in zip(["xmin", "ymin", "xmax_exclusive", "ymax_exclusive"], view.get(name + "_bbox_xyxy") or [None] * 4):
                    row[name + "_bbox_" + suffix] = value
            writer.writerow(row)


def results_markdown(result):
    def fmt(value, digits=6):
        return "undefined" if value is None else f"{value:.{digits}f}"
    lines = ["# Stage 3: raw multi-view silhouette evaluation", "",
             f"Baseline: EXP-002 v6; object: `{result['object_id']}`; raster: 574 x 434.", "",
             "Camera parameters, furniture geometry, source RGB, source masks, and rendered masks were held fixed. No threshold or geometric pass/fail decision is assigned.", "",
             "| Frame | Intersection | Union | IoU | Source area | Rendered area | R/S area ratio | Precision | Recall | Dice | Centroid distance (px) | Bbox width delta (px) | Bbox height delta (px) |",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for v in result["per_view"]:
        if not v["valid"]:
            lines.append("| " + " | ".join([str(v["frame_id"]), f"invalid: {v['invalid_reason']}", *["undefined"] * 11]) + " |")
            continue
        cells = [str(v["frame_id"]), str(v["intersection_pixels"]), str(v["union_pixels"]), fmt(v["silhouette_iou"]),
                 str(v["source_foreground_pixels"]), str(v["rendered_foreground_pixels"]), fmt(v["area_ratio"]),
                 fmt(v["precision"]), fmt(v["recall"]), fmt(v["dice_coefficient"]), fmt(v["centroid_displacement_pixels"], 3),
                 str(v["bbox_width_difference_pixels"]), str(v["bbox_height_difference_pixels"])]
        lines.append("| " + " | ".join(cells) + " |")
    a = result["aggregate"]
    lines += ["", f"- Equal-view mean IoU: **{fmt(a['equal_view_mean_iou'])}**.",
              f"- Minimum view IoU: **{fmt(a['minimum_view_iou'])}**.",
              f"- Pooled IoU: **{fmt(a['pooled_intersection_over_union'])}** = {a['pooled_intersection_pixels']} / {a['pooled_union_pixels']}.",
              f"- Valid views: {a['valid_view_count']}; invalid views: {a['invalid_view_count']}.", "",
              "## Definitions and validation", ""]
    lines += [f"- **{key}**: {value}" for key, value in DEFINITIONS.items()]
    lines += ["", "Input PNG dimensions, binary values, opacity, filenames, frame IDs, source/camera mappings, authored object ID, six target component names, and Stage 2 input hashes were checked. Source-instance identity is based on the prior visual/manual review; filenames and hashes alone cannot prove semantic identity.",
              "", "## What the measurements establish", "",
              "These are reproducible raw 2D overlap measurements for two selected views of one fixed reconstructed desk against the supplied independent manual labels. Area ratios indicate projected foreground excess or deficit; precision/recall separate those effects. Centroid and bbox differences describe mask extent and position, not a proposed repair.", "",
              "## Confounding factors and limits", ""]
    lines += ["- " + item for item in LIMITATIONS]
    lines += ["", "These measurements do not independently certify 3D shape, camera calibration, physical size, scene correctness, or acceptance. No camera or geometry fitting and no automatic annotation edits were performed.", "", "## Ignore regions", ""]
    optional = result["ignore_evaluation"]
    lines += [optional["explanation"]]
    if optional["status"] == "computed":
        lines += ["", "Declared manually annotated ignore-region results (additional to raw results):", "",
                  "```json", json.dumps(optional["aggregate"], indent=2), "```"]
    lines += ["", "## Reproduce", "", "```bash", "# Run from the repository root",
              "python -B scripts/geometric_verifier/score_iou.py --audit-inputs", "```", "",
              "Run the unit tests with:", "", "```bash",
              "python -B -m unittest discover -s scripts/geometric_verifier -p 'test_score_iou.py' -v", "```", "",
              "Comparison panels contain source RGB, manual source mask, rendered mask, and raw mismatch overlay at native tile resolution. Amber is source-only, magenta rendered-only, and green intersection; labels and metric text are outside all source image tiles.", "",
              f"Input-integrity verification: {result['input_integrity']['status']}; {result['input_integrity']['tracked_files']} directly used files rechecked. Archive audit: {json.dumps(result['input_integrity']['archive_audit'])}.", ""]
    return "\n".join(lines)


def evaluate(root=DEFAULT_OUTPUT, *, object_id="desk_front_1", frames=EXPECTED_FRAMES, ignore_dir=None, audit=False):
    root = Path(root).resolve()
    ensure_output_path(root)
    validate_frame_ids(list(frames))
    if object_id != "desk_front_1":
        raise ValueError("This baseline evaluation requires desk_front_1")
    hashes = {}
    manifest = load_json(root / "views.json", hashes)
    if manifest["object_id"] != object_id or manifest["image_size_wh"] != list(EXPECTED_SIZE):
        raise ValueError("Prepared object/raster metadata mismatch")
    validate_frame_ids([v["source_frame"] for v in manifest["views"]])
    camera_path = resolve_input_path(manifest["cameras"])
    cameras = load_json(camera_path, hashes)
    if hashes[str(camera_path)] != manifest["cameras_sha256"]:
        raise ValueError("Camera metadata hash mismatch")
    if cameras["processed_size_wh"] != list(EXPECTED_SIZE):
        raise ValueError("Camera raster mismatch")
    output = root / "evaluation"
    output.mkdir(parents=True, exist_ok=True)
    per_view, arrays = [], {}
    for frame in frames:
        base = {"frame_id": frame, "object_id": object_id}
        try:
            view = next(v for v in manifest["views"] if v["source_frame"] == frame)
            report = load_json(root / "render_reports" / f"{frame:06d}.json", hashes)
            diagnostic = load_json(root / "overlays" / f"{frame:06d}.json", hashes)
            validate_view_provenance(root, view, report, diagnostic, cameras, object_id, hashes)
            if report["cameras_sha256"] != manifest["cameras_sha256"]:
                raise ValueError("Rendered camera hash mismatch")
            s, _ = read_mask(root / "source_masks" / f"{frame:06d}.png", allow_empty=True)
            r, _ = read_mask(root / "rendered_masks" / f"{frame:06d}.png", allow_empty=True)
            with Image.open(root / view["image"]) as source_rgb:
                if source_rgb.size != EXPECTED_SIZE or source_rgb.mode != "RGB":
                    raise ValueError("Source RGB has wrong dimensions or mode")
                rgb = source_rgb.copy()
            s, r = np.asarray(s) == 255, np.asarray(r) == 255
            metrics = {**base, **score_masks(s, r, expected_size=EXPECTED_SIZE), "provenance_validated": True,
                       "source_rgb_array_slot": view["array_slot"],
                       "comparison_panel": f"comparison_{frame:06d}.png"}
            arrays[frame] = (s, r)
            comparison_panel(rgb, s, r, metrics, object_id, output / metrics["comparison_panel"])
        except (ValueError, KeyError, OSError, StopIteration) as exc:
            metrics = {**base, "valid": False, "invalid_reason": "input_validation_error", "error": str(exc)}
            (output / f"comparison_{frame:06d}.png").unlink(missing_ok=True)
        per_view.append(metrics)

    optional = {"status": "not_computed", "explanation": "No independently annotated ignore masks were supplied. Only raw IoU is reported; no occlusion-aware score was fabricated."}
    if ignore_dir is not None:
        try:
            directory, ignore_manifest = read_ignore_manifest(ignore_dir, object_id, frames, root, hashes)
            ignored_views = []
            for frame in frames:
                if frame not in arrays:
                    ignored_views.append({"frame_id": frame, "object_id": object_id, "valid": False, "invalid_reason": "raw_input_invalid"})
                    continue
                ignore_image, _ = read_mask(directory / f"{frame:06d}.png", allow_empty=True)
                ignored_views.append({"frame_id": frame, "object_id": object_id,
                                      **score_masks(*arrays[frame], ignore=np.asarray(ignore_image) == 255, expected_size=EXPECTED_SIZE)})
            optional = {"status": "computed", "explanation": "Additional scores use explicitly supplied ignore masks declared manually drawn from source RGB. Provenance declarations were checked; human independence cannot be proved from bitmap data.",
                        "manifest": str(directory / "annotations.json"), "per_view": ignored_views,
                        "aggregate": aggregate_metrics(ignored_views)}
        except (KeyError, ValueError, OSError) as exc:
            optional = {"status": "invalid", "explanation": f"Requested ignore evaluation was not computed: {exc}"}

    changed = [name for name, digest in hashes.items() if not Path(name).is_file() or sha(name) != digest]
    archive_audit = {"status": "not_requested"}
    if audit:
        snapshot = json.loads((root / "stage2_input_hashes.json").read_text())
        altered = [name for name, previous in snapshot.items()
                   if not inventory_path(name).is_file() or sha(inventory_path(name)) != previous["sha256"]]
        added = []
        for archive in ["EXP-002-baseline-tum-office-auto/worktree_outputs", "EXP-003-baseline-tum-office-auto-r2/worktree_outputs"]:
            added.extend(str(p.relative_to(ARCHIVE_ROOT)) for p in (ARCHIVE_ROOT / archive).rglob("*")
                         if p.is_file() and str(p.relative_to(ARCHIVE_ROOT)) not in snapshot)
        archive_audit = {"status": "unchanged" if not altered and not added else "changed", "files_checked": len(snapshot),
                         "changed_or_missing": altered, "added_archive_files": added}
    result = {"schema_version": 1, "experiment": root.name, "object_id": object_id,
              "frames": list(frames), "image_size_wh": list(EXPECTED_SIZE), "mode": "raw",
              "per_view": per_view, "aggregate": aggregate_metrics(per_view), "ignore_evaluation": optional,
              "metric_definitions": DEFINITIONS, "potential_confounding_factors": LIMITATIONS,
              "geometric_pass_fail_threshold": None, "geometric_verdict": "not_assigned",
              "input_sha256": hashes,
              "input_integrity": {"status": "unchanged" if not changed else "changed", "tracked_files": len(hashes),
                                  "changed_or_missing": changed, "archive_audit": archive_audit}}
    (output / "metrics.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    write_csv(output / "per_view_metrics.csv", per_view)
    (output / "RESULTS.md").write_text(results_markdown(result))
    for view in per_view:
        print(f"Frame {view['frame_id']}: " + (f"IoU={view['silhouette_iou']:.9f}, area ratio={view['area_ratio']}, centroid distance={view['centroid_displacement_pixels']} px" if view["valid"] else f"invalid ({view['invalid_reason']})"))
    print(json.dumps(result["aggregate"], indent=2))
    print("Ignore evaluation:", optional["status"])
    print("Saved:", output)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--object-id", default="desk_front_1")
    parser.add_argument("--frames", default="0,193")
    parser.add_argument("--ignore-dir", type=Path, help="Explicit independent manual masks plus annotations.json; never inferred")
    parser.add_argument("--audit-inputs", action="store_true")
    args = parser.parse_args()
    try:
        result = evaluate(args.root, object_id=args.object_id, frames=tuple(int(f) for f in args.frames.split(",")),
                          ignore_dir=args.ignore_dir, audit=args.audit_inputs)
    except (ValueError, KeyError, OSError) as exc:
        parser.exit(1, f"Evaluation failed: {exc}\n")
    invalid = result["aggregate"]["invalid_view_count"] or result["ignore_evaluation"]["status"] == "invalid"
    if result["ignore_evaluation"]["status"] == "computed":
        invalid = invalid or result["ignore_evaluation"]["aggregate"]["invalid_view_count"]
    if invalid or result["input_integrity"]["status"] != "unchanged" or result["input_integrity"]["archive_audit"]["status"] == "changed":
        parser.exit(1, "Evaluation files saved, but one or more inputs/views were invalid; inspect metrics.json.\n")


if __name__ == "__main__":
    main()
