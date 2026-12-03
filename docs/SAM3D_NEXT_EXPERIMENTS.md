# SAM 3D Objects: next experiments and decision criteria

Updated: December 1, 2026 (America/New_York).

This plan follows the five directions in the
[initial exploration plan](../Agentic_Real2Sim_Initial_Exploration_Plan.md) and the
[measured progress](SAM3D_OBJECTS_PROGRESS.md). It proposes new experiments;
none of the future results below has been measured. Preserve the completed
Office48 A/B scenes and raw evidence. A valuable conclusion may be a verified
improvement, a reproducible limitation, or a condition under which a tool helps.
Do not define success as obtaining a positive SAM result at any cost.

## Protocol alignment before the next execution

Use [STATIC_AB_PIPELINE.md](STATIC_AB_PIPELINE.md) as the shared stage guide and
[STATIC_AB_PROTOCOL_AUDIT.md](STATIC_AB_PROTOCOL_AUDIT.md) for the differences
between historical A / three-seed headlines and fresh A / seed-42 headlines.
The user adopted **fresh procedural A** on December 1. The authoritative
[main contract](STATIC_AB_MAIN_PROTOCOL.md), `static-fresh-procedural-ab-v1`, uses
the same generation evidence, B seed 42, matched postprocessing and fixed
evaluation. The [quality and cost plan](SAM3D_QUALITY_COST_PLAN.md) is the current
execution roadmap: verify complete measurement first, then use a preselected
new paired cohort for both questions where feasible. No fresh generation,
historical-result replacement or rerun is launched by this documentation.
The seed-42 descriptive table standardizes aggregation only; it cannot silently
turn the existing two A provenance strata into one experiment.

## Measured subset update: November 29

The available three-new-object subset completed fixed-view A/B evaluation:
operator-chair mean Mask IoU +0.056229 (all three views), desk mixed (+0.008669
Mask IoU but worse Boundary IoU), chandelier -0.045360 (all three views). See the
[final comparison](../outputs/sam3d-structure-complexity/evaluation-001/README.md).
This supersedes earlier wording below treating the subset's evaluation as pending;
unrun portions remain plans.

The next evidence-based direction is to replicate the chair gain with category,
source and visibility controls, distinguishing thin open structures from solid
curved assemblies. Keep the current frozen assets/labels unchanged. Scalar
complexity alone is not yet a validated route selector. Blind authoring and
complete cost instrumentation are needed for stronger H1/H3 claims. This planning
update does not authorize additional generation or a new budget.

## Earlier cohort proposals: historical planning context

The November 29 shortlist proposal retained the completed Office48 cabinet/chair
and added four further physical objects. The [shortlist](../experiments/sam3d-structure-complexity/OBJECT_SHORTLIST.md)
contains proposed IDs, source readiness and provisional group assignments.
Its proposed new generation budget was four seed-42 calls. Existing quality was
to be reused without rewriting it; missing original A authoring cost left the
two old H3 entries unmeasured. Planned new efficiency coverage was four objects,
not six; the realized subset still has incomplete cost coverage.


An earlier **H1/H3 structural-complexity** design proposed
three low-complexity and three high-complexity new objects, low texture held
constant and one SAM seed (42) per object. See the
[structural-complexity protocol](../experiments/sam3d-structure-complexity/README.md)
for selection rubric, fresh A authoring, matched placement, six-call budget,
startup accounting and quality-qualified efficiency criteria.

These designs and the four-object/three-seed roadmap below are retained as
planning history, not active allocations. The subsequent three-new-object subset
has already been evaluated; all known outcomes remain exploratory. Old historical
A geometry cannot supply fresh A trials or missing authoring costs for the adopted
main contract. A formal H1 interaction still needs its declared balanced low/high
cohort; the currently suggested three-new-chair replication pilot does not complete
that design. Freeze actual enrollment before any new generation.

## 1. Current evidence and the next research question

Two bounded findings are already available:

1. Resident execution reduced three-request cabinet process time by about 61%
   in the latest order-reversed performance experiments (2.58x/2.60x speedups).
   Output equivalence and long-run memory stability are still open.
2. Under matched post-asset alignment, SAM chair assets improved fixed-view
   visible-mask IoU from 0.6855 to 0.8669 +/- 0.0101 on one Office48 chair.
   The cabinet changed from 0.2572 to 0.2586 +/- 0.0046: no clear improvement.

