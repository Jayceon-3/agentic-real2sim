# Frozen three-object A/B evaluation

The evaluation consumes the exact scenes frozen in `A-alignment-001` and
`B-alignment-001`, after their independent alignment reviews. Its separate output
directory is `outputs/sam3d-structure-complexity/evaluation-001/`. It does not rerun
authoring/SAM, repair geometry, move objects, change masks or fit evaluation views.

## Registered views and settings

| Object | Evaluation frames | A assets | B assets |
| --- | --- | ---: | ---: |
| Desk | 15, 240, 302 | 1 procedural | 1 SAM, seed 42 |
| Operator chair | 45, 240, 302 | 1 procedural | 1 SAM, seed 42 |
| Chandelier | 30, 90, 146 | 1 procedural | 1 SAM, seed 42 |

There are nine paired views and eighteen RGB/mask render pairs. Source indices
are zero-based; the shared renderer uses Blender frame = source frame + 1. A and
B are interleaved by object in one sequential GPU process. Both use unchanged
Blender 5.2.1/Cycles CUDA, 32 samples, render seed 0, 1280 x 720 and the binary
Object Index pass without antialiasing. All room occluders remain in the render.
The pre-existing operator-chair frame-45 ignore region applies equally to A/B;
no error-driven ignore region or view exclusion is introduced.

## Preflight and code

`evaluate.py init` binds shared inputs, candidate freezes, exact frames,
renderer/scorer identities, ordering, aggregation and limitations in
`evaluation-inputs-freeze.json` before any evaluation rendering. Preflight
verifies native/scene/placement/review hashes and A/B source parity. The tests
reject mutated frozen scenes, generation/alignment leakage, duplicate evaluation
frames, alignment reports presented as evaluation, and silent omission of
undefined metrics.

`evaluate_blender.py` invokes the existing shared renderer; it never saves the
opened scene. Each render receipt includes source-camera validation, input scene
hash, contract hash, RGB/mask hashes and actual render settings. Failures remain
in the batch/logs. Do not overwrite partial/failed output or retry for quality.

For a separately declared run, using a new output directory:

```bash
python3 experiments/sam3d-structure-complexity/evaluate.py init --run NEW_RUN

blender --background --python-exit-code 1 \
  --python experiments/sam3d-structure-complexity/evaluate_blender.py \
  -- --run NEW_RUN

python3 experiments/sam3d-structure-complexity/evaluate.py score --run NEW_RUN
python3 experiments/sam3d-structure-complexity/evaluation_report.py --run NEW_RUN
```

Windows Blender under WSL requires Windows/UNC paths via `wslpath -w`, as in the
saved operation log. The configured environment/executable is reused; no model,
dependency or GPU-runtime installation is needed for this stage.

## Metrics and aggregation

Visible Mask IoU is the primary outcome; Boundary IoU, precision and recall are
secondary. The existing checked implementation is reused. Boundary IoU uses a
seven-pixel interior band (0.005 of native image diagonal, rounded), including
image borders. The ignore neighborhood is excluded for boundary comparison.
Masks are scored at native resolution; focus crops are visual evidence only.
An independent direct set-IoU cross-check guards the primary metric wiring.

Each reported object/condition score is the equal-weight mean of its three
evaluation views. Keep every per-view count/score and undefined-value flag;
undefined precision is not silently removed. Do not pool pixel counts across
objects, select a best view, estimate seed variance from one seed, or treat three
camera views of one object as independent statistical replicates. `comparison.csv`
reports B minus A for each metric. No overall pooled headline or significance
test is part of this pilot.

Scientific PNG/SVG/PDF plots, full-frame source/A/B renders, paired overlays and
focus sheets are saved separately from the metrics. Review actual evidence;
numeric improvements do not accept hidden geometry, appearance, physics or the
whole room. Thin structures can be almost entirely inside the fixed boundary
band, making Boundary IoU similar to Mask IoU; the diagnostic records this.

## Interpretation limits

The procedural A realization is unblinded: the same parent conversation had
already seen B/development evidence. Fixed preregistered views are not a claim
of strictly unseen source content. Source masks are hand-reviewed observations,
not independent 3D truth. Camera/calibration, fixed-room occlusion, prior scale
and thin/emissive-edge uncertainty remain. Static placement issues are retained
in both inputs. There is one new B seed per object and one source scene.

The desk is middle/borderline complexity and is not in the binary low group;
monitor is deferred. These three objects cannot complete the intended 3+3 H1
study. Final geometric scores also do not supply missing A API/setup/token
costs or complete H3 quality-qualified efficiency. Report object-specific gains
and failures without inferring a universal complexity rule or an end-to-end
AHa-3D agent benchmark.

The existing study's engineering quality gate is recorded separately: B must be
within 0.02 of A on both mean IoUs, and both static checks must have no errors/
warnings. Only the operator-chair pair qualifies in this run. The gate receipt
preserves the pre-existing written policy before result-documentation updates;
applying it does not supply missing full cost data or physical acceptance.

Result handoff: [comparison report](../../outputs/sam3d-structure-complexity/evaluation-001/README.md),
[comparison CSV](../../outputs/sam3d-structure-complexity/evaluation-001/metrics/comparison.csv),
[operation log](../../outputs/sam3d-structure-complexity/evaluation-001/OPERATION_LOG.md).

For a Git-only checkout, use the [compact result archive](results/evaluation-001/README.md):
CSV/JSON, plots, freeze/provenance records and operation log are included. Source
data, native/GLB assets and full renders remain separately distributed.
