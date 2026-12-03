# Fixed-original A condition

A reuses the original code-authored cabinet and entrance-side guest chair in
`furnished-v006/room.blend`. No SAM generation, asset search, mesh editing or
new whole-room authoring occurs. Each target receives the same post-asset
placement optimization as B. A has one fixed asset per object; B has three
SAM seeds. This is a staged object comparison, not independent end-to-end
agent runs. Existing B results and all original input files remain frozen.

## Runtime and directories

Run from the repository root with Linux/WSL Python (NumPy, Pillow and SciPy),
`g++`, and the configured Blender installation. Blender needs NumPy and the
existing AHa-3D checkout, but does not need SciPy. Use the same CUDA hardware
and render settings as B for the final comparison. The B production run used
Blender 5.2.1 LTS and an NVIDIA T550 Laptop GPU; document any runtime mismatch.
The launcher converts script/run paths for Windows Blender invoked from WSL.
The Linux rasterizer `.so` is used only by Linux Python, never by Blender.

```bash
export AROOT="$PWD/outputs/office48-sam3d-ab/a-run-001"
export ALOCK="$PWD/outputs/office48-sam3d-ab/frozen-v1/lock.json"
export BLENDER_BIN='/mnt/e/Blender Foundation/Blender 5.2/blender.exe'
# On Linux, set BLENDER_BIN to the configured native Blender executable instead.

python3 experiments/office48-sam3d-ab/a.py init \
  --run "$AROOT" --lock "$ALOCK" --device CUDA
python3 experiments/office48-sam3d-ab/a.py prepare \
  --run "$AROOT" --blender "$BLENDER_BIN"
python3 experiments/office48-sam3d-ab/a.py align --run "$AROOT"
python3 experiments/office48-sam3d-ab/a.py build \
  --run "$AROOT" --blender "$BLENDER_BIN"
python3 experiments/office48-sam3d-ab/a.py development \
  --run "$AROOT" --blender "$BLENDER_BIN"
```

Use a new run directory for a changed experiment or failed-stage retry. Existing
stage logs, placements, scenes and output directories are rejected rather than
overwritten. Source-code and placement-config hashes are bound at initialization;
finish code changes before initializing a formal run. Never use the code-smoke
directory as a formal A result.

## Placement and unchanged geometry

`prepare` compiles the archived B triangle rasterizer, extracts original evaluated
target triangles and unchanged room occluders, and saves the alignment cameras.
For A, only the coordinate representation is normalized: the original world
bounding-box center is removed and the original expected facing is undone
(cabinet 0 degrees, chair -90 degrees). Mesh data in the saved source is never
changed. This gives A the same -Y native front / Z up convention as the B assets.
Original source-shaped chair/cabinet identity and front must be visually checked.

`a_align.py` is adapted from the selected B search, preserving its numerical
policy: translation bounds +/-0.50 m in X and +/-0.55 m in Y about the common
original target center; relative scale 0.65 to 1.45; upright yaw +/-25 degrees
about cabinet 0 / chair -90; original support height; the same silhouette,
contour, wall and prior terms. Differential evolution uses seed 442, population
7, 24 iterations and the original 150-second callback cutoff, followed by
640-pixel Powell refinement with at most 220 calls. Search widths are 320/640;
final scoring is at 1280 x 720. The same budget limits do not imply identical
call counts or wall times. Search seed 442 is not a new asset-generation seed.

| Object | Alignment source frames | Evaluation source frames |
| --- | --- | --- |
| Cabinet | 240, 270 | 210, 255, 285 |
| Chair | 0, 270 | 30, 195, 240 |

`build` converts the fitted native transform to a world delta and applies it to
the complete original semantic root. It saves two separate scenes, each starting
from the original room. The other target stays at its original position. After
reopening, the code checks target mesh/local-part identity, material assignments,
non-target world transforms and semantic identities. Static placement reports
retain unresolved issues and do not establish dynamics or full-room acceptance.

## Review before freezing

`development` saves three isolated geometry inspection views and two source-camera
RGB/mask pairs per target, then scores the two alignment views. An agent can do
this review; it does not require human placement adjustment. Inspect:

- `review/{cabinet,chair}/{plan,front,side}.png` for object identity and facing.
- `renders/alignment/{cabinet,chair}/source-*-rgb.png` against the corresponding
  frozen source RGB and mask; check that visible silhouettes and occlusions are
  plausible and that no part was distorted.
- `scenes/{cabinet,chair}/target_placement_summary.json` and its detailed placement
  report for collisions, support and unresolved checks.

Complete `review/review.json` only after inspecting the evidence. Set `reviewed`
to true; give a reviewer, the selected scene SHA-256, observations, and an explicit
account of unresolved static issues (use `none` only if appropriate). `evidence`
is a list of existing paths relative to AROOT, including geometry views,
source-camera renders and the static report. Record limitations, including a
failed fit, rather than hiding them or editing evaluation masks. A frozen result
is technically bound evidence, not an automatic quality pass. If development
fails, preserve the attempt and document a new protocol/run; do not tune from
evaluation scores. Original room scale is uncalibrated predicted metres.

```bash
python3 experiments/office48-sam3d-ab/a.py freeze --run "$AROOT"
python3 experiments/office48-sam3d-ab/a.py evaluate \
  --run "$AROOT" --blender "$BLENDER_BIN"
```

Freeze binds both scenes, placements, build reports, review and static diagnostics
before any evaluation. Evaluation rechecks their identities and uses the shared
renderer (32 samples, fixed seed 0, frozen cameras, binary visible Object Index
mask, original occlusion). It saves six evaluation RGB/mask pairs. Evaluation
findings must not trigger changes to these selected placements. The generic
`scene.py` also requires `--a-run AROOT` for A evaluation, preventing an accidental
unfrozen A render through that entry point.

## Comparison and logs

```bash
python3 experiments/office48-sam3d-ab/a.py report --run "$AROOT" \
  --b-scores outputs/office48-sam3d-ab/agent-run-001/metrics/evaluation/*/scores.json
```

The six original B score files are required for a complete A/B table; compact
Git result archives do not substitute for missing run evidence. Without
`--b-scores`, the report is A-only. The shared summarizer checks the input-lock
identity, labels and duplicate candidates. It now defaults to A=1 and B=3;
independent multi-run protocols can explicitly pass `run.py summarize --a-runs`.
A's sample standard deviation is null. Compare each object's three-view A mean
with each B seed and the B mean/std. View/seed combinations are not independent
rooms, and these results do not support a significance or full-pipeline cost claim.

- `summary/summary.csv`: A/B per-object means and scored/planned counts.
- `summary/comparison.json`: B-minus-A differences and comparison scope.
- `metrics/{alignment,evaluation}/`: per-view IoUs and image/report identities.
- `operations.jsonl`, `logs/`, `optimization/*.jsonl`: commands, return codes,
  stage wall times, search calls and failures. Original A authoring cost is not
  measured by this continuation and must not be treated as zero.
- `frozen-candidates.json`, `run.json`, `geometry/export.json`: selection,
  provenance, code/config hashes and coordinate normalization.

B's cabinet mismatch and chair-44 open mesh remain reported. Fixed evaluation
views were seen during earlier annotation; this is not a strictly unseen test.
A has not yet been formally aligned/scored by this code implementation task.
