# Operator-chair cost supplement: fixed-view evaluation operation log

Status: both scene rechecks, pre-render freeze, all six evaluation views, scoring and visual review completed.

## Scope and inputs

Evaluate the frozen A procedural chair and B SAM3D seed-42 chair from `../paired-alignment-003/`. This is the new cost-supplement asset pair, not a rescore of the previous three-object study assets. Source generation frame: 225; alignment frames: 30 and 270; evaluation frames: exactly 45, 240 and 302 (zero-based source indices, Blender frames 46, 241 and 303).

Original native generation files, native freezes, alignment transforms, saved room scenes, source annotations and ignored regions remain unchanged. Both scenes use the same target-removed source room and camera track. No geometry repair, material edits, re-alignment, seed selection or mask correction is permitted after evaluation begins.

## Method frozen before rendering

- Renderer: the existing `experiments/office48-sam3d-ab/scene.py` render function.
- Cycles CUDA, 32 samples, seed 0, 1280 x 720, no RGB denoising.
- Binary object-index masks with antialiasing disabled; full-room occlusion retained.
- Mask IoU and Boundary IoU use the existing `supplement.py` implementation. Boundary band: 7 px (0.5% of image diagonal). Precision and recall are retained as secondary diagnostics.
- Use the existing frozen ignore mask at frame 45 identically for both conditions. No ignore region is added for frames 240 or 302. Boundary scoring excludes a 7-px neighborhood of ignored pixels.
- Equal-weight mean over all three fixed views per condition; no pixel pooling or best-view selection. Undefined metrics propagate with defined-view counts.
- Existing engineering quality margin: B Mask IoU and Boundary IoU must each be at least A minus 0.02, with no static errors or warnings. Unverified checks remain disclosed separately; this gate is not full physical acceptance or a statistical equivalence test.

## Immutable preflight and static recheck

Verified every hash in the paired alignment delivery and scene freeze records, plus inherited native/source input hashes. Bound the evaluation images, masks, optional ignore region, template, camera, placement-check configuration, renderer, scorer and adapter code into `preflight.json`. Source snapshots are in `source/`.

For each condition, loaded the common target-removed room, fingerprinted non-target objects, then loaded the saved candidate. Compared native evaluated triangles against its previously exported native geometry under the frozen whole-object transform. Checked the support anchor and all 303 camera frames. Ran the existing static placement checker without saving or editing either scene.

Both conditions retained 359 checked non-target objects without differences. Topology and native geometry checks passed; saved scene hashes remain unchanged. Static diagnostics: A has 0 errors, 0 warnings, 2 unverified entries; B has 0 errors, 0 warnings, 1 unverified entry. Both retain the missing upstream scene-facing review marker despite external native-front review; A also retains the original open-geometry limitation. Neither static summary is fully accepted.

`evaluation-inputs-freeze.json` was written only after both checks completed and before starting any evaluation render. It binds the scene hashes, preflight hash and new static-check receipt hashes.

## Attempt history

- `../evaluation-001/`: the adapter compared a Windows relative-path string against a Linux-style serialized path. Both check processes rejected the path before opening a scene or rendering any view. Preserved logs and source snapshot. Corrected the adapter to compare resolved paths; no scene, annotation, transform, render setting or metric definition changed.
- `evaluation-002/`: initialized fresh preflight records using the corrected adapter, reran both read-only scene checks, and sealed evaluation inputs before rendering.
- No asset generation or additional metered Codex CLI authoring/review invocation was run for this evaluation. Supervising-agent orchestration does not have a new metered usage receipt; it must not be described as zero-token work.

## Commands

```bash
python3 experiments/sam3d-structure-complexity/cost_evaluate.py init \
  --pair outputs/operator-chair-cost/paired-alignment-003 \
  --run outputs/operator-chair-cost/evaluation-002
```

For each `CONDITION` in `A B`, run `check` with the same Blender binary. After both checks, run `seal`, then `verify`:

```bash
python3 experiments/sam3d-structure-complexity/cost_evaluate.py check \
  --run outputs/operator-chair-cost/evaluation-002 --condition "$CONDITION" \
  --blender '/mnt/e/Blender Foundation/Blender 5.2/blender.exe'
python3 experiments/sam3d-structure-complexity/cost_evaluate.py seal \
  --run outputs/operator-chair-cost/evaluation-002
python3 experiments/sam3d-structure-complexity/cost_evaluate.py verify \
  --run outputs/operator-chair-cost/evaluation-002
```

Render A followed by B on the same GPU:

```bash
python3 experiments/sam3d-structure-complexity/cost_evaluate.py render \
  --run outputs/operator-chair-cost/evaluation-002 --condition "$CONDITION" \
  --blender '/mnt/e/Blender Foundation/Blender 5.2/blender.exe'
```

After both three-view receipts complete, score:

```bash
python3 experiments/sam3d-structure-complexity/cost_evaluate.py score \
  --run outputs/operator-chair-cost/evaluation-002
```

Logs and command/wall-time records are in `logs/`. Preserve failed/incomplete attempts rather than overwriting outputs. Source scene hashes are checked before and after rendering and scoring.

## Validation

Two new evaluation-input guards and four existing evaluation-contract/aggregation guards passed. Compilation passed for both new adapters. Independent direct Mask IoU is cross-checked against the shared scoring implementation for every view during scoring.

Final render/score verification and visual review: completed; no scene, transform, native mesh, material, annotation or ignore-region changes followed evaluation.


## Completed results and review

All six render receipts completed on NVIDIA T550 Laptop GPU with identical engine, sampling, frame and mask settings. A renderer wall time was 35.650523 s; B was 51.033416 s. These are downstream rendering observations and must not be substituted for asset-generation time or a general runtime comparison.

Three-view mean Mask IoU: A 0.5807974584303631, B 0.6460478411608115 (B minus A +0.06525038273044836). Boundary IoU: A 0.18425430806531648, B 0.2487632809050503 (delta +0.06450897283973381). Both metrics are higher for B on all three fixed views. Precision decreases slightly on average; recall improves. All requested metrics are defined for all three views in both conditions.

The pre-existing engineering quality gate passes, while full static acceptance remains false because the unverified facing/open-surface checks remain. No generation-cost advantage is inferred here.

Inspected the actual full-room contact sheet and target focus overlays. B covers more of the source silhouette in frame 45. Both retain base/back-edge errors, and frame 302 shows shared occluder-projection mismatch, including the bottle region. B material appearance differs from the source; silhouette gains do not certify texture fidelity. Detailed observations are in `visual-review.json`. No tuning or geometry/annotation edits followed review.

Verified renderer receipt identity, evaluation role, all three source frames, scene/contract/script hashes, sample/device settings and every RGB/mask hash. Cross-checked every Mask IoU independently from the full valid raster. Revalidated the source/alignment/native contracts and frozen scene hashes after scoring. The immutable original scene hashes remain:

- A: `eb7a7045a6c7bf8e12634df7a55a78d10c2287885c171aae69e9119b0dfdc4e6`
- B: `c685bd4598830679dd29547df9de9686f068207f2e146654f1b800e9ae284109`

A compact repository result archive retains metrics, preflight/freezes, static-check receipts, native/alignment identities, the focus image, visual review and this log. Raw full-resolution renders and stage logs remain under outputs. `completion.json` binds all final evidence files; it does not overwrite the pre-render freeze.
