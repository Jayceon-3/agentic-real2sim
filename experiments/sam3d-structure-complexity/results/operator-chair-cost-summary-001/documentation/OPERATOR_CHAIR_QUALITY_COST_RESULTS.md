# Operator-chair supplement: quality and asset-production cost

Updated December 2, 2026 (America/New_York).

The completed supplement supports a specific tradeoff: **SAM improves the
operator-chair silhouette and uses fewer recorded authoring/dispatch/review
tokens, but this single cold-start run takes longer in the measured
asset-production components.** It does not demonstrate a time or monetary saving.

This is another asset pair for the existing Office48 operator chair, not a sixth
physical object. Keep the original five-object results and their provenance in
the [Direction 1 report](DIRECTION1_SAM3D_INTEGRATION_RESULTS.md). This supplement
does not replace the earlier operator-chair scores.

## Quality prerequisite

Both routes used frame-225 RGB/mask, the same target-removed room, alignment
frames 30/270 and fixed evaluation frames 45/240/302. Native meshes and materials
were frozen before room placement. Only whole-object translation, Z yaw and
uniform scale were fitted, under identical rules. Final scores are equal-weight
means over all three evaluation views, with the existing seven-pixel boundary
band and source-defined ignore policy.

| Endpoint | A procedural | B SAM seed 42 | B minus A |
| --- | ---: | ---: | ---: |
| Mask IoU | 0.580797 | 0.646048 | +0.065250 |
| Boundary IoU | 0.184254 | 0.248763 | +0.064509 |
| Precision | 0.798675 | 0.791320 | -0.007355 |
| Recall | 0.671078 | 0.759920 | +0.088842 |
| Static errors / warnings / unverified | 0 / 0 / 2 | 0 / 0 / 1 | Full static acceptance remains false |

B improves both IoUs in every evaluated view. The existing engineering gate
passes: neither B mean is below A by more than 0.02, and neither scene has static
errors or warnings. Both still lack the upstream scene-facing review marker;
A additionally retains original open surfaces. This gate is not a statistical
equivalence test or certification of physical, hidden-geometry or texture quality.
Frame 302 remains weak for both, and B's material appears lighter than the source.
See the [frozen quality report](../experiments/sam3d-structure-complexity/results/operator-chair-cost-evaluation-002/README.md).

## Asset-production cost, excluding room placement and evaluation

The endpoint includes authoring or dispatch, tool execution, failed technical
attempts/recovery, native technical inspection and final metered native review.
Values are **sums of recorded non-overlapping components**, not an inclusive
cross-host wall clock. Existing receipts and terminal task usage were audited;
no new model call, generation or rendering was needed for this synthesis.

| Measured component, seconds | A | B |
| --- | ---: | ---: |
| Initial failed CLI launch / model request | 0.001 | 4.975 |
| Main authoring / dispatch CLI | 222.548 | 17.465 |
| External failed build recovery | 10.748 | — |
| Metered support-normalization decision | 9.247 | — |
| Successful support-normalized build | 15.610 | — |
| SAM batch, including startup and cleanup | — | 432.345 |
| Native technical inspection/contact-sheet preparation | 8.267 | 17.198 |
| Metered native review CLI | 15.079 | 14.708 |
| **Asset-production component sum** | **281.499** | **486.690** |

B takes **1.729 times** the recorded A component time, or **72.89% longer**.
The existing 1.25x A/B time-win threshold is not met. The SAM batch's
runtime import/model initialization is **360.771 s**, already inside its
432.345-s batch duration; inference is 61.937 s. Despite the runner's
`resident_reuse` mode name, its sole request records `reused=false`.
There is one actual attempted request, so startup is charged fully to N=1.
There is no measured warm follow-up request in this supplement. Neither
subtracting startup nor borrowing old warm trials establishes a time win here.

A's main CLI includes its internal Blender attempts. Its 258.152-s
`accounted_active_seconds` field is the sum of authoring and the three recovery
components, not another duration to add. B's request, startup and inference
durations are nested diagnostics and are not added to the batch a second time.

## Recorded LLM task tokens

| Receipt scope | A total tokens | B total tokens |
| --- | ---: | ---: |
| Main authoring / dispatch | 407,319 | 47,758 |
| Support-normalization decision | 21,137 | — |
| Native review | 23,498 | 23,748 |
| **Known completed task sum** | **451,954** | **71,506** |

The recorded task total falls by **84.18%**. It is inclusive input plus output;
cached input and reasoning output are subsets, not additional tokens:

