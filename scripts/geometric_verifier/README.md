# Geometric verifier (Task 2)

CPU multi-view silhouette evaluation of existing AHa-3D geometry. This component
does not run Pi3X, SAM3, SAM 3D Objects, a new reconstruction agent, or geometry
repair. Its initial development case is EXP-002 v6, `desk_front_1`, source frames
0 and 193 at 574 x 434.

## Repository layout and dependencies

- Code and tests: `scripts/geometric_verifier/`.
- Portable configuration example: `configs/geometric_verifier.example.sh`.
- Small frozen measurement tables and selected figures:
  `experiments/geometric-verifier/exp002-v6/`.
- External source archives: `experiments/EXP-002-baseline-tum-office-auto/`
  and EXP-003 if full historical auditing is requested (ignored by Git).
- New local outputs: `outputs/geometric-verifier/` (ignored by Git).

Run from the repository root:

```bash
python -m pip install -r scripts/geometric_verifier/requirements.txt
cp configs/geometric_verifier.example.sh configs/geometric_verifier.local.sh
source configs/geometric_verifier.local.sh
```

Dependencies are the versions recorded in the working Python environment, not a
new model environment. Blender 5.3.0 was used for the recorded rendering tests;
install Blender separately and set `BLENDER_BIN` or put `blender` on PATH.
No environment or GPU runtime is installed by the verifier scripts.

## External data and immutable provenance

Obtain the existing EXP-002 archive from the team's artifact storage, following
[the experiment protocol](../../experiments/README.md). The original verifier
bundle, including independent manual masks, remains in the contributor's local
`verifier_outputs/exp002-v6-desk_front_1/`; its upload to shared artifact storage
has not been verified. Request that bundle for exact reproduction, or create new
independent manual annotations and clearly identify them as a separate run.
Do not rerun the original AHa-3D pipeline to obtain these inputs. Set:

- `GEOMETRIC_VERIFIER_BASELINE_ROOT`: the archived `worktree_outputs` directory,
  containing `scenes/tum_office/blender/whitebox_v6.blend`,
  `runs/tum_office/reference32/alignment/cameras.json`, and cached
  `runs/tum_office/reference32/pi3x/inputs.npz`.
- `GEOMETRIC_VERIFIER_RUN_ROOT`: a local working output directory, default
  `outputs/geometric-verifier/exp002-v6-desk_front_1`.
- `GEOMETRIC_VERIFIER_ARCHIVE_ROOT`: parent of the complete original EXP-002 and
  EXP-003 directories, required only for `--audit-inputs` historical inventories.

Machine-specific paths belong in the ignored local shell configuration, not code.
If reviewing an existing verifier bundle, copy it into the configured local run
root and preserve the original archive. `component_paths.py` resolves the known
legacy EXP-002 and verifier-output prefixes against these configured roots **at
read time**. It does not rewrite original provenance JSON or invent missing files.
Old hashes and files remain available for verification. Unknown paths fail normally.

Use a new run directory when regenerating stages. Do not overwrite historical
evidence merely to change its recorded paths. Full-inventory audits require the
full original archives and are not available from the small Git evidence subset.

## Stage 1: source views and manual instance masks

```bash
python -B scripts/geometric_verifier/prepare_views.py
python -B scripts/geometric_verifier/annotate.py
```

Open the localhost URL printed by the annotation server (default port 8765).
Extraction uses actual `frame_indices`, retaining exact cached RGB at 574 x 434
(source frame 0 is slot 0; frame 193 is slot 8). Trace visible desk foreground
using Add polygon; close with Enter. Multiple polygons support disconnected
regions. Erase polygon removes mistakes/holes; undo, redo, reset, zoom and pan
are available. Save each frame to `source_masks/000000.png` and `000193.png` under
the configured run root. These are binary grayscale PNGs (255 foreground, 0
background), never labels derived from rendered geometry or model predictions.

Existing independent manual masks may instead be copied **unchanged** from the
original bundle. Validate them with:

