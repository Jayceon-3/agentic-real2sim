# Fresh procedural A assets before room import

This records the November 29 exploratory realization. Future primary authoring
must follow the [adopted main protocol](../../docs/STATIC_AB_MAIN_PROTOCOL.md),
including isolated agent contexts and complete timing/usage collection. The
saved builders and receipts alone do not establish those conditions.

The November 29 standalone outputs are under
`outputs/sam3d-structure-complexity/A-assets-001/`. Each case has an editable
`asset.blend`, static `object.glb`, evaluated geometry, six native inspection
views and actual source/native visual review. The exact files are frozen in
`native-assets-freeze.json`. No common room was opened, no A placement was fit,
and no alignment/evaluation render was produced in this asset-only stage.

## Builders and evidence

- `author_desk.py`: newly authored slab, scroll-ribbon trestles and stretcher.
- `author_operator_chair.py`: new lofted back, seat/arms and caster-base primitives.
- `author_chandelier.py`: new ring, stays, chain links, canopy and candle stations.
- `author_asset_common.py`: generic RoomKit/Blender primitive helpers,
  semantic grouping, native save/reopen, static GLB export and inspection.
- `validate_a_assets.py`: actual native reopen and GLB round-trip in empty scenes;
  includes geometry-signature permutation/change checks.
- `freeze_a_assets.py`: binds input/output hashes, review, budget and validation
  receipts before any room import.

Current authoring inputs are the frozen generation-only RGB/mask and common
numeric priors, copied to the run's `inputs/` with checked SHA256 identities.
No B mesh/placement, historical target code, registered catalog target or
image-to-3D route was read/used for current construction. Each builder starts
from `read_factory_settings(use_empty=True)` in a separate background process.
Source occlusion requires inferred unseen parts; each visual review records them.

All native assets use Z up and a semantic root at local origin. Chair access
faces -Y; the desk's long dimension is X. Import must honor these native axes
and apply the same whole-object placement policy/budget as B. The standalone
.blend retains editable parts/modifiers; GLB is an evaluated static export.

## Measured scope and methodological limits

The same parent agent had already inspected B and development views. Separate
Blender processes do not erase that exposure or constitute isolated authoring-
agent sessions. This is a documented unblinded exploratory A realization; it
does not satisfy the ideal independent/blind authoring-session design and must
not be described as a confirmatory independent AHa-3D agent benchmark.

The proposed 20-minute cap is tracked per case. Dispatch-to-first-review clocks
include source inspection, code, execution, waiting and the desk technical
validator failure/resume. Shared scaffolding and later common validation/freeze
are recorded separately. Initial instruction reading before instrumentation,
API latency and tokens are unmeasured; never substitute zero or infer complete
H3 latency from Blender execution time. Per-target clocks are partial intervals;
do not add overlapping dispatch-to-batch-freeze intervals as independent cost.

## Execution and closeout

The saved operation log records the actual order, arguments and failure. Builders
accept `--run PATH` after Blender's `--`; that run must already have its verified
generation packets, frozen run contract and started per-case clock. Never rerun
into an existing case directory or overwrite frozen assets.

```bash
blender --background --python-exit-code 1 \
  --python experiments/sam3d-structure-complexity/author_desk.py \
  -- --run NEW_PREPARED_RUN
```

Use the corresponding builder once for each other object. On WSL/Windows Blender,
use `wslpath -w` as in the saved operation log. After actual inspection, separate
`validate_a_assets.py` and two-way vertex checks, freeze the checked files:

```bash
python3 experiments/sam3d-structure-complexity/freeze_a_assets.py \
  --run NEW_PREPARED_RUN
```

The freeze requires real completed reports, source visual reviews, within-cap
clocks, Blender validation, vertex checks and source snapshots; it does not
fabricate missing evidence. Do not modify raw geometry after native freeze.

Handoff: [asset report](../../outputs/sam3d-structure-complexity/A-assets-001/README.md),
[operation log](../../outputs/sam3d-structure-complexity/A-assets-001/OPERATION_LOG.md),
[native freeze](../../outputs/sam3d-structure-complexity/A-assets-001/native-assets-freeze.json).
Large artifacts remain ignored local outputs. Subsequent matched room
import/alignment is now recorded in [A_ALIGNMENT.md](A_ALIGNMENT.md), with separate
scene freezes. Frozen-view A/B evaluation remains a later stage.