The primary next questions are: **Does the chair improvement repeat on new
objects, and does SAM reduce measured time or tokens at comparable quality?**
The adopted plan joins Directions 1, 2 and 5. Verification-guided selection is a
later study; Directions 3 and 4 are secondary explanations/interventions when a
failure audit supports them.

This is an object-quality extension with reviewed inputs. Do not present it as
an independent end-to-end AHa-3D agent benchmark, a full-room accepted result,
or a benchmark of training a new model.

## 2. Earlier experiment matrix (backlog, not an active allocation)

| Priority | Experiment | Additional SAM generations | Main decision |
| --- | --- | ---: | --- |
| P0 | Supplement frozen evidence and audit cabinet failure | 0 | Is the observed gain about silhouette boundaries, and what remains unexplained? |
| P1 | Replicate the fixed A/B protocol on four new physical objects | 12: four objects x three seeds | Is improvement repeated beyond the original chair? |
| P2 | Evaluate a frozen verification-guided selector on P1 candidates | 0 beyond P1 | Does conditional tool selection help under matched candidate budgets? |
| P3a | Controlled verifier sensitivity/repair study | 0 | Can structured geometry feedback detect and correct injected errors? |
| P3b | Source-frame intervention, only if the failure audit supports it | Up to 6: two alternate frames x three seeds for one object | Does a specified input-view change improve the same target? |

P1 and P2 share candidate generation. Freeze the P2 rule before new-target
generation, then freeze its per-object choices after development and before
**any P1/P2 evaluation rendering**. Evaluate P1 and P2 together; do not finish
P1 tests and then design a selector from their outcomes. Do not launch every exploration direction
in parallel or spend the next allocation on a large storage investigation.
New generations continue to use resident reuse; quality comparisons must include
first-request/startup and annotation costs where relevant.

## 3. P0: strengthen and diagnose the completed result

Use only existing frozen images, masks, scenes and placements. Do not rerun
alignment or select seeds/frames from evaluation scores.

- Retain visible Mask IoU as the existing primary metric. Add Boundary IoU and
  mask precision/recall as explicitly post-hoc, secondary analyses. Choose and
  record boundary-band width, raster, ignore-mask policy and empty-mask handling
  once for all A/B candidates before computing the new comparisons. Do not sweep
  widths and report the most favorable value. A possible fixed setting is a band
  of 0.5% of the full-image diagonal, rounded to pixels, used uniformly; justify
  it as a protocol choice rather than a learned optimum.
- Show per-view/per-seed outcomes alongside object means. Small visible cabinet
  masks, especially source 210, are sensitive to pixel and occluder errors.
  Preserve all three existing views and the negative/near-zero comparisons.
- Audit source-mask ambiguity, common-room occluders, coordinate conventions and
  source/generated isolated geometry separately. Additional isolated renders
  help inspect shape, but cannot be scored against a visible-only source mask
  as if it were amodal ground truth.
- Report the B chair-44 open-mesh issue alongside its silhouette score. Rendering
  quality and collision-geometry validity are different outcomes.
- Fix the Windows/WSL receipt-path serialization for future runs, preserving
  the completed run's original receipts, code snapshots and compatibility log.
  Keep numeric search/render policy unchanged during this infrastructure fix.

