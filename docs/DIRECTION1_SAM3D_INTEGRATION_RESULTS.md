# Direction 1 results: SAM 3D Objects integration and five-object evaluation

Updated December 2, 2026.

This is the Direction 1 results document for the
[initial exploration plan](../Agentic_Real2Sim_Initial_Exploration_Plan.md).
It consolidates five completed quality cases and a subsequent metered
operator-chair supplement. **All five Office48 objects are main effectiveness
cases**, with their A provenance disclosed. The supplement reuses a known physical
target; it is not a sixth object and does not replace any original scores. The
scope includes integration feasibility, reconstruction effects, SAM runtime and
the supplement's recorded asset-phase quality/token/time tradeoff. Complete
workflow cost and new independent cohorts remain future work.

## 1. Objective and completed contribution

Research question: can SAM 3D Objects supply useful object assets to the existing
AHa-3D-style reconstruction pipeline?

The implemented route is:

`source RGB + reviewed visible-object mask -> SAM 3D -> native GLB -> import -> bounded alignment -> scene checks/review/freeze -> fixed-view evaluation`.

The route preserves the existing room, other objects and source cameras while
replacing one complete target at a time. Native scale/up/front conventions are
checked before whole-object placement. The adapter records inputs, model/runtime
identity, output artifacts, stage timings and failures. Resident reuse supports
serial requests without reloading the model for every object.

The asset-production fork is the main intervention:

| Stage             | A: procedural asset                                                 | B: SAM asset                                                        |
| ----------------- | ------------------------------------------------------------------- | ------------------------------------------------------------------- |
| Asset production  | Code-authored target, historical or newly authored as labeled below | RGB/mask reconstruction, seed 42 in the main table                  |
| Scene integration | Whole-object normalization, import and bounded placement            | Same paired placement rules                                         |
| Evaluation        | Frozen scene, fixed source cameras, visible-object masks            | Same views, reference masks, occluders and scoring within each pair |

Common postprocessing gives the assets a controlled placement opportunity and
allows their downstream visible-geometry effects to be compared. It does not
turn silhouette scores into direct 3D ground-truth geometry measurements.
The [pipeline guide](STATIC_AB_PIPELINE.md) links the implementation stages.

## 2. Five main cases and evaluation conditions

| Main case      | Scene target ID              | A asset origin                                                  | B main endpoint  | Evaluation frames |
| -------------- | ---------------------------- | --------------------------------------------------------------- | ---------------- | ----------------- |
| Floor cabinet  | `furniture/cabinet`        | Historical procedural geometry from the original furnished room | Existing seed 42 | 210, 255, 285     |
| Guest chair    | `furniture/chair-guest-1`  | Historical procedural geometry from the original furnished room | Existing seed 42 | 30, 195, 240      |
| Desk           | `furniture/desk`           | Fresh standalone procedural authoring, unblinded parent context | Existing seed 42 | 15, 240, 302      |
| Operator chair | `furniture/chair-operator` | Fresh standalone procedural authoring, unblinded parent context | Existing seed 42 | 45, 240, 302      |
| Chandelier     | `lighting/chandelier`      | Fresh standalone procedural authoring, unblinded parent context | Existing seed 42 | 30, 90, 146       |

All five cases are from one physical scene. Each uses one generation frame, two
alignment frames and three distinct evaluation frames. Alignment and evaluation
roles are disjoint per target. Each A/B pair uses the same evaluation frames,
source masks, cameras and common-room occlusion. Native resolution is 1280 x 720;
production rendering uses Blender 5.2.1/Cycles CUDA, 32 samples and binary Object
Index masks. Headline scores are equal-weight means over all three views.
Source-ambiguous ignore regions for the operator chair were frozen before outputs.

The stage sequence and metric definitions are shared. The two recorded studies
are not identical generation experiments: A provenance, source exposure, mask
preparation and one legacy search stopping policy differ. The older search had
a 150-second global callback; the newer one uses iteration limits without that
callback. Both matched their own A/B search rules. See the
[protocol audit](STATIC_AB_PROTOCOL_AUDIT.md) for exact differences. The future
[fresh-A main contract](STATIC_AB_MAIN_PROTOCOL.md) does not retroactively change
these completed cases.

