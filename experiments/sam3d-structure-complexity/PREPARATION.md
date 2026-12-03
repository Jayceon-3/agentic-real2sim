# Shared inputs before the asset-route fork

The November 29 preparation is local under
`outputs/sam3d-structure-complexity/preparation-001/`. The user deferred the TUM
monitor because its full source clip, matching room and cameras are unavailable.
Desk, operator chair and chandelier source inputs were prepared without running
A authoring or SAM 3D generation. The original Office48 A/B evidence is preserved.

| Case | Generation frame | Alignment frames | Evaluation frames |
| --- | ---: | --- | --- |
| Desk | 225 | 45, 270 | 15, 240, 302 |
| Operator chair | 225 | 30, 270 | 45, 240, 302 |
| Chandelier | 78 | 45, 120 | 30, 90, 146 |

Frames are native zero-based Office48 indices. Source files are 1280 x 720 RGB;
18 reviewed visible masks are binary L-mode PNG. Two early operator-chair views
also have frozen ignore masks for source-ambiguous dark overlaps near the image
bottom. Source annotations use hand-specified visible regions/paths and local
RGB/contrast refinement, not SAM3 (unavailable locally) or projected model masks.
Single-agent visual review and source uncertainty are documented; annotations
are not independently measured or amodal truth.

Per-target common scene copies remove the original target and historical
reference mesh, retain other objects/material assignments and reopen successfully.
The shared renderer checks all 303 camera poses. Common numeric layout priors
are uncalibrated historical estimates, not accurate measured dimensions.

## Audit and freeze interface

The generic input validator is separate from the Office48 two-target runner:

```bash
python3 experiments/sam3d-structure-complexity/prepare_common.py audit \
  --manifest outputs/sam3d-structure-complexity/preparation-001/manifest.json \
  --cases desk operator-chair chandelier
```

A frozen copy already exists at `preparation-001/frozen-v1/`; do not overwrite it.
For a new, separately declared preparation revision, `freeze` takes the same
arguments plus `--out NEW_DIRECTORY`. It rejects pending/unreviewed cases,
duplicate frame roles/indices, nonbinary/empty masks, changed input hashes,
invalid target-removed templates and ignore masks removing all target pixels.
It preserves pending monitor metadata and borderline structure labels, rather
than silently changing study enrollment.

`frozen-v1/lock.json` inventories the common scenes/caches, source RGB/masks,
ignore masks and review records. Videos remain shared hash-bound resources.
`branch-inputs/A/` and `branch-inputs/B/` contain identical generation RGB/mask
and priors; evaluation annotations are not copied into them. A task/B request
JSON was a prepared contract at the time of input freeze. A multi-case launcher
and [post-asset stage](POST_ASSET.md) were subsequently implemented separately.

## Enrollment and evidence limits

The desk has curved cutout trestles and scores **3**, borderline under the
existing rubric: it is not accepted into the low binary group. Its shared inputs
remain useful for an explicit middle-complexity/local comparison. Operator-chair
base visibility is limited (score 4, moderate classification confidence).
Chandelier scores 5 but its evaluation direction span is only about **12 degrees**;
chain/canopy is clipped in some views and thin/emissive edges are uncertain.
The approximate desk/chair spans are 64/47 degrees. These are prior-center angle
diagnostics, not physical view/shape calibration.

The prep's available subset is three objects, not all four candidates or a fully
enrolled 3+3 H1 study. Any actual three-request B batch must amortize startup over
three attempted requests; the deferred monitor cannot be counted. Reuse original
Office48 quality as historical evidence; missing old A authoring time remains
unmeasured. Review generation masks/uncertainty before authorizing a branch run.

Local handoff: [preparation report](../../outputs/sam3d-structure-complexity/preparation-001/README.md),
[manifest](../../outputs/sam3d-structure-complexity/preparation-001/manifest.json),
[operation log](../../outputs/sam3d-structure-complexity/preparation-001/OPERATION_LOG.md).
Large source annotations, scene templates and code snapshots remain in ignored
outputs and require separate distribution. No new inference/authoring results
are introduced by this documentation.

The portable three-request B launch is implemented and CPU-tested; see
[B_RUN.md](B_RUN.md) for the upload package and Great Lakes commands. The user
subsequently completed the real three-asset batch; local B inspection/import/
alignment, limitations and operation logs are in the
[B alignment report](../../outputs/sam3d-structure-complexity/B-alignment-001/README.md).
No final evaluation or matched A result is implied by that alignment report.
