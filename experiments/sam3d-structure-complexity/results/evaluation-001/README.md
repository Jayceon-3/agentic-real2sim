# Compact three-object fixed-view A/B evaluation archive

Completed November 29, 2026. One fresh procedural A and one SAM seed-42 B per
object, with equal-weight means over three preregistered evaluation views.

| Object | A Mask IoU | B Mask IoU | B-A | A Boundary IoU | B Boundary IoU |
| --- | ---: | ---: | ---: | ---: | ---: |
| Desk | 0.497606 | 0.506274 | +0.008669 | 0.177321 | 0.151139 |
| Operator chair | 0.590724 | 0.646953 | +0.056229 | 0.215155 | 0.249086 |
| Chandelier | 0.251397 | 0.206036 | -0.045360 | 0.251397 | 0.205086 |

![Fixed-view comparison](figures/comparison.png)

[Comparison CSV](metrics/comparison.csv), [all per-view scores/counts](metrics/per-view.csv),
[diagnostics](metrics/diagnostics.json), [engineering quality gate](metrics/quality-eligibility.json),
[SVG](figures/comparison.svg), [PDF](figures/comparison.pdf), [operation log](OPERATION_LOG.md).

Operator-chair Mask IoU improves in all three views. Desk is mixed: only one
view improves and mean Boundary IoU drops. Chandelier A exceeds B in all three
views; its thin reference mask lies entirely inside the seven-pixel boundary
band, so Boundary IoU is not an independent confirmation. Only the chair passes
the existing engineering quality gate; complete H3 costs/qualified cost wins
remain unmeasured. Static issues and uncertainty are retained.

This is one scene, one new seed per object and unblinded parent-session A
production. Views are fixed/preregistered, not strictly unseen independent tests.
Source-mask, occlusion/calibration and thin/emissive-edge uncertainty remain.
Desk is middle/borderline, the low group is absent and monitor deferred. The
binary H1 interaction is unavailable. Results support object-dependent local
outcomes, not universal complexity benefits or a full AHa-3D agent benchmark.

## Archive scope

Copied JSON/CSV, plots, freezes and policy/static records retain their original
contents. `archive-manifest.json` maps every copied file to its original path
and matching SHA256. Historical embedded paths continue to describe original
run locations; raw `results-freeze.json` also references unarchived runtime
artifacts and cannot validate the complete run from this compact subset alone.

Source video/masks, generated native/GLB assets, six .blend rooms, all RGB/mask
renders, raw logs, contact sheets and code snapshots remain under
`outputs/sam3d-structure-complexity/` and require separate transfer. No weights,
meshes or raw source RGB are committed in this compact archive. This is reporting
and provenance evidence, not a portable executable artifact bundle.
