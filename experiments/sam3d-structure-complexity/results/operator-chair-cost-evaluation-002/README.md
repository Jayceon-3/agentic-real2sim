# Operator-chair cost supplement: frozen A/B evaluation

The new cost-supplement chair pair was checked, frozen, rendered and scored at source frames **45, 240 and 302**. A is the fresh procedural asset; B is the SAM3D seed-42 asset. Both scenes retain the same non-target room and cameras, and their native meshes and alignment transforms remain unchanged.

## Three-view mean

| Metric | A procedural | B SAM3D | B minus A |
| --- | ---: | ---: | ---: |
| Mask IoU | 0.580797 | 0.646048 | +0.065250 |
| Boundary IoU | 0.184254 | 0.248763 | +0.064509 |
| Precision | 0.798675 | 0.791320 | -0.007355 |
| Recall | 0.671078 | 0.759920 | +0.088842 |

B has higher Mask IoU and Boundary IoU on all three fixed views. Recall improves; average precision decreases slightly. This is evidence of a silhouette benefit for this particular asset pair.

## Per-view results

| Frame | A Mask IoU | B Mask IoU | A Boundary IoU | B Boundary IoU |
| --- | ---: | ---: | ---: | ---: |
| 45 | 0.728227 | 0.841196 | 0.167066 | 0.270052 |
| 240 | 0.585227 | 0.641395 | 0.219046 | 0.272358 |
| 302 | 0.428938 | 0.455553 | 0.166651 | 0.203880 |

## Static checks and integrity

| Condition | Errors | Warnings | Unverified | Fully accepted |
| --- | ---: | ---: | ---: | --- |
| A | 0 | 0 | 2 | No |
| B | 0 | 0 | 1 | No |

Both scenes retain 359 checked non-target objects without differences. Native evaluated geometry matches the original exported triangles under the frozen root transform; topology is unchanged. All 303 camera frames were rechecked. Scene SHA-256 values equal the previous alignment freeze before and after evaluation.

The inherited camera-track approximation is the same for both conditions: maximum c2w element error 4.902e-7 and maximum intrinsic-matrix element error 1.07984 px against the source NPZ.

Both static reports retain an unverified scene-facing marker: native orientation was reviewed externally, but the upstream scene metadata is absent. A additionally retains its original non-closed surfaces, preventing volume certification. Zero errors/warnings does not imply full static acceptance.

## Protocol and interpretation

Rendering: shared Cycles Object Index pipeline, CUDA on NVIDIA T550 Laptop GPU, 32 samples, seed 0, 1280 x 720. Masks are binary without antialiasing; full-room occlusion remains. The original frame-45 ignore mask is shared. Boundary IoU uses a 7-pixel interior band and excludes the ignore neighborhood. Scores are equal-weight means of all three full-raster views; crops are display-only.

The pre-existing engineering gate passes: B is within the allowed -0.02 margin on both mean IoUs and both scenes have no static errors or warnings. Full static acceptance remains false. These checks permit a subsequent generation-cost comparison under the stated gate; this evaluation does not establish a cost reduction.

Frame 302 remains weak for both, with chair/base and shared occluder-projection mismatch. The B native material also appears lighter than the reference. Mask/Boundary IoU do not evaluate texture, appearance, hidden geometry or physical correctness.

One object and one B seed provide a local case result. Views are fixed from the original source preparation, not a claim of strictly unseen source content. Earlier authoring/recovery deviations and all measured or missing costs remain in the original receipts; do not merge this pair with the earlier three-object or historical-baseline results.

## Evidence

- `metrics/per-view.csv`, `metrics/per-asset.csv`, `metrics/scores.json`: full metric values and quality gate.
- `checks/A.json`, `checks/B.json`: rerun integrity and static diagnostics.
- `evaluation-inputs-freeze.json`, `preflight.json`: pre-render contract and input hashes.
- `evaluation-focus.png`: source/overlay comparison for all three views.
- `visual-review.json`: image-review observations, with no post-evaluation edits.
- `OPERATION_LOG.md`: commands, failed path-portability attempt, execution and verification.

Full-resolution renders, room scenes, logs and code snapshots remain in `outputs/operator-chair-cost/evaluation-002/` and `outputs/operator-chair-cost/paired-alignment-003/`. The compact repository archive is `experiments/sam3d-structure-complexity/results/operator-chair-cost-evaluation-002/`.
