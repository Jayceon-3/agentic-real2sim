# EXP-002 v6 geometric verifier: compact development evidence

This folder contains a curated Task 2 measurement subset, not the original AHa-3D
archive or a new unattended `EXP-*` run. Original source frames, manual masks,
Blender geometry, camera caches, per-render matrices, raw logs and full inventories
remain external to Git: the baseline archives follow the team's shared-storage
protocol, and the complete verifier bundle remains in the contributor's local
workspace. Shared upload of that bundle has not been verified. See the [experiment protocol](../../README.md)
and [tool guide](../../../scripts/geometric_verifier/README.md).

## Scope and provenance

- Baseline: original EXP-002 v6, `desk_front_1`, source frames 0 and 193.
- Raster: 574 x 434. Source masks are independent human annotations.
- Renderer: Blender 5.3.0 evaluated meshes, deterministic CPU first-hit BVH;
  six target components, all 88 scene meshes retained as occluders.
- Controlled pivot: original bottom-center, approximately (0.642, 0.918, 0).
- Translation is world X in **Blender scene units**: absolute reconstruction scale
  is uncalibrated despite Blender's metric display setting.
- The original archives are not edited. No Pi3X/SAM3/SAM 3D Objects or original
  AHa-3D agent run is performed by this component.

`artifact_manifest.json` records each included evidence file's source-relative
artifact path, original SHA-256 and byte count. Those selected CSV/JSON/PNG files
are copied byte-for-byte from the completed local experiments. `summary.json` is
explicitly a **derived** compact summary; it omits workstation-specific paths and
the full raw run packet rather than modifying its recorded provenance. Complete
original evidence is still stored externally as
`verifier_outputs/exp002-v6-desk_front_1/`.

## Actual raw-source measurements

| Frame | Intersection | Union | IoU | Rendered/source area | Precision | Recall | Centroid distance (px) |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0 | 55,820 | 74,557 | 0.748689 | 1.177887 | 0.791627 | 0.932447 | 18.811 |
| 193 | 31,668 | 41,346 | 0.765927 | 0.854183 | 0.941491 | 0.804205 | 13.268 |

Equal-view mean IoU is 0.757308; pooled IoU is 0.754838. These measure projected
agreement with the supplied labels, not certified 3D accuracy or acceptance.

The [frame 0 comparison](figures/comparison_000000.png) and
[frame 193 comparison](figures/comparison_000193.png) show RGB, both masks and
mismatch overlays: amber source-only, magenta rendered-only, green intersection.
No ignore regions were fabricated or used.

## Controlled sensitivity

Scale [0.8,0.9,1.0,1.1,1.2], world-X translation [-0.2,-0.1,0,0.1,0.2], and
world-Z rotation [-20,-10,0,10,20] each vary one parameter at a time. Every case
starts from original v6 and is repeated twice (60 view renders total). Identity
cases reproduce baseline PNG bytes. Synthetic tests use unchanged Blender masks
as references; real-source comparisons use the human masks. These protocols are
explicitly separate in `sensitivity_results.csv` and `summary.json`.

| Example | Synthetic mean IoU | Real-source mean IoU | Real-source delta |
|---|---:|---:|---:|
| Identity | 1.000000 | 0.757308 | 0 |
| Scale 0.8 | 0.532624 | 0.447949 | -0.309359 |
| World X -0.1 | 0.819199 | 0.707871 | -0.049436 |
| World Z +20 degrees | 0.690811 | 0.579924 | -0.177383 |

All 12 nonzero interventions changed pixels in both selected views. All tested
real-source IoUs decreased; this is observed, not assumed for future geometries.
Curves: [scale](figures/scale_vs_iou.png),
[translation](figures/translation_vs_iou.png), [rotation](figures/rotation_vs_iou.png).

## Exploratory detection and limitations

The three identity configurations are one unique unchanged geometry. Detection
accounting therefore uses **12 related positives and one unique negative**, not
15 independent geometries or 60 independent samples. With a development-only
mean synthetic IoU <0.90 rule, TP=12, FP=0, TN=1, FN=0. Frame 0 alone misses one
case at that cutoff. These counts cannot calibrate false-alarm rates or establish
generalization from one scene/object and two development views.

[Threshold examples](figures/development_thresholds.png),
[feature overlap](figures/feature_overlap.png), `development_thresholds.csv`, and
`metric_profiles.csv` show the exploratory analysis. Low IoU does not establish
scale, position or rotation as a cause. `feedback.json` has 26 records: scoped
synthetic detection decisions and uncertain real-source quality judgments. The
contract is [feedback.schema.json](../../../scripts/geometric_verifier/feedback.schema.json).
No trained detector, calibrated confidence, deployable acceptance threshold,
repair, or tool switching is claimed.

The teddy bear occludes the real desk in frame 0 but is absent from the model;
manual source labels also include some tabletop clutter. Camera estimation,
visibility, desk boundaries/legs/apron and annotation policy confound raw scores.
Held-out evaluation needs independent scene/object groups, additional viewpoints,
smaller and combined interventions, nuisance-only negatives, and independently
defined quality labels or geometric tolerances. Keep all variants/views of a
scene/object in the same split and reserve untouched calibration/test data.

## Reproduction

Install this component's dependencies and configure external inputs using the
[tool guide](../../../scripts/geometric_verifier/README.md). Full local outputs
go to ignored `outputs/geometric-verifier/`; do not add them or the original
archives to Git. Unit tests use synthetic fixtures and need no dataset. A fresh
clone cannot run historical artifact tests until the external bundle is supplied.

The original implementation passed 49 tests. Repository integration adds path
resolution tests and validates the relocated commands in a fresh clone; see the
[integration verification record](INTEGRATION.md) for the actual executed checks. Evidence above
retains the original completed measurements rather than silently replacing them
with the integration smoke run.