Metric reference: [Boundary IoU (CVPR 2021)](https://openaccess.thecvf.com/content/CVPR2021/html/Cheng_Boundary_IoU_Improving_Object-Centric_Image_Segmentation_Evaluation_CVPR_2021_paper.html).
This supports the metric definition, not a claim of measured improvement here.

Deliverables: a secondary-metric CSV, annotated comparison sheets and a short
cabinet failure note with evidence supporting or rejecting each hypothesis.
An unexplained cabinet outcome is acceptable. Extra metrics alone are not a new
algorithmic improvement, and the original views remain seen fixed evaluation.

## 4. P1: confirm the quality result on new targets

### Intake and scope before generation

Target four **new physical objects**, ideally two chairs with different shapes
and two storage objects, across at least two additional source videos/scenes.
This is a proposed minimum, not an established significance/power calculation.
Confirm availability before promising the exact count:

- Existing authored A room/target geometry with stable semantic IDs and a
  defensible source-authoring record, plus an existing source-camera cache.
- One usable generation frame, two distinct development views and three distinct
  evaluation views, with reviewed native-resolution masks and fixed occluders.
- Sufficient viewpoint/visibility variation; target identity and selection reasons
  recorded before seeing SAM output. Record candidates excluded at intake and why.

Repeated instances of the same chair design in Office48 may be useful pipeline
checks but do not establish independent shape generalization. Monitor/divider/TUM
input folders are candidates, not automatically complete A/B cases; their matching
A geometry, cameras and target identity must be verified first. If only two new
objects are feasible, report a smaller replication rather than inflating the
sample count or authoring an entire new room just to meet a quota.

### Fixed protocol

- For each object, keep one frozen original procedural A asset and generate B
  seeds 42/43/44 from one frame. Freeze inputs before inference.
- Reuse the original numeric alignment loss, bounds and budget where scene scale
  permits. Bounds expressed in scene metres are not automatically transferable
  between uncalibrated scenes. If a new scene needs bounds normalized to original
  target dimensions, declare that change before running either A or B there,
  apply it equally, and label the new protocol version. Do not silently pool it
  with Office48 as an identical physical-scale experiment.
- Freeze per-target facing/support priors from source evidence, never from test
  scores. Preserve meshes/materials and all non-target objects. Keep final
  rendering and static-check settings matched within each comparison.
- No evaluation RGB, masks, scores or screenshots enter new placement decisions
  after the split is locked. An operator without prior test-view context is
  preferable. Log access and call the split fixed rather than unseen if this
  cannot be enforced. Current Office48 remains development/exploratory evidence.
- One A is not repeated three times. B seeds are within-object generation
  variability. Preserve generation/search failures and timeouts; report attempted,
  completed and valid counts rather than averaging only convenient successes.

### Report and decision

Primary outcome is per-object B-minus-A mean visible IoU, with every B seed
reported. Secondary outcomes are Boundary IoU, view-level consistency, static
validity, annotation effort, inference/placement time, memory and retry counts.
Aggregate at the physical-object level; show scene and shape-family grouping.
Seeds and video frames are not independent object samples. Do not claim
statistical significance from this small study or retrofit a favorable threshold.

Interpretation rules fixed before new evaluation:

- If all three B seed means exceed A on both new chair shapes, report repeated
  evidence for that tested chair family, alongside all view failures. Otherwise
  report mixed results and investigate the documented conditions.
- Keep storage outcomes separate even if they are flat or negative. A high
  chair score does not erase storage failures.
- An overall negative result remains useful: it can bound when generative assets
  should be used and motivate a verified selector rather than universal replacement.

## 5. P2: verification-guided asset choice with a fair budget

This is the proposed system improvement, not an already verified contribution.
Freeze the selector before inspecting P1 evaluation results. Use Office48 for
implementation/development only.

For the primary low-cost selector, compare A with **B seed 42**, chosen in advance.
Select B only if its development-view mean Mask IoU exceeds A by at least 0.02
absolute IoU; otherwise retain A. The 0.02 margin is a proposed engineering
indifference band, not a significance threshold. Record the fixed rule now;
do not adjust it on P1 test results. A target marked invalid by preregistered
support/collision requirements is ineligible; unresolved checks are explicitly
reported, not silently converted to valid/invalid after viewing scores. For a
render-only task, an open-volume check can remain an unresolved secondary flag;
for a collision-certified task it cannot count as a certified candidate.

| Policy | Candidate access | Selection information |
| --- | --- | --- |
| Always A | Same pool, choose A | No score-based switching |
| Always SAM | Same pool, choose B seed 42 | No score-based switching |
| Verification-guided | Same A + B seed 42 pool | Two development-view scores and fixed validity rule only |

If B generation fails, record it. A declared A fallback may be reported as an
operational fallback, but must not be relabeled as successful SAM generation.
Report both policy failure/coverage and scores; do not silently drop failed tasks.

Freeze selected scene identities **before any P1 evaluation renders**. Then use
one shared set of final renders for the policies. Do not call the evaluation-best
candidate a selector. Seeds 43/44 support a separate robustness analysis with
all outcomes retained. A best-of-three policy, if explored, needs a matched
best-of-three comparator and explicit extra generation/verification cost.

A successful result would be a positive object-level mean delta versus both
fixed policies, with no additional validity failures on the declared new set.
If hybrid ties always-SAM or always-A, report no verified aggregate selection
advantage. Explain individual choices without turning them into a universal
claim. With four objects, this is a small prospective study, not a broad benchmark.
Generating both routes to simulate selection does not establish an inference
cost saving; saving calls requires a separately evaluated pre-generation gate.

## 6. P3a: controlled verifier sensitivity and repair

Use this as a low-compute alternative if new matching A scenes are unavailable,
or after P1/P2. It addresses initial Directions 2, 4 and 5 without new SAM calls.

- Select four fixed reference assets (A/B seed-42 chair and cabinet). Save their
  original-camera reference masks as **synthetic projection ground truth**.
- For each, inject eight predefined perturbations: scale 0.8/1.2, X translation
  +/-0.10 m, Y translation +/-0.10 m, and yaw +/-15 degrees, for 32 cases. These
  magnitudes are Office48-specific; record support/contact treatment and do not
  claim measured physical units. Original masks plus repeated baseline renders
  test numeric repeatability; even large hidden perturbations may be undetectable.
- Measure detection on synthetic masks, false alarms on unperturbed renders and
  sensitivity by perturbation/visibility. Separately evaluate real source masks.
  A perturbation may improve an imperfect real-source fit, so it is not always a
  known-wrong real reconstruction. Keep the two experiments distinct.
- For repair, use no-repair, random proposal and verifier-guided search with the
  same fixed 96 development-verifier calls and identical bounds per case.
  The repair method receives neither injected inverse transforms nor synthetic
  ground-truth pose. Do not start it from the known reference solution.
- Freeze repaired outputs before evaluation; report recovered error, paired-view
  IoU, failed repairs, final static issues and calls/time for all 32 cases.

A positive result supports bounded verifier-guided correction of injected errors.
It does not establish correct hidden geometry, metric calibration, or superiority
over VLM feedback unless a matched VLM control is actually run. IoU alone must
not label an error as specifically scale versus translation versus geometry.

## 7. P3b: frame selection as a targeted intervention

Run only if the audit identifies an input-view limitation worth testing. Freeze
two alternative generation frames before generating their outputs: for example,
a less-occluded frame and a different useful viewpoint. They must be disjoint
from repair/evaluation views. Use three matched seeds per frame, giving at most
six new assets for one object, plus the existing original-frame candidates.

Use original plus two alternative generation frames as the experimental factor;
keep masks' review standard, source/model/configuration, resident execution,
alignment, occluders and scoring identical. Define a measurable frame-ranking
rule using only available evidence (visible pixel area, truncation and sharpness;
do not invent an occlusion percentage without a supported estimate). Compare
against the original fixed frame and a preselected alternative. Once a new ranking
rule is developed on this object, validate it on a different object before
claiming general frame-selection benefit. Known fixed test views stay exploratory.
If the source lacks a useful alternate view, report that limit rather than
manufacturing candidates or excluding the difficult target after scoring.

## 8. Minimum reportable package and stopping rules

The current minimum report already contains a validated short-batch speed
improvement and a local chair silhouette improvement with a cabinet counterexample.
To strengthen the quality contribution, prioritize **P0 -> P1/P2 jointly**,
with the P2 rule and choices frozen before the shared evaluation. If P1
intake is infeasible, use **P0 -> P3a**, and state that this verifies a controlled
repair mechanism rather than new-object generative generalization.

For every experiment retain a versioned manifest, code/configuration identities,
predeclared budget, all attempted outcomes, per-object/view/seed scores, frozen
selection, review images, raw logs and timing boundaries. Use a new output
folder; archive compact summaries in Git and distribute large evidence separately.
No model training, new whole-room reconstruction, 20-request memory campaign,
GPFS diagnosis or full dynamics simulation is needed to answer the primary next
question. Keep those as a systems backlog, not dependencies for the quality study.

Do not regenerate until a winner appears, redefine the cabinet out of the current
results, optimize using evaluation views, or choose metrics only because they
favor SAM. Stop a line of work when its preregistered result is negative or
resources are exhausted; report the result and limitations rather than widening
the search silently. Any changed hypothesis starts a new development experiment.