These differences do not prevent a five-case integration-results table. They
prevent describing it as five identically controlled fresh-agent trials or an
unrestricted full AHa-3D versus AHa-3D-plus-SAM system benchmark.

## 3. Primary effectiveness results: seed 42 throughout

Visible Mask IoU is `intersection / union` between rendered and reference target
masks after the fixed valid/ignore policy. Higher values indicate closer agreement
with the source-visible region. Deltas below are absolute IoU differences, not
relative percentages. For example, +0.192804 is about +19.28 percentage points.

| Object         | A provenance                | A Mask IoU | B Mask IoU | B minus A | Interpretation                                       |
| -------------- | --------------------------- | ---------: | ---------: | --------: | ---------------------------------------------------- |
| Floor cabinet  | Historical procedural       |   0.257198 |   0.254622 | -0.002575 | No clear improvement; low absolute overlap           |
| Guest chair    | Historical procedural       |   0.685508 |   0.878312 | +0.192804 | Substantial local silhouette improvement             |
| Desk           | Fresh procedural, unblinded |   0.497606 |   0.506274 | +0.008669 | Small region-IoU gain; mixed secondary/view results  |
| Operator chair | Fresh procedural, unblinded |   0.590724 |   0.646953 | +0.056229 | Improvement in all three evaluation views            |
| Chandelier     | Fresh procedural, unblinded |   0.251397 |   0.206036 | -0.045360 | Regression; A has higher Mask IoU in all three views |

The two chair cases support a bounded observation: SAM can improve source-visible
chair reconstruction in this pipeline. The cabinet, desk and chandelier show
that inserting SAM is not a universal quality improvement. The desk improves in
only one of three views, despite its slightly positive mean. Do not replace these
outcomes with a favorable subset or a pooled claim about all complex objects.

Source derivation:

- Historical A means: [saved A/B summary](../experiments/office48-sam3d-ab/results/a-run-001/summary/summary.json).
- Historical B seed-42 means: average the three matching rows in the
  [saved per-view CSV](../experiments/office48-sam3d-ab/results/agent-run-001/evaluation-per-view.csv).
- Fresh-A cases: [saved comparison CSV](../experiments/sam3d-structure-complexity/results/evaluation-001/metrics/comparison.csv).

### Separate operator-chair cost supplement

A later fresh asset pair, using frame 225 for generation, frames 30/270 for
alignment and the same fixed evaluation frames 45/240/302, reports:

| Metric       |    New A | New B seed 42 | B minus A |
| ------------ | -------: | ------------: | --------: |
| Mask IoU     | 0.580797 |      0.646048 | +0.065250 |
| Boundary IoU | 0.184254 |      0.248763 | +0.064509 |

B improves both metrics in all three views. Both scenes retain 359 checked
non-target objects, native topology and the full camera track. Static checks
have no errors/warnings, but retain two unverified entries for A and one for B;
neither is fully accepted. The existing 0.02 engineering quality margin passes.
This is a known-target supplement with declared technical recovery/dispatch
deviations, not independent physical-object replication. Keep its scores separate
from the original operator-chair row above. See the
[quality archive](../experiments/sam3d-structure-complexity/results/operator-chair-cost-evaluation-002/README.md)
and [quality/cost synthesis](OPERATOR_CHAIR_QUALITY_COST_RESULTS.md).

### Secondary metrics and interpretation

Boundary IoU measures agreement in fixed-width interior boundary bands; the
band is 0.005 of the native image diagonal, or seven pixels here. Precision
penalizes predicted target area outside the reference; recall measures coverage
of the reference target. All values below are three-view means under the same
seed-42 reporting convention.