```bash
python -B scripts/geometric_verifier/validate_masks.py
```

## Stage 2: CPU visible-object masks

```bash
"$BLENDER_BIN" --background --factory-startup --disable-autoexec \
  --python-exit-code 1 --python scripts/geometric_verifier/render_masks_blender.py \
  -- --frames 0 --self-test --check-archived-desk
# Inspect the nonempty mask and report, then render the second view.
"$BLENDER_BIN" --background --factory-startup --disable-autoexec \
  --python-exit-code 1 --python scripts/geometric_verifier/render_masks_blender.py \
  -- --frames 193 --check-archived-desk
python -B scripts/geometric_verifier/diagnose_masks.py
python -B scripts/geometric_verifier/validate_rendered_masks.py
```

The unique authored `instance_id` root supplies the tabletop, four legs and
apron. All 88 scene meshes remain opaque first-hit occluders. Evaluated Blender
triangles and CPU BVH rays are used; no OptiX, GPU inference or .blend save occurs.
OpenCV camera axes are converted with `c2w @ diag(1,-1,-1,1)`. JSON K uses
integer-index pixel centers; Blender boundary principal points add 0.5 exactly
once. No extra world transform is applied. Projection tests include off-center K.
Masks preserve holes and disconnected regions without contour simplification.

### Other objects and scenes

The renderer is not limited to the development case. `--object-id` selects any
authored `instance_id` root; its own mesh and all descendant meshes are the
target. `--frames` defaults to every view in `views.json`, the raster size comes
from `cameras.json`, and `--cameras` defaults to the file named in `views.json`.
A frame in which the object is not visible fails with "empty target
projection". `--check-archived-desk` restores the EXP-002 v6 `desk_front_1`
part-name and 1,128-triangle checks used by the commands above.

## Stages 3-5: evaluation, controlled sensitivity, failure analysis

```bash
python -B scripts/geometric_verifier/score_iou.py
python -B scripts/geometric_verifier/inject_errors.py
python -B scripts/geometric_verifier/analyze_failures.py
```

Raw evaluation includes intersection/union, IoU, foreground areas, rendered/source
area ratio, precision/recall/Dice, centroid displacement, and signed bounding-box
width/height differences. Empty-union views are invalid, one-sided empties have
IoU zero, and undefined values are null. Mean and pooled IoU are separate.
Explicit independently drawn ignore masks require provenance; none are generated.

Sensitivity reopens original v6 for every configuration and repetition. Uniform
scale factors are 0.8-1.2, world-X translations -0.2 to 0.2 **uncalibrated Blender
scene units**, and world-Z rotations -20 to 20 degrees. A fixed original bottom-
center pivot transforms all six desk components together. Cameras and non-target
geometry stay fixed. Synthetic references and independent real-source references
are scored separately. The zero cases must reproduce original PNGs exactly.

Failure analysis deduplicates three identical controls into one negative geometry:
12 injected positives, one unique negative, two development views and one object.
Threshold examples are development-only; all real-source acceptance statuses are
uncertain without quality labels or an explicit rubric. Confidence probabilities
and scale/position/rotation diagnoses are not inferred. No repair or tool switching
is performed. See the [compact experiment record](../../experiments/geometric-verifier/exp002-v6/README.md).

## Tests

The default command runs synthetic CPU fixtures without external archives or
model weights. Historical-artifact tests skip explicitly when the configured
run outputs are absent:

```bash
python -B -m unittest discover -s scripts/geometric_verifier -p 'test_*.py' -v
```

To include browser tests, install Chrome and set
`GEOMETRIC_VERIFIER_BROWSER_TEST=1`; `GEOMETRIC_VERIFIER_CHROME` can select an
executable. To include all actual-render tests, first populate the configured
run root with a valid working bundle or execute the stages above. The team's
pre-existing script tests remain separate:

```bash
python -B -m unittest discover -s scripts/tests -v
```
