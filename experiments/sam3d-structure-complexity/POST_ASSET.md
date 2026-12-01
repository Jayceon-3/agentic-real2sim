# Three-object B import and alignment

The November 29 run is saved under
`outputs/sam3d-structure-complexity/B-alignment-001/`. This stage consumes the
completed three-request seed-42 batch, never reruns SAM and never changes a
native mesh or material. Desk, operator chair and chandelier each enter a
separate target-removed common scene. This is not a simultaneous replacement.

## Input and placement contract

`post_common.py` verifies the source freeze, generation input/artifact hashes,
seed/object identities and one-session/model reuse receipts. Its `init` command
requires a new directory. Native geometry export and four-direction inspection
precede a saved `orientation-review.json`. Bind that review and geometry-export
receipt in `run.json` before any optimization.

The placement policy retains the historical alignment loss and bounded search:
whole-object XY translation (+/-0.5/0.55 scene metres), upright yaw, uniform scale
(0.65--1.45 relative to shared prior height), two alignment views, 320/640 px CPU
triangle proxy, differential evolution (seed 442, population factor 7, 24 maximum
iterations) then Powell (220 maximum function evaluations). Global search may
stop early at its standard convergence tolerance. No evaluation images/masks
are loaded. Frozen source ignore regions are removed identically from both
truth and prediction; no error-driven ignore masks are created.

| Case | Alignment frames | Upright yaw | Fixed support anchor |
| --- | --- | --- | --- |
| Desk | 45, 270 | 90 +/- 25 degrees; native long X maps to world Y | Minimum Z equals shared lower bound |
| Operator chair | 30, 270 | 90 +/- 25 degrees; native -Y front maps toward world +X | Minimum Z equals shared lower bound |
| Chandelier | 45, 120 | Full yaw; no semantic front | Maximum Z equals shared upper bound |

The chandelier is not floor-snapped. Bounding anchors are historical layout
priors, not independently measured contact geometry. Uniform scaling cannot
repair incorrect proportions or a disconnected chain. Keep all such defects.
Apply this same case-specific policy, loss, bounds, normalization and budget to
future A assets; a different native coordinate convention needs an explicit
source-reviewed normalization into these axes, not a different placement budget.
The chair's optimum may approach its yaw bound; retain that outcome rather than
expanding the search after inspecting quality.

## Execution interface

For a separate future run (do not overwrite `B-alignment-001`):

```bash
python3 experiments/sam3d-structure-complexity/post_common.py init --run NEW_RUN
```

Run Blender in background mode, using its existing local setup. Each call accepts
`--python experiments/sam3d-structure-complexity/post_blender.py -- --run NEW_RUN
--stage STAGE`. Stages are:

1. `export`: export native triangles/common occluders and the alignment cameras;
   render four native inspection directions per object.
2. Inspect native views, write/seal the orientation review in the run contract,
   then compile the unchanged historical proxy:

   ```bash
   g++ -O3 -shared -fPIC \
     experiments/office48-sam3d-ab/reproduction/agent-run-001/raster.cpp \
     -o NEW_RUN/raster.so
   ```

   Run `python3 experiments/sam3d-structure-complexity/post_align.py --run NEW_RUN
   --case CASE` once for each of `desk`, `operator-chair`, `chandelier`.
3. `import`: import selected transforms into the corresponding frozen common
   scene, save/reopen, check native vertex/topology binding, non-target fingerprints,
   all 303 camera poses and the selected support anchor.
4. `render`: use the existing shared Blender 5.2.1/Cycles CUDA renderer, 32 samples,
   native 1280 x 720 RGB and binary Object Index masks. Render alignment views only.
5. `diagnostics`: run the existing static placement checker with physics off;
   retain warnings/errors rather than claiming physical scene acceptance.

On WSL with Windows Blender, pass Windows/UNC paths using `wslpath -w`, as in the
saved operation log. Output source copies are audit snapshots; the entry points
above expect their repository locations and shared renderer modules.

After the stages finish:

```bash
python3 experiments/sam3d-structure-complexity/post_report.py collect --run NEW_RUN
```

Inspect the generated source/render/overlay contact sheets and static diagnostics,
then record `visual-review.json` with an explicit reviewed entry per case and any
limitations. Finally:

```bash
python3 experiments/sam3d-structure-complexity/post_report.py freeze --run NEW_RUN
```

## Evidence and next stage

`operations.jsonl`, per-stage logs, search traces, placements, source snapshots,
native views and saved scenes are retained. `alignment-metrics.csv` and
`summary.json` describe optimized development views only, including the same
seven-pixel Boundary IoU band and precision/recall implementation used for the
historical secondary analysis. They are not evaluation scores or an A/B result.

`frozen-candidates.json` binds all three saved scenes and placements after visual
review and before evaluation. Future evaluation must verify those hashes first.
The existing three evaluation frames per object remain the fixed final views;
no post-evaluation alignment changes are permitted. This original B-only stage
did not author or align A; quality-qualified efficiency remains unmeasured.

Subsequent standalone A authoring is now recorded in [A_ASSETS.md](A_ASSETS.md).
Those assets are native-frozen before room import. Current A authoring is
explicitly unblinded and shares the parent agent's prior B/development context;
it must not be described as isolated independent-agent authoring.

Matched A import/alignment is now also complete in `A-alignment-001`; see
[A_ALIGNMENT.md](A_ALIGNMENT.md). The shared entry points validate the appropriate
native asset route while retaining the same numerical placement/render policy.
Both conditions now have reviewed/frozen scenes. Final evaluation remains pending.
