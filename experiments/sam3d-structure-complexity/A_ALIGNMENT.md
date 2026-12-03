# Matched A import and alignment

This guide records the completed three-object placement stage. Future primary
cohorts follow the [adopted main protocol](../../docs/STATIC_AB_MAIN_PROTOCOL.md);
matching placement does not remove earlier authoring exposure or missing costs.

The A counterpart to `B-alignment-001` is
`outputs/sam3d-structure-complexity/A-alignment-001/`. It consumes the frozen
fresh procedural assets from [A_ASSETS.md](A_ASSETS.md), rather than the historical
Office48 target geometry. Scope is import, two-view alignment, static diagnostics,
development rendering, visual review and candidate freeze before final evaluation.

## Shared conditions

`post_common.py init-a` copies the paired B run's exact numeric policy and binds
its source/candidate freezes. A's asset freeze and generation packet identities
are checked before each stage. A receives the same common rooms, camera arrays,
occluder triangles, alignment RGB/masks, frozen ignore regions, position/height
priors and case-specific yaw bounds. The optimizer, objective and raster math in
`post_align.py` are shared. Only condition/seed labels and input validation differ.

| Case | Alignment frames | Yaw | Fixed support |
| --- | --- | --- | --- |
| Desk | 45, 270 | 90 +/- 25 degrees | Shared min-Z |
| Operator chair | 30, 270 | 90 +/- 25 degrees | Shared min-Z |
| Chandelier | 45, 120 | Full yaw | Shared max-Z; no floor snapping |

Both routes allow whole-object XY translation within +/-0.5/0.55 m and a positive
uniform scale multiplier of 0.65--1.45 relative to shared height; pitch/roll stay
zero. Both use differential evolution (seed 442, population factor 7, up to 24
iterations) then Powell (up to 220 calls), 320/640 px CPU proxy and the same loss.
Native-resolution outputs use the unchanged shared Cycles CUDA renderer,
Blender 5.2.1 LTS, 32 samples and binary Object Index masks with full-room occlusion.

The parity audit compares objective/transform/raster/optimizer ASTs to the actual
saved B source, exact configuration/orientation bounds, camera/occluder arrays and
renderer identity before fitting. Stopping rules and budgets are shared; the
number of actual calls can differ under normal convergence.

## Route-specific loading

B imports its frozen SAM GLB. A appends the frozen native editable hierarchy from
`asset.blend`, retaining its existing modifiers, curves, geometry, materials and
orientation metadata. A native GLB/native geometry equivalence was checked in
the preceding standalone stage. A fitting triangles come from the native
evaluated hierarchy. Scene integration changes only the complete semantic root's
transform and placement/provenance metadata. Stable native-part names keep vertex/
topology checks consistent if Blender renames objects during append.

No geometry/prop repair is allowed in this matched placement stage. Keep static
diagnostic findings in the record. A's authored orientation metadata and B's
missing orientation tag are intrinsic input differences, not different yaw bounds.
Static geometry/support diagnostics are not final scene/physical acceptance.

## Entry points

Use a new directory for any separately declared run; never overwrite the existing
completed placements or frozen scenes:

```bash
python3 experiments/sam3d-structure-complexity/post_common.py init-a --run NEW_RUN
```

The shared `post_blender.py` takes `--run NEW_RUN --stage STAGE` after Blender's
`--`. Stages: `export`, `import`, `render`, `diagnostics`. Use `--python-exit-code 1`
and, for Windows Blender under WSL, convert paths with `wslpath -w` as in the
operation log. Inspect native views and seal the A orientation/export receipt
before running `post_align.py --run NEW_RUN --case CASE` once per target. The
reviewed numeric bounds must equal the paired B contract. Compile its unchanged
C++ raster source into `NEW_RUN/raster.so` as described in [POST_ASSET.md](POST_ASSET.md).

After actual import, rendering and diagnostics, run:

```bash
python3 experiments/sam3d-structure-complexity/post_report.py collect --run NEW_RUN
```

Inspect all six source/render/overlay comparisons and diagnostics, write an
explicit three-case `visual-review.json`, then run:

```bash
python3 experiments/sam3d-structure-complexity/post_report.py freeze --run NEW_RUN
```

The A freeze additionally binds its native-asset freeze, paired B freeze and
policy-equivalence audit. Alignment metrics are optimized-view development
evidence. Final three-view-per-target A/B evaluation is a separate next stage.
The documented parent-session exposure, missing authoring cost components and
desk/monitor enrollment limits remain; alignment does not erase them.

Handoff: [A report](../../outputs/sam3d-structure-complexity/A-alignment-001/README.md),
[operation log](../../outputs/sam3d-structure-complexity/A-alignment-001/OPERATION_LOG.md),
[parity audit](../../outputs/sam3d-structure-complexity/A-alignment-001/policy-equivalence-audit.json).