| Usage category | A | B |
| --- | ---: | ---: |
| Input, including cached input | 441,491 | 70,565 |
| Cached input subset | 367,104 | 23,552 |
| Output, including reasoning output | 10,463 | 941 |
| Reasoning output subset | 3,101 | 351 |
| Uncached input + output, unweighted diagnostic | 84,850 | 47,954 |

The last diagnostic decreases by **43.48%**; it is not a billing formula.
Usage is from one terminal summary per fresh CLI task, independently re-extracted
from its raw event stream, not inferred from code length or the sum of cumulative
stream records. API-call counts and monetary charges are unavailable.

Initial failed `A-author-001` and `B-dispatch-001` receipts have null usage and
remain null. Their recorded time is included above; missing usage is not assigned
zero. Supervising-agent coordination, manual validation, preparation, transfer,
queue/environment setup and inter-step gaps lack complete time/token coverage.
Thus **84.18% is a reduction in the recorded task scope, not a fully measured
asset-phase, pipeline-wide or monetary saving**. SAM inference itself makes no
LLM request, but B's dispatch and review are included and are not zero-token work.

## Import, alignment and evaluation are separate endpoints

| Recorded successful downstream components, seconds | A | B |
| --- | ---: | ---: |
| Room/native geometry export | 6.332 | 28.451 |
| Bounded CPU alignment fit | 15.150 | 160.884 |
| Room import and integrity/static checks | 42.825 | 69.828 |
| Two-view alignment rendering, outer process timer | 110.934 | 105.916 |
| **Successful placement component sum** | **175.240** | **365.080** |
| Pre-evaluation scene recheck | 15.591 | 42.287 |
| Three-view evaluation rendering, outer process timer | 42.169 | 57.565 |
| **Successful evaluation component sum** | **57.759** | **99.852** |

These timers include the measured process wrapper; inner renderer timers are
not added again. Separate additional diagnostic attempts record 49.269 s of
A placement work, and 16.608/17.379 s of A/B failed evaluation-adapter checks.
The interrupted A alignment render has no completed outer timer. Compiler,
scoring/report generation, supervisory review and manual work are not completely
timed or token-metered. Some checks ran concurrently; component sums are not a
calendar elapsed time. Do not present any downstream sum as a complete workflow
cost or fold it into the asset-only token/time comparison.

## Interpretation and protocol limits

Both main tasks used `gpt-6.1-sol` with high reasoning effort, but CLI versions
changed. A needed external execution after WSL launch failure and a separately
metered generic root-support normalization. B's dispatch returned `ready=false`
after its read-only validation failed; subsequent generation/validation proceeded
externally. These are preserved deviations, not a clean fully autonomous trial.
A Blender work ran locally on Windows/WSL; B inference ran on a cluster A40.
The measurements characterize this deployment and receipt scope.

The user requested this narrower asset-only synthesis retrospectively. The
original ledger's prospective asset-plus-post endpoint is not retroactively
declared complete. The quality margin and time-win threshold were preserved.

Report-ready conclusion:

> On the known Office48 operator-chair supplement, SAM improved mean Mask IoU
> by 0.0653 and Boundary IoU by 0.0645 under matched downstream evaluation.
> Recorded asset-authoring/dispatch/review task tokens decreased from 451,954
> to 71,506 (84.18%), while cold asset-production component time increased from
> 281.50 to 486.69 seconds. This supports a local silhouette/token tradeoff and
> retaining SAM as an alternative asset tool; it does not establish a cold-start
> speedup, complete workflow savings or a general result across object families.

## Reproduction and evidence

Run the read-only retrospective aggregator with a new output directory:

```bash
python3 experiments/sam3d-structure-complexity/cost_summary.py \
  --root outputs/operator-chair-cost \
  --alignment outputs/operator-chair-cost/paired-alignment-003 \
  --evaluation outputs/operator-chair-cost/evaluation-002 \
  --out outputs/operator-chair-cost/cost-summary-001
```

It checks the original ledger chain, frozen quality/scene/native identities,
receipt artifact hashes and terminal usage, then produces component CSVs and a
machine-readable summary without modifying historical evidence. An existing
output directory is rejected. The [compact cost archive](../experiments/sam3d-structure-complexity/results/operator-chair-cost-summary-001/README.md)
retains receipt copies and provenance; complete raw streams and large assets
remain under `outputs/`. Missing measurements and both diagnostic-attempt
subtotals remain visible in `summary.json`.