| Object         | A Boundary IoU | B Boundary IoU | A precision | B precision | A recall | B recall |
| -------------- | -------------: | -------------: | ----------: | ----------: | -------: | -------: |
| Floor cabinet  |       0.168809 |       0.169677 |    0.403831 |    0.403820 | 0.433133 | 0.423272 |
| Guest chair    |       0.158551 |       0.410331 |    0.939841 |    0.909757 | 0.716119 | 0.961941 |
| Desk           |       0.177321 |       0.151139 |    0.572646 |    0.590361 | 0.760886 | 0.778603 |
| Operator chair |       0.215155 |       0.249086 |    0.811346 |    0.792608 | 0.671482 | 0.760105 |
| Chandelier     |       0.251397 |       0.205086 |    0.350431 |    0.247493 | 0.468150 | 0.549653 |

Both chairs improve boundary agreement and recall while losing some precision:
more of the reference silhouette is recovered, with some extra predicted area.
The desk's lower Boundary IoU makes its result mixed. The chandelier's increased
recall comes with substantially lower precision and lower Mask/Boundary IoU;
it is not an overall gain. Its thin reference mask lies entirely within the
boundary band, so Boundary IoU is not independent confirmation of that result.
Cabinet occlusion, small visible regions and mask/calibration uncertainty remain.

The historical secondary metrics are post-hoc analysis of frozen predictions,
not a new primary metric chosen before the original experiment. Their source is
the local [secondary per-asset CSV](../outputs/office48-sam3d-ab/secondary-001/per_asset.csv)
and [analysis protocol](../outputs/office48-sam3d-ab/secondary-001/protocol.json).
The newer metrics are in the committed comparison CSV above. Links under
`outputs/` require the separately preserved local evidence.

### Existing visual evidence

The following plot covers the three fresh-A cases, not all five:

![Desk, operator-chair and chandelier A/B scores](../experiments/sam3d-structure-complexity/results/evaluation-001/figures/comparison.png)

Original-target source/A/B comparison sheets are available locally for the
[cabinet](../outputs/office48-sam3d-ab/a-run-001/review/comparison-cabinet-seed42.jpg)
and [guest chair](../outputs/office48-sam3d-ab/a-run-001/review/comparison-chair-seed42.jpg).
Keep actual source/render/mask comparisons alongside numeric scores.

### Original three-seed results remain supplementary evidence

| Object        | Fixed A Mask IoU | B three-seed mean | Sample seed SD | Mean B minus A |
| ------------- | ---------------: | ----------------: | -------------: | -------------: |
| Floor cabinet |         0.257198 |          0.258628 |       0.004557 |      +0.001431 |
| Guest chair   |         0.685508 |          0.866870 |       0.010135 |      +0.181362 |

Seeds are 42, 43 and 44. The original +0.1814 guest-chair result and the main
table's +0.1928 are both correct for their respective aggregation. The cabinet's
small sign change also reflects seed aggregation, not a new experiment. Seed 42
is used consistently in the main table, not selected as the best result. Preserve
all seeds and the [original report](../experiments/office48-sam3d-ab/results/a-run-001/README.md).
Multiple seeds/views do not create additional physical objects or agent trials.

## 4. Runtime evidence: scope asset production separately

For this integration study, asset-production cost is a valid separate endpoint.
Report initialization, inference, export and asset handling separately from the
common import/alignment/evaluation stages. Final scene scores can still assess
the downstream effect of the generated assets under matched placement.

The completed three-object B batch supplies the following runtime evidence:

| Object         | Inference seconds | Request wall seconds including cleanup | Runtime state                                 |
| -------------- | ----------------: | -------------------------------------: | --------------------------------------------- |
| Desk           |             42.60 |                                 435.89 | First request; includes runtime/model startup |
| Operator chair |             16.25 |                                  26.47 | Same resident model                           |
| Chandelier     |             11.27 |                                  13.34 | Same resident model                           |

Runtime import plus model initialization took **380.40 seconds**, once in this
batch. Total batch wall time was **476.25 seconds** (about 7.94 minutes), from
after immutable-input preflight through request cleanup. First-request startup
is already included in its wall time and must not be added again. The three
requests used the same session/model. These are named-deployment runtime costs,
not full agent/native-review costs or universal inference speeds. Source:
[preserved B batch](../experiments/sam3d-structure-complexity/results/evaluation-001/generation/B-batch.json).

