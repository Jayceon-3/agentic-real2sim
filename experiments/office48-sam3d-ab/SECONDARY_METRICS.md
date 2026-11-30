# Frozen Office48 secondary metrics and cabinet diagnostics

This code adds **post-hoc secondary analysis** to the completed fixed-view A/B
experiment. It does not generate assets, invoke Blender, modify masks, realign
objects or rewrite original Mask IoU records. No new scores are claimed until
the command below is run and the resulting review sheets are inspected.

## Run

Use repository-root Linux/WSL Python with NumPy, Pillow and SciPy. No GPU or
additional model environment is needed. The original two A and six B scenes,
24 evaluation RGB/mask pairs, original score/render receipts and frozen input
snapshot must be available; compact Git CSV archives alone are insufficient.

```bash
python3 experiments/office48-sam3d-ab/supplement.py \
  --lock outputs/office48-sam3d-ab/frozen-v1/lock.json \
  --a-run outputs/office48-sam3d-ab/a-run-001 \
  --b-run outputs/office48-sam3d-ab/agent-run-001 \
  --out outputs/office48-sam3d-ab/secondary-001
```

Output must be a new directory outside both frozen run directories and the
frozen input directory. Existing destinations are rejected. Preflight binds
both frozen candidate sets, source resources, score/render receipts, all target
scene/placement hashes and evaluation image identities. Render settings must
match. All three prescribed views must occur exactly once per candidate. Each
recomputed Mask IoU must agree with its original per-view score to 1e-12.
Original evidence is checked again after scoring; failures preserve status and
tracebacks under the new output. Run this after finishing code changes, using
one fixed policy rather than trying variants and choosing favorable results.

## Metric definitions

Let G be the reviewed source visible mask, P the saved visible render mask,
and V the non-ignored region. All measurements use the native full raster;
review-sheet crops/resizing are for display only.

- Mask IoU: `TP / (TP + FP + FN)` within V, recomputed only as a consistency
  check against the existing primary outcome.
- Mask precision: `TP / (TP + FP)`, diagnosing extra predicted area.
- Mask recall: `TP / (TP + FN)`, diagnosing missing reference area.
- Boundary IoU: intersection/union of the two **interior boundary bands**.
  Each band is the full mask minus repeated square 3x3 erosion. Zero padding
  makes a target touching the image edge have a boundary there too.

One band width is fixed in source for the whole experiment:
`max(1, round(0.005 * hypot(image_width, image_height)))`, or **7 pixels at
1280 x 720**. It is not proportional to an object's bounding box and is not
retuned per target, seed or method. This is a high-resolution protocol choice;
it is not an optimized hyperparameter or a new preregistered primary metric. For
very thin visible fragments, the band can cover most of the mask; Boundary IoU
then provides limited additional information beyond Mask IoU. It does not remove
occlusion or annotation uncertainty.

The boundary construction follows the authors' [reference implementation](https://github.com/bowenc0221/boundary-iou-api/blob/master/boundary_iou/utils/boundary_utils.py)
using SciPy erosion rather than requiring OpenCV. See the
[Boundary IoU paper](https://openaccess.thecvf.com/content/CVPR2021/html/Cheng_Boundary_IoU_Improving_Object-Centric_Image_Segmentation_Evaluation_CVPR_2021_paper.html).
Only the band/measure construction is used; this is not COCO Boundary AP/PQ.

Ignore policy: Mask IoU/precision/recall exclude ignored pixels exactly as the
primary scorer. Boundary bands are computed before removing ignore pixels;
boundary comparison additionally excludes a band-width neighborhood of ignored
pixels. This prevents unknown/ignored labels from introducing apparent edges.
It preserves the physical image border. The policy is identical for A and B.

Empty policy: no valid reference foreground rejects a view. An empty prediction
has Mask IoU/recall zero and precision undefined (`null` in JSON, blank in CSV).
An empty evaluable boundary union has undefined Boundary IoU. Undefined view
values propagate to asset/group means, with explicit defined-count fields;
they are never silently dropped or set to perfect scores.

Aggregation preserves the existing hierarchy: equal mean over three views per
asset, then mean/sample SD over the three B seeds. A has one asset and no sample
SD. TP/FP/FN are not pooled across frames to replace the primary macro average.
Seeds, frames and additional metrics do not create independent room samples or
establish statistical significance.

## Cabinet diagnosis and output files

| Output | Purpose |
| --- | --- |
| `protocol.json` | Status, fixed conventions and hashes of code, source lock, frozen selections and source receipts |
| `per_view.csv` | 24 view rows: all metrics plus TP/FP/FN, visible pixels, boundary and mask diagnostics |
| `per_asset.csv` | Eight asset means and defined-view counts |
| `summary.csv` | Four object/method groups, seed SD and defined-asset counts |
| `comparison.csv` | A/B differences for all four metrics; higher is better |
| `results.json` | Structured copy of the numeric tables, with nulls preserved |
| `cabinet_diagnostics.csv`, `.json` | All 12 cabinet rows, diagnostic context and limits |
| `review/*.jpg` | Eight sheets, each containing source, render, mask errors and boundary errors for three views |
| `README.md` | Generated secondary-results table and interpretation boundaries |

Cabinet diagnostic fields include reference visible pixels/fraction of image,
8-connected component count, bounding box/fill, predicted area and false positives
outside the reference bounding box. The `small_visible_region` flag uses a fixed
0.5% of full-image area threshold as an audit hint. It never excludes a view.
Boundary union/counts expose cases where only a small evaluable contour remains.

These are **visibility and error-location observations**, not an estimated true
occlusion percentage. Component count can reflect occlusion or annotation;
false positives can reflect shape, pose, camera or occluder mismatch. Visible
masks alone do not identify the cause. Full target shape behind furniture is
not available as ground truth. Do not score an isolated target render against
these visible-only source masks as a new accuracy result.

After running, manually inspect all cabinet sheets, including source frame 210.
Record plausible explanations and uncertainty without modifying the frozen
experiment. Report secondary results even if they disagree with Mask IoU. Do
not claim that a table or generated sheet itself establishes visual acceptance.

## Validation

```bash
python3 -m unittest discover \
  -s experiments/office48-sam3d-ab/tests -p 'test_*.py'
```

Tests use known overlaps, image-border and hole contours, an independent
chessboard-distance boundary oracle, ignore neighborhoods, empty masks,
undefined aggregation, tampered/missing evidence and a synthetic complete
8-asset/24-view batch. The batch check verifies original fixture bytes remain
unchanged. These tests do not substitute for reviewing the real secondary output.
