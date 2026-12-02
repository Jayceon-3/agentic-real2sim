# Operator-chair quality/cost component audit

**Observed result: improved silhouette, fewer recorded task tokens, slower cold asset production.**

| Endpoint | A | B |
| --- | ---: | ---: |
| Mean Mask IoU | 0.580797 | 0.646048 |
| Mean Boundary IoU | 0.184254 | 0.248763 |
| Recorded asset-production seconds | 281.499046 | 486.690110 |
| Successful placement seconds, separate | 175.240220 | 365.079653 |
| Successful evaluation seconds, separate | 57.759480 | 99.852310 |
| Completed CLI task tokens | 451,954 | 71,506 |

The existing silhouette/static-error engineering gate passes, while full static acceptance remains false (A: two unverified checks; B: one). Recorded task tokens decrease 84.18%; cold asset-production component time increases 72.89%. Startup is charged to one actual request. No warm follow-up was measured.

These are known component sums and task-level terminal usage, not complete asset coordinator clocks or total pipeline usage. Failed initial CLI receipts retain null usage. Cached input and reasoning output are subsets. Missing manual, queue/setup/transfer and supervising-agent costs remain unmeasured, not zero. A required external execution/support normalization; B proceeded after failed dispatch validation. Original protocol deviations and diagnostic attempts are retained.

## Files

- `summary.json`: joined quality, clocks, token categories, quality gate, missing coverage and source hashes.
- `components.csv`: every timed asset, placement, evaluation and diagnostic component with its source field.
- `comparison.csv`: A/B numerical endpoint and token breakdown.
- `receipts/`: copies of source JSON receipts; original raw task streams remain under outputs.
- `collector_snapshot.py`: exact retrospective aggregation code.
- `OPERATION_LOG.md`: audit procedure and verification.

Do not add inclusive A recovery totals or nested B startup/request/inference clocks again. Do not add inner renderer clocks to outer process timers. Successful downstream sums exclude separately listed failed attempts and untimed work.

Detailed interpretation: [quality/cost report](../../../../docs/OPERATOR_CHAIR_QUALITY_COST_RESULTS.md).

`completion.json` describes the full output run; this archive README only adjusts the relative documentation link. `archive-manifest.json` binds the archived copies.