The separate controlled reuse investigation compares repeated fresh SAM workers
with one resident SAM worker. The latest repeated AB and reversed BA runs report
2.58x and 2.60x process-time speedups, or 61.29% and 61.54% reductions, on their
three-request cabinet workload. **Those comparison labels do not mean procedural
A versus SAM B.** This supports reducing repeated model-initialization overhead,
not a measured procedural-modeling speedup. Nodes/conditions differed, and output
equivalence and long-run memory stability remain open. See the
[reuse result ledger](SAM3D_OBJECTS_PROGRESS.md#73-completed-experiment-ledger)
and [reuse protocol](../experiments/sam3d-model-reuse/README.md).

### Metered known-chair supplement: fewer recorded tokens, slower cold production

The new quality-qualified supplement joins actual asset-phase receipts through
native inspection/review, excluding room placement and evaluation:

| Recorded endpoint                                 | A procedural |   B SAM |
| ------------------------------------------------- | -----------: | ------: |
| Asset-production component seconds                |      281.499 | 486.690 |
| Completed CLI task tokens, including cached input |      451,954 |  71,506 |
| Uncached input + output, unweighted diagnostic    |       84,850 |  47,954 |
| Successful placement component seconds, separate  |      175.240 | 365.080 |
| Successful evaluation component seconds, separate |       57.759 |  99.852 |

B uses **84.18% fewer recorded task tokens**, while its cold asset-production
component time is **72.89% longer**. All known asset failure/recovery clocks and
native inspection/review are included; nested tool, startup and inclusive
accounting fields are not added twice. The SAM batch includes 360.771 s of
startup, charged to its only actual attempted request. `reused=false` means this
supplement does not measure a warm resident follow-up or establish a time win.

These are observed component sums and known completed-task usage, not complete
cross-host clocks or total coordinating-agent usage. Failed initial CLI receipts
retain null usage; manual work, setup/queue/transfer and supervisor tokens remain
unmeasured. Cached input and reasoning output are subsets; token counts do not
establish monetary savings. A required external execution/support normalization,
B proceeded after a failed dispatch validation gate, and CLI versions changed.
The original asset-plus-post prospective endpoint remains incomplete. Separate
downstream failures and untimed stages are disclosed in the
[full synthesis](OPERATOR_CHAIR_QUALITY_COST_RESULTS.md) and
[cost archive](../experiments/sam3d-structure-complexity/results/operator-chair-cost-summary-001/README.md).

### Remaining cost evidence boundaries

| Endpoint                                      | Available evidence                                                                                     | Supported reporting                                                           |
| --------------------------------------------- | ------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------- |
| SAM runtime breakdown                         | Existing stage/batch receipts                                                                          | Report measured import/init/inference/export/handling costs with boundaries   |
| Reuse benefit                                 | Existing fresh-worker/resident-worker comparison                                                       | Report the observed workload-specific reduction in repeated startup costs     |
| Procedural A versus SAM asset-production time | Historical case costs remain incomplete; known-chair supplement records 281.499/486.690 s              | Cold component comparison is slower for B; complete clocks remain unmeasured  |
| A versus B token cost                         | Known-chair completed task sums are 451,954/71,506; historical and supervisory usage remain incomplete | 84.18% reduction in recorded task scope; no complete or monetary saving claim |
| Whole reconstruction workflow cost            | No complete matched agent/post-stage accounting                                                        | No end-to-end cost-saving claim                                               |

Executing an already-written A builder is not the cost of authoring that asset.
SAM neural inference itself makes no LLM call, but orchestration/review may;
the whole B route cannot be assigned zero tokens. Existing timing and token gaps
remain explicit. The [prospective cost collector](../scripts/sam3d_objects/COST_COLLECTION.md)
supports receipt collection but cannot reconstruct missing historical costs. The
supplement audits recorded components; it does not fabricate retrospective
inclusive clocks or complete usage for the older five-case experiments.

## 5. Conclusions and boundaries

The completed Direction 1 deliverables establish a working RGB/mask-to-asset
interface, native Blender scene integration, reviewed whole-object alignment,
fixed-view evaluation, and runtime/failure instrumentation. Five physical
objects supply main effectiveness cases; two chair cases show visible-mask and
boundary improvements, while the other shapes retain mixed or negative outcomes.
Resident model reuse has a separate measured engineering benefit.

This supports retaining SAM as an additional asset-production option in the
pipeline. The known-chair supplement adds local evidence of fewer recorded
asset-phase task tokens at improved silhouette quality, with slower cold
production. It does not establish universal superiority over procedural authoring,
a validated complexity-based routing rule, complete pipeline token/monetary
savings or full-system speedup. All cases come from one room. Fixed views were available during source
preparation; the newer A parent context was already exposed to B/development
evidence. There is no independent blind-agent replication or 3D ground truth.
Static checks and visible silhouettes do not certify hidden geometry, dynamics,
texture fidelity or full-room physical acceptance. In particular, retain the
older guest-chair seed-44 open-volume issue and the newer desk/chandelier static
findings; high IoU alone is not asset acceptance.

Report-ready statement:

> We integrated SAM 3D Objects as an alternative asset-production route in an
> AHa-3D-style scene reconstruction workflow and evaluated five Office48 objects
> using matched within-case placement and fixed-view silhouette scoring. With
> seed 42, guest-chair and operator-chair mean Mask IoU improved by 0.1928 and
> 0.0562 respectively; desk performance was mixed, cabinet performance was nearly
> unchanged, and chandelier performance regressed. The cases use two disclosed
> procedural-A provenance conditions. Separate runtime experiments show that
> resident model reuse reduces repeated initialization overhead. These results
> demonstrate integration feasibility and object-dependent quality benefits.
> A subsequent known-operator-chair supplement improved Mask/Boundary IoU by
> 0.0653/0.0645 and reduced recorded asset-phase task tokens by 84.18%, while
> cold component time increased from 281.50 to 486.69 seconds. Full workflow
> time/token savings remain unmeasured.

## 6. Evidence index and current scope

| Evidence                                      | Location                                                                                                                                                                                                                                                                         |
| --------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Integration/workflow code and interfaces      | [Pipeline guide](STATIC_AB_PIPELINE.md), [wrapper/workflow](../scripts/sam3d_objects/README.md), [native importer](../scripts/sam3d_objects/import_blender.py)                                                                                                                      |
| Original cabinet/guest-chair result archive   | [Fixed-A comparison](../experiments/office48-sam3d-ab/results/a-run-001/README.md), [B archive](../experiments/office48-sam3d-ab/results/agent-run-001/README.md)                                                                                                                  |
| Desk/operator-chair/chandelier result archive | [Three-object report](../experiments/sam3d-structure-complexity/results/evaluation-001/README.md), [operation log](../experiments/sam3d-structure-complexity/results/evaluation-001/OPERATION_LOG.md)                                                                              |
| Known-chair metered quality/cost supplement   | [Synthesis](OPERATOR_CHAIR_QUALITY_COST_RESULTS.md), [quality archive](../experiments/sam3d-structure-complexity/results/operator-chair-cost-evaluation-002/README.md), [cost archive](../experiments/sam3d-structure-complexity/results/operator-chair-cost-summary-001/README.md) |
| Exact baseline/protocol differences           | [Compatibility audit](STATIC_AB_PROTOCOL_AUDIT.md)                                                                                                                                                                                                                                |
| Performance history and failure evidence      | [Progress report](SAM3D_OBJECTS_PROGRESS.md)                                                                                                                                                                                                                                      |

The immediate deliverable uses the existing five cases, seed-42 primary tables,
secondary metrics, visual evidence, measured runtime records and the completed
known-chair cost supplement. No additional
object, seed, fresh A attempt or new rendering is required to report this scope.
Future independent quality replication and complete workflow metering remain in the
[optional next-study plan](SAM3D_QUALITY_COST_PLAN.md). Raw frozen evidence and
historical reports retain their original contents; this document is a retrospective
synthesis of retained runs, not a rewrite of the prospective fresh-A contract.
