# Compact fixed-original Office48 A/B result archive

Completed November 29, 2026. A retains one historical procedural asset per target;
B has seeds 42/43/44. Each score is a three-fixed-view mean.

| Object | A Mask IoU | B Mask IoU +/- seed SD | B-A |
| --- | ---: | ---: | ---: |
| Cabinet | 0.257198 | 0.258628 +/- 0.004557 | +0.001431 |
| Guest chair | 0.685508 | 0.866870 +/- 0.010135 | +0.181362 |

[Summary CSV](summary/summary.csv), [paired views](summary/paired-views.csv),
[completion](completion.json), [policy audit](policy-equivalence-audit.json),
[operation log](OPERATION_LOG.md). Existing B archive: [agent-run-001](../agent-run-001/README.md).

Copied records retain their historical content/path conventions. Native scenes,
RGB/masks, raw logs/search traces and source inputs remain under
`outputs/office48-sam3d-ab/a-run-001/` and require separate transfer. This archive
is reporting evidence, not an executable reconstruction bundle. Its manifest
records original relative source paths and matching SHA256 values.

Historical A authoring cost is missing. View/seed samples are not independent
objects/rooms or blind agent runs. Fixed views were visible during annotation.
Cabinet gain is small relative to seed variation. Static checks and visible IoU
do not establish dynamics, hidden geometry, appearance or full-room acceptance.
The new three-object fresh-A study is a different protocol and is kept separate.
