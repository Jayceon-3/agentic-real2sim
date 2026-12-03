# SAM 3D Objects: Integration Progress and Performance Evaluation

Updated: December 2, 2026. Dates in the narrative use America/New_York;
raw reports retain their original timestamps. This is a report and presentation
source document, based on repository code, commit history, local artifacts and
the supplied Great Lakes failure logs. It is not a claim of final scene acceptance.

Compact Git-reporting archives are available for the
[original fixed-A comparison](../experiments/office48-sam3d-ab/results/a-run-001/README.md)
and [new three-object evaluation](../experiments/sam3d-structure-complexity/results/evaluation-001/README.md).
Full `outputs/` artifact links below require separately transferred local data.

The dedicated [Direction 1 results document](DIRECTION1_SAM3D_INTEGRATION_RESULTS.md)
consolidates all five Office48 targets as main integration/effectiveness cases,
using seed 42 and explicit A provenance. It separates SAM runtime/reuse evidence
from the subsequent known-chair supplement's recorded asset-phase cost comparison.
That supplement shows fewer measured task tokens with slower cold production;
complete workflow savings remain unmeasured. This is the current reporting
deliverable; additional cohorts are optional future studies.

December 1 protocol clarification: the +0.181362 guest-chair gain uses historical
A and a three-seed B mean; +0.056229 for the operator chair uses fresh unblinded
A and one B seed. These are two local observations, not identical baseline trials.
The [protocol audit](STATIC_AB_PROTOCOL_AUDIT.md) distinguishes common pipeline
stages from baseline identity and reports a seed-42 cross-check (+0.192804 for
the historical guest chair). No frozen result was changed. The user selected fresh
procedural A for future primary cohorts on December 1; the
[adopted main protocol](STATIC_AB_MAIN_PROTOCOL.md) and
[quality/cost plan](SAM3D_QUALITY_COST_PLAN.md) govern new work. Existing rows retain
their historical/unblinded status and incomplete cost coverage.

## 1. Executive summary

We added an operational SAM 3D Objects reconstruction route around the pinned
AHa-3D baseline: source frame and reviewed object mask, GPU generation, native
GLB export, and explicit import into an existing editable Blender scene. The work
includes environment compatibility handling, staged orchestration, provenance,
artifact preservation, performance instrumentation and an experimental reusable
model session.

The initial performance question was whether single-object generation was slow
because of inference or startup. Repeated fresh-process measurements showed
that runtime import and model initialization dominated, accounting for roughly
87–92% of wrapper time in the five-trial cabinet experiment. We then compared
three independent processes with one process retaining its model for three
serial requests.

The latest performance AB and BA experiments measured **2.58x and 2.60x speedups**, respectively,
for completing the same three cabinet requests. Total process time decreased by
approximately **61%**. Later requests in the resident process spent approximately
**12.5 seconds in inference**. Post-cleanup PyTorch allocated memory remained
stable over three requests. These observations support serial model reuse;
they do not establish long-term memory stability, visual equivalence, or a
universal speedup across objects and machines.

| Question | Current answer | Evidence boundary |
| --- | --- | --- |
| Can SAM 3D Objects run in the project environment? | Yes, official-input and cabinet outputs were generated on A40 | Specific recorded environment and upstream revision |
| Can its GLB enter an AHa-3D-compatible Blender scene? | Yes; six Office48 B replacements were subsequently aligned, inspected and scored | Fixed room, reviewed masks and bounded post-asset search; no full-room acceptance |
| Is fresh-process startup significant? | Yes, startup dominated repeated cabinet runs | Fresh process is not a cold filesystem/cache |
| Does model reuse help? | Yes, approximately 2.6x in the latest three-request AB/BA comparisons | Fixed cabinet, seed 42, serial execution, two allocations |
| Does retained memory grow after every request? | No allocated-memory growth in the three-request pilots or the later six-request chair/cabinet batch | Longer sequences and controlled mixed-input state-equivalence tests remain open |
| Are fresh/reused outputs identical? | Pose files match in the repeated-input reuse pilots; GLB and splat bytes differ | Geometric and visual fresh/reused equivalence remain unmeasured |
| Does SAM improve object quality? | Fixed Office48 chair mean IoU improves by 0.1814; cabinet changes by only 0.0014 | One physical target per category; fixed views, not an independent agent benchmark |

### 1.1 November 26–29 update: matched Office48 object evaluation

The project now has a staged quality comparison in addition to the earlier
startup/reuse measurements. These are different experiments: in Section 7,
performance A/B means **fresh process versus resident process**; below, quality
A/B means **original procedural geometry versus SAM-generated geometry**.
Do not combine their denominators, timing scopes or claims.

The fixed original A cabinet and guest chair were authored by the earlier agent
with Blender Python/RoomKit geometry, not SAM 3D and not a newly rerun baseline
agent. The historical agent searched the asset index and authored source-shaped
parts when inspected candidates did not match. B uses one reviewed RGB/mask
input per target and SAM seeds 42/43/44. One A asset per object is compared with
three B assets per object; repeating A renders would not create independent runs.

| Object | Original A mean IoU | SAM B mean IoU +/- sample SD | B minus A |
| --- | ---: | ---: | ---: |
| Floor cabinet | 0.257198 | 0.258628 +/- 0.004557 | +0.001431 |
| Entrance-side guest chair | 0.685508 | 0.866870 +/- 0.010135 | +0.181362 |

Each asset's score is the equal-weight mean over its three fixed evaluation
views. B mean/std summarize the three per-seed means; A has no estimated sample
SD. All nine chair seed/view comparisons exceed A. The chair improvement is
18.14 percentage points of IoU. The cabinet's small mean difference is below B's
seed SD; it is descriptive evidence of no clear improvement, not a significance
test. Do not pool these two categories to conceal the cabinet result.

**What was controlled.** Both conditions use the same locked room, source cameras,
reviewed visible masks, target IDs, development views, non-target occluders,
numeric transform/loss/search calls and final renderer. Assets receive positive
uniform scale, upright yaw, whole-object translation and original support-height
constraints. A original-world triangles are normalized to the B native-front
convention; original mesh data is preserved. The A loss/transform, differential
evolution/Powell calls and renderer ASTs match the selected B snapshots. This
is post-asset alignment fairness; original A authoring and B single-image
conditioning did not have identical generation evidence or authoring histories.

| Target | Generation frame for B | Development frames | Evaluation frames |
| --- | ---: | --- | --- |
| `furniture/cabinet` | 302 | 240, 270 | 210, 255, 285 |
| `furniture/chair-guest-1` | 225 | 0, 270 | 30, 195, 240 |

B placements/scenes were frozen on November 26 and A on November 29, each before
its own evaluation renders. No subsequent evaluation-based placement changes
were made. Actual source-aligned and isolated plan/front/side views were inspected.
Production rendering used Blender 5.2.1 LTS, NVIDIA T550 Laptop GPU CUDA, Cycles,
1280 x 720, 32 samples and render seed 0. Source frame n maps to Blender n+1;
all 303 source-camera poses were checked by the shared renderer.

**What the metric measures.** The primary metric is visible Mask IoU:
`|rendered_mask intersect reviewed_source_mask| / |rendered_mask union reviewed_source_mask|`.
It measures 2D projected visible-region agreement under the fixed camera and
occlusion, including shape and placement effects. It does not measure hidden
surface correctness, texture fidelity, calibrated 3D dimensions or full-room
accuracy. Cabinet source 210 has little visible target area; common-room
occluder mismatch and mask uncertainty matter. Boundary IoU and precision/recall
are post-hoc secondary analyses, not already computed results. The standalone
[secondary scorer](../experiments/office48-sam3d-ab/SECONDARY_METRICS.md) is now
implemented with a fixed seven-pixel boundary band, empty/ignore handling,
primary-score consistency checks and cabinet visibility/error diagnostics.
Synthetic tests and real 8-candidate/24-view identity preflight pass; this code
validation does not constitute measured real secondary scores.

**Validity and limitations.** Both A scenes and five B scenes have no reported
static placement issues. B chair seed 44 contains open components, so volume
inside/outside checks are incomplete; it remains in the score set. Static checks
are not dynamics certification. Original target bounds are shared layout priors,
not geometric ground truth. Fixed evaluation views were visible during earlier
annotation, and the ongoing agent session was not blinded. Seeds/views are not
independent rooms or independent AHa-3D agent sessions. These results support a
local chair silhouette improvement, not universal SAM quality gains or agent
success-rate/cost claims. Historical A authoring costs are not available and
must not be treated as zero.

**Operational evidence.** The mixed-object B generation batch completed all six
requests in one resident session in 423.34 s, including first model initialization
and request cleanup but excluding queue/process startup. Only the first request
reports `reused=false`; the remaining five report true. Allocated cleanup memory
is constant across these six requests, while reserved memory increases once and
then plateaus. There is no matched fresh-process mixed-input control, long-run
leak estimate or demonstrated absence of state contamination. The batch's
historical `quality_acceptance: not_assessed` is an inference-stage record;
subsequent scene evaluation is recorded separately and does not rewrite it.

A freeze initially failed on Windows-style inspection paths under Linux. Original
receipts were retained and only path separators normalized. An initial evaluation
invocation stopped before rendering because the freeze did not yet exist. The
successful freeze predates all scored renders; no geometric retry followed.
B also retains development/debug attempts in its operation journal.

Evidence: [A/B report](../outputs/office48-sam3d-ab/a-run-001/README.md),
[summary CSV](../outputs/office48-sam3d-ab/a-run-001/summary/summary.csv),
[paired-view CSV](../outputs/office48-sam3d-ab/a-run-001/summary/paired-views.csv),
[A operation log](../outputs/office48-sam3d-ab/a-run-001/OPERATION_LOG.md),
[B report/log entry](../outputs/office48-sam3d-ab/agent-run-001/README.md),
[policy equivalence audit](../outputs/office48-sam3d-ab/a-run-001/policy-equivalence-audit.json).
Compact B records and historical scripts are archived under
[results](../experiments/office48-sam3d-ab/results/agent-run-001/README.md) and
[reproduction](../experiments/office48-sam3d-ab/reproduction/agent-run-001/README.md).
The latest A evidence is currently in ignored local outputs; an ordinary Git
clone does not include it. Preserve/distribute that evidence separately.

### 1.2 November 29: three new B assets imported and aligned

The user deferred the TUM monitor and completed three seed-42 SAM requests for
Office48 desk, operator chair and chandelier. Downloaded batch 66998716 retains
one process/session/model, reuse false/true/true, and total batch wall time
476.247 s including first runtime/model startup and cleanup. Raw generation
records and native assets are preserved. A new post-asset entry point inspects
native geometry, fits whole-object transforms using only the two frozen
alignment views, imports each asset into a separate target-removed common room,
and renders/checks those development views.

| Object | Mean alignment Mask IoU | Mean alignment Boundary IoU | Current limitation |
| --- | ---: | ---: | --- |
| Desk | 0.657328 | 0.291165 | Approximately 11.9 mm sampled penetration into each of two fixed folios |
| Operator chair | 0.706140 | 0.321088 | No collision error; stock checker lacks a saved orientation tag despite external native-view review |
| Chandelier | 0.218472 | 0.218093 | Native chain gap/open geometry and approximately 51.3 mm sampled ridge-beam penetration |

These means describe two optimized **alignment** views, not final evaluation
or an A/B quality gain. Native masks are 1280 x 720; Boundary IoU uses the same
seven-pixel band. Original non-target objects, all 303 camera poses and imported
native vertex/topology binding pass their checks. Native materials are retained;
no mesh repair, quality-driven regeneration, prop movement or bound expansion
followed inspection. Static diagnostics do not grant room acceptance. Scene and
placement hashes were frozen after review and before any final evaluation.

The desk remains borderline/middle complexity rather than an enrolled low-group
H1 object. This three-object B subset does not complete the 3+3 binary pilot.
Matched fresh A authoring/cost and final evaluation remain pending, so H3
quality-qualified efficiency is not yet measured. Hash verification reads frozen
files as bytes; no evaluation image/mask was decoded or visually inspected in
this stage. Two report-only scorer-adapter errors were corrected and retained
in the journal without changing any scene or rerendering.

Evidence: [B alignment report](../outputs/sam3d-structure-complexity/B-alignment-001/README.md),
[operation log](../outputs/sam3d-structure-complexity/B-alignment-001/OPERATION_LOG.md),
[alignment CSV](../outputs/sam3d-structure-complexity/B-alignment-001/alignment-metrics.csv),
[candidate freeze](../outputs/sam3d-structure-complexity/B-alignment-001/frozen-candidates.json),
and [post-asset code/procedure](../experiments/sam3d-structure-complexity/POST_ASSET.md).
Large artifacts remain local ignored outputs and require separate distribution.

### 1.3 November 29: fresh standalone A assets, before room import

Three fresh procedural A assets are saved and native-frozen in
`outputs/sam3d-structure-complexity/A-assets-001/`: desk, operator chair and
chandelier. New Blender/RoomKit code uses generation-frame RGB/masks and shared
numeric priors; no B mesh/placement, historical target builder/mesh, catalog
target or image-to-3D route is used for current construction. Each target is
built in a separate empty Blender process and saved as editable `asset.blend`
and static `object.glb`. No common room, A placement or final evaluation is part
of this stage. Hidden chair parts and uncertain candle count are explicitly
inferred completions rather than recovered geometry.

Actual save/reopen, semantic-scope and GLB round-trip checks pass for all three.
Two-way nearest-vertex export errors are at most 1.20e-7 m. Six native views and
source/native contact sheets per object were inspected. The first desk geometry
validator was sensitive to object enumeration order; its failure/log was kept,
the check was corrected, and export resumed from the unchanged saved asset.
No quality-based geometry regeneration occurred. Native hashes were frozen
before room import; the prior B scenes/freeze remain unchanged.

**Methodological limit:** the same parent conversation had already seen B and
alignment views. Fresh Blender processes/builders do not constitute isolated
blind authoring-agent sessions. Treat this as an unblinded exploratory procedural
A realization, not the preregistered ideal independent-agent benchmark. Exact
model deployment/reasoning configuration, API latency and tokens are unavailable.
Measured dispatch-to-first-review intervals are 162.16/90.86/123.28 s respectively,
including the desk technical failure; shared scaffolding is separately recorded
as 97.27 s. Initial instruction reading and later shared validation/freeze are
outside those per-target intervals. These are incomplete workflow costs, not
complete H3 latency or evidence of an efficiency gain. All first reviews meet
the declared 20-minute cap. Matched A room import/alignment and final evaluation
remain pending; desk remains borderline and monitor deferred.

Evidence: [A asset report](../outputs/sam3d-structure-complexity/A-assets-001/README.md),
[operation log](../outputs/sam3d-structure-complexity/A-assets-001/OPERATION_LOG.md),
[native freeze](../outputs/sam3d-structure-complexity/A-assets-001/native-assets-freeze.json),
and [authoring code/procedure](../experiments/sam3d-structure-complexity/A_ASSETS.md).

### 1.4 November 29: A reaches the same frozen alignment stage as B

The three fresh A assets are now imported into separate target-removed common
rooms and aligned using the same two development views, constraints, objective,
optimizer budgets and renderer as B. A's native editable geometry/modifiers and
materials are retained. The 23-check parity audit verifies objective/transform/
raster/optimizer AST equality against the actual B snapshot, equal policies/yaw
bounds, exact camera/occluder arrays and unchanged final renderer identity.
Native asset and prior B freezes remain unchanged.

| Object | A mean alignment Mask IoU | A mean alignment Boundary IoU |
| --- | ---: | ---: |
| Desk | 0.655974 | 0.274267 |
| Operator chair | 0.709510 | 0.333802 |
| Chandelier | 0.254742 | 0.255010 |

These are means over two optimized alignment views, not final evaluation scores
or evidence for a quality/efficiency conclusion. Six native-resolution RGB/Object
Index mask pairs were rendered with the same Blender 5.2.1/Cycles CUDA/32-sample
pipeline as B. Every source/render/overlay sheet was visually inspected. Native
vertex/topology binding, 360/359/350 non-target object fingerprints and all 303
camera poses pass; thirteen CPU tests also pass.

Static diagnostics retain approximately 11.97 mm desk/folio penetrations,
44.55 mm chandelier/ridge-beam penetration, chair open/nonmanifold uncertainty
and missing explicit scene-facing intent records. No geometry repair, prop
movement, bounds expansion or quality-driven rerun followed review. Scene and
placement hashes were frozen before any evaluation. This completes the matched
alignment stage without granting full physical room acceptance.

The same-parent unblinded authoring limitation, incomplete H3 cost coverage,
borderline desk enrollment and deferred monitor remain. Next is verification
of both candidate freezes and exactly the preregistered three evaluation views
per target. No evaluation image/mask was decoded or rendered in this stage.

Evidence: [A alignment report](../outputs/sam3d-structure-complexity/A-alignment-001/README.md),
[operation log](../outputs/sam3d-structure-complexity/A-alignment-001/OPERATION_LOG.md),
[policy audit](../outputs/sam3d-structure-complexity/A-alignment-001/policy-equivalence-audit.json),
[candidate freeze](../outputs/sam3d-structure-complexity/A-alignment-001/frozen-candidates.json),
and [shared stage procedure](../experiments/sam3d-structure-complexity/A_ALIGNMENT.md).

### 1.5 November 29: three-object frozen A/B evaluation completed

All eighteen preregistered evaluation RGB/mask pairs are rendered and scored,
with no post-freeze geometry, placement, source-mask or bounds changes. Each
entry is the equal-weight mean of three fixed views; B uses one asset, seed 42.
A is the fresh unblinded procedural realization, not the historical room geometry.
Do not pool its protocol with Section 1.1.

| Object | A Mask IoU | B Mask IoU | B-A | A Boundary IoU | B Boundary IoU |
| --- | ---: | ---: | ---: | ---: | ---: |
| Desk, score 3 (borderline) | 0.497606 | 0.506274 | +0.008669 | 0.177321 | 0.151139 |
| Operator chair, score 4 (high) | 0.590724 | 0.646953 | +0.056229 | 0.215155 | 0.249086 |
| Chandelier, score 5 (high) | 0.251397 | 0.206036 | -0.045360 | 0.251397 | 0.205086 |

Operator-chair Mask IoU improves in all three paired views; recall rises from
0.671482 to 0.760105, with precision falling from 0.811346 to 0.792608. Boundary
IoU also improves. This supports a local chair projection improvement (+5.62 IoU
points), without proving unseen geometry or independent-agent superiority.
Desk improves in only one view and loses Boundary IoU. Chandelier A exceeds B
in all three views: B's larger/thicker projected foreground regions reduce
precision from 0.350431 to 0.247493 despite higher recall. This is a retained
counterexample for that SAM input/placement outcome. All chandelier reference
pixels fall inside the seven-pixel boundary band, so its Boundary IoU largely
repeats Mask IoU. Shape, placement, fixed occlusion and calibration remain coupled.

The existing 0.02 engineering quality gate admits only the operator-chair pair
(1/3). Desk fails Boundary IoU tolerance and static validity; chandelier fails
both IoU tolerances and static validity. Unverified facing/volume checks remain
visible. Full matched A cost is incomplete, so H3 cost ratios and qualified wins
are unmeasured, not zero. This post-scoring gate implementation uses the existing
written margins; the pre-result-documentation protocol snapshot is retained.

Both candidate freezes and all six scenes/placements remain unchanged. All 303
source-camera poses are checked; seventeen CPU tests and all eighteen direct
primary-IoU cross-checks pass. Actual full-frame/focus source/A/B comparisons
were inspected. Rendering matches the paired alignment settings.

**Evidence boundary:** outcomes are object-dependent, not a general complexity
rule. No enrolled low group exists in this subset, so the planned high-minus-low
H1 interaction is unavailable. One scene, one new seed, hand-reviewed masks,
source thin/emissive-edge uncertainty and prior-exposed parent-session A authoring
limit generalization. Views are fixed/preregistered, not strictly unseen tests;
complete H3 cost and physical room acceptance remain unavailable.

Evidence: [final report](../outputs/sam3d-structure-complexity/evaluation-001/README.md),
[comparison CSV](../outputs/sam3d-structure-complexity/evaluation-001/metrics/comparison.csv),
[plot](../outputs/sam3d-structure-complexity/evaluation-001/figures/comparison.png),
[operation log](../outputs/sam3d-structure-complexity/evaluation-001/OPERATION_LOG.md),
and [evaluation procedure](../experiments/sam3d-structure-complexity/EVALUATION.md).

### 1.6 December 1: prospective workflow cost collector

Added [costs.py](../scripts/sam3d_objects/costs.py) and its
[usage guide](../scripts/sam3d_objects/COST_COLLECTION.md) for the adopted fresh-A
main protocol. The collector records inclusive asset/post clocks, diagnostic
tool spans, actual raw provider usage/mappings, failed calls and separate manual/
device observations. Explicit call-count attestations and candidate-freeze hashes
prevent missing usage or unrelated quality evidence from silently supporting a
cost-win report. Missing data remain null, not zero.

The B runner has an optional terminal-batch import hook; newly packed bundles
bind the collector source. Initialization is apportioned over actual attempted
new requests, including failures. Reports preserve cold estimates, resident costs,
the enrolled roster and failed/unstarted cases, with separate time/token outcomes
under the existing 0.02 quality margins and static gate. Runtime-only receipts
cannot become full workflow clocks.

This is measurement infrastructure, not a new efficiency result. CPU tests cover
accounting, failure preservation, concurrent writers and the optional B hook.
No model generation, provider API call, alignment or evaluation was launched.
An actual isolated-agent/provider integration and measurement rehearsal are still
needed before a fully instrumented cohort; old missing authoring costs remain
unmeasured.

### 1.7 December 1: operator-chair cost supplement prepared

Prepared the [single-chair B runbook](../experiments/sam3d-structure-complexity/OPERATOR_CHAIR_COST_B.md)
and a generation-only one-request bundle at
`outputs/operator-chair-cost/b-inputs-001`. The packer/runner now accepts a frozen
case subset, preserving the default three-case route. This supplement uses the
same operator-chair frame-225 RGB/mask and seed 42, with a new output directory
and full cold initialization charged to N=1.

Added [codex_usage.py](../scripts/sam3d_objects/codex_usage.py) to capture a fresh
CLI task's raw stream, prompt, wall time and task-level terminal usage without
mislabeling it as a single API call. The B dispatch prompt/schema limits evidence
to the frozen generation packet. CLI dispatch, GPU execution and later native
review remain separate measured components. This preparation did not run a
paid CLI task, submit a GPU job, generate a new mesh or change existing scores.

### 1.8 December 2: known-chair quality and asset-cost supplement completed

Completed the new operator-chair pair through native review, matched import and
alignment on frames 30/270, pre-evaluation scene rechecks/freeze, and fixed-view
scoring on frames 45/240/302. Mask IoU is A 0.580797 versus B 0.646048; Boundary
IoU is 0.184254 versus 0.248763. Both improve for B in all three views. Both
scenes retain 359 checked non-target objects and the full 303-frame camera track.
Static checks report zero errors/warnings but retain A's facing/open-geometry
and B's facing unverified entries; neither is fully accepted.

The retrospective [cost summary](../experiments/sam3d-structure-complexity/cost_summary.py)
verifies the immutable quality/native identities, original cost-ledger chain,
usage artifacts and terminal task token summaries. It records asset production
through native technical/LLM review separately from placement and evaluation:

| Recorded endpoint | A | B |
| --- | ---: | ---: |
| Asset component seconds, including known failures/recovery and cold startup | 281.499 | 486.690 |
| Completed CLI task tokens | 451,954 | 71,506 |
| Successful placement component seconds | 175.240 | 365.080 |
| Successful evaluation component seconds | 57.759 | 99.852 |

The engineering quality gate passes. B's recorded task tokens fall 84.18%, while
cold asset component time increases 72.89%; startup is charged fully to one
attempt and no warm request was measured. Missing failed-task usage and manual/
supervisory costs remain unmeasured, not zero. Cached/reasoning subsets and nested
timers are not double-counted. Earlier diagnostic attempts and the interrupted
render are disclosed separately. A's external support recovery and B's failed
dispatch validation remain protocol deviations.

This is one new asset realization of a known physical target, not another object
or a fully autonomous matched trial. No new generation, paid CLI call, alignment
or rendering was launched during cost synthesis. The [full quality/cost report](OPERATOR_CHAIR_QUALITY_COST_RESULTS.md)
and [compact cost archive](../experiments/sam3d-structure-complexity/results/operator-chair-cost-summary-001/README.md)
preserve the bounded conclusion and reproduction command; original five-case
results and frozen quality archives remain unchanged.

## 2. Starting point and contribution relative to AHa-3D

The project pinned AHa-3D at
`82f4b1110cfe4b55fff19df3b3790852ce07b171` in the initial baseline setup.
Its released room-authoring route uses source-video reference geometry and
cameras, registered assets and Blender authoring/review. Pi3X reference geometry
is supporting evidence, not an automatically accepted editable room.

An attribution detail matters: the pinned upstream
[object-generation guide](../third_party/aha-3d/docs/OBJECT_GENERATION.md)
documents an earlier SAM 3D Objects/TRELLIS.2 pilot that was deferred, with its
generation adapters omitted from that release. Therefore the precise contribution
is **a new runnable SAM 3D Objects route for this pinned project baseline**, not
the first historical exploration of SAM 3D Objects by AHa-3D's authors. The
baseline version can be inspected independently of a dirty live checkout with:

```bash
git -C third_party/aha-3d show \
  82f4b1110cfe4b55fff19df3b3790852ce07b171:docs/OBJECT_GENERATION.md
```

Keep these components distinct:

| Component | Role in this project |
| --- | --- |
| SAM3 | Text/box-prompted 2D object segmentation |
| SAM 3D Objects | Single-image/mask-conditioned 3D object generation |
| SAM 3D Body | Separate human/body functionality; not this contribution |
| Pi3X | Optional room geometry/camera reference |
| Blender/AHa-3D | Editable scene, object semantics, placement, inspection and verification |

The SAM 3D additions live primarily in the parent project's `scripts/` and
`experiments/` directories. This work does not demonstrate an automatically
selected procedural-versus-generative agent policy, a trained model, or a
separately controlled agent feedback/repair study.

## 3. Development milestones

These are code milestones; commit dates alone do not prove runtime validation.

| Date | Commit | Milestone |
| --- | --- | --- |
| Initial setup | `25380c7` | Initialize project and pin the AHa-3D baseline |
| Nov 9 | `8458f35` | Add single-request SAM 3D Objects wrapper and Slurm launcher |
| Nov 9 | `6c2c538` | Correct inference handling and strengthen input/output checks |
| Nov 9 | `1b3f568` | Add environment restoration script |
| Nov 9 | `264aa98` | Add staged workflow, runtime path setup, GPU helpers and tests |
| Nov 10 | `fd9ef54` | Integrate generated-asset Blender import into the workflow |
| Nov 10 | `65e0908` | Add fresh-process profiling experiment and stage events |
| Nov 21 | `43765b1` | Add three-request independent-process versus resident-model experiment |
| Nov 21 | `13a62b4` | Allow disabling internal timeout after incomplete startup trials |
| Nov 21–22 | Run evidence below | Complete AB, BA and repeated AB GPU comparisons; add BA validation and guidance |
| Nov 26 | Local B run and archived records | Generate six chair/cabinet assets in one resident session; align, freeze and score six replacement scenes |
| Nov 29 | Local A run | Align original procedural geometry under matched policy; freeze, evaluate and compare A/B |

The initial scope and related team research directions are documented in the
[exploration plan](../Agentic_Real2Sim_Initial_Exploration_Plan.md).

## 4. Implemented workflow and interfaces

### 4.1 Data flow

```mermaid
flowchart TD
    V[Source video] --> F[Selected RGB frame]
    F --> S[SAM3 mask candidates]
    S --> H[Explicit human mask review]
    H --> I[RGB and selected binary mask]
    I --> G[SAM 3D Objects generation]
    G --> A[GLB, native pose, optional Gaussian PLY]
    A --> R[Asset inspection]
    R --> B[Blender import with explicit placement and semantics]
    B --> C[Scene alignment and quality verification]
    V -. Optional .-> P[Pi3X room and camera reference]
    P -. Supports .-> C
```

The adapters and review interfaces are implemented. The final verification box
now has fixed Office48 object-level evaluation evidence (Section 1.1), but it is
not an automatic full-room acceptance system. A complete unattended real
video-to-accepted-room run through every staged entry point remains unestablished.

### 4.2 Single-request inference wrapper

[infer.py](../scripts/sam3d_objects/infer.py) accepts an image, same-size mask,
upstream source directory, checkpoint configuration, seed and a new output path.
Its main responsibilities are:

- Preserve original input bytes and produce RGB, binary-mask and overlay views.
- Reject empty, dimension-mismatched or ambiguous colored masks; support explicit
  alpha or last-channel selection when requested.
- Record source/configuration hashes, code identities, package information and
  Slurm metadata. Checkpoint contents are inventoried by size/mtime rather than
  fully hashed on every request.
- Import the adapted upstream entry point, construct the model with
  `compile=False`, run generation and export required outputs.
- Retain failures and refuse to overwrite previous output directories.
- Measure preparation, runtime import, model initialization, inference, export
  and wrapper end-to-end time; optionally emit stage-boundary events.

| Output | Meaning |
| --- | --- |
| `object.glb` | Native exported mesh asset |
| `pose.json` | Native model rotation/translation/scale, not a calibrated Blender placement |
| `splat.ply` | Optional Gaussian representation, not a triangle mesh |
| `report.json`, `events.jsonl` | Status, timing, memory and optional stage events |
| `inputs/`, `inputs.json` | Original/normalized inputs, overlay and identity records |
| `request.json`, `checkpoint.json`, `provenance.json` | Resolved configuration and provenance |
| `wrapper_snapshot.py`, `upstream_code/`, `runtime/` | Code evidence and actual adapted entry point |
| `artifacts.json` | Exported artifact sizes and SHA256 |

### 4.3 Staged video/object orchestration

[workflow.py](../scripts/sam3d_objects/workflow.py), exposed through `run.sh`, adds
`prepare`, `segment`, `review-mask`, `generate`, `review-result`, `import-scene`,
`status`, `bundle`, and optional `reference` stages. Each stage retains its own
directory, commands and logs. Case locks prevent concurrent writers. Mask
selection is explicit and hash-bound; regeneration invalidates the current
scene-import pointer instead of silently treating an old import as current.

Pi3X, SAM3 and SAM 3D Objects use separate existing environments. Frame extraction
does not itself load the Pi3X model. A new furniture request can reuse an existing
room reference rather than recomputing it. Review and result bundles support
remote/local inspection; neither successful execution nor bundling proves quality.

Operational details: [workflow guide](../scripts/sam3d_objects/WORKFLOW.md).

### 4.4 Blender and AHa-3D scene integration

[import_blender.py](../scripts/sam3d_objects/import_blender.py) imports an existing
static GLB into a saved scene, uses AHa-3D semantic grouping helpers, and saves a
new `.blend` plus semantics and an import report. It preserves the source scene
and reopens the new scene to verify transforms, hierarchy and materials.

The placement contract acts on coordinates **after Blender's glTF import**:

```text
p_world = T @ R_XYZ @ S @ p_imported
```

Translation uses metres, Euler rotation uses degrees and scale uses positive
axis factors. Native `pose.json` is not blindly reapplied. The importer supports
explicit static-object replacement and rejects duplicate IDs without `--replace`;
it does not estimate metric scale, snap to supports, solve collisions, or handle
articulated replacement automatically.

Retained evidence includes:

| Evidence | Observed outcome | Limit |
| --- | --- | --- |
| [Cabinet import](../outputs/sam3d-objects/office48-cabinet-blender-test/run-001/import_report.json) | Completed, reopened; importer total 1.45 s | Identity placement; visual review not performed |
| [Workflow import-only case](../outputs/sam3d-cases/workflow-import-smoke-001/case.json) | Completed staged import; stage wall 2.49 s | Import-only case, not full staged GPU workflow validation |
| [Synthetic added object](../outputs/sam3d-import-functional-001/added/import_report.json) | Completed with nonidentity placement and reopen check | Synthetic geometry |
| [Synthetic replacement](../outputs/sam3d-import-functional-001/replaced/import_report.json) | Explicit replacement completed and reopened | Functional behavior, not furniture fidelity |
| [Duplicate-ID rejection](../outputs/sam3d-import-functional-001/duplicate/import_report.json) | Failed as intended without replacement flag | Expected rejection, not a successful generation |

Do not use the small import times as full scene reconstruction or visual-review
costs. The supplied placement notes in some synthetic records contain historical
placeholder text; actual numeric transforms and recorded scope are authoritative.

## 5. Great Lakes runtime and storage

### 5.1 Validated runtime route

The recorded route uses Python 3.11, Torch 2.5.1+cu121, one NVIDIA A40, cluster
CUDA 12.1.1 and locally built Kaolin 0.17.0. The wrapper's validated upstream
commit is `f91db411c50efee93d8db7aeb323885650f6f722`.

The upstream notebook entry point overwrites `CUDA_HOME` with `CONDA_PREFIX`.
Our wrapper replaces exactly that assignment in a run-local copy, records the
original/patched hashes and uses the cluster toolkit. It does not edit the
external source checkout. Unknown entry-point layouts fail explicitly.
The installation history recorded a failure with the Conda CUDA toolkit and a
passing minimal compilation check with the cluster toolkit. This is environment
compatibility work, not evidence of a universally required CUDA workaround.

The official-input smoke report records model initialization of **190.35 s**,
inference of **73.22 s**, and successful mesh export. Its timing scope differs
from later wrapper reports. See the
[official smoke report](../outputs/sam3d-official-smoke/official-smoke-0RCFvu/report.json)
and [runtime guide](../scripts/sam3d_objects/README.md).

### 5.2 Filesystem layout and runtime data movement

```text
Shared storage / real2sim/
  agentic-real2sim/                 Project Git checkout
    scripts/, configs/, experiments/
    data/local/                    Inputs, normally ignored by Git
    outputs/                       Artifacts and measurements, ignored by Git
  sam3d-objects/                    Separate runtime storage
    envs/sam3d-objects/             Python and installed dependencies
    src/sam-3d-objects/             Separate upstream source checkout
    checkpoints/                   Pipeline configuration and model weights
    cache/                         HF, Torch extension and Warp caches
```

Recorded `~/eecs442_scratch/...` paths resolve to GPFS locations; the word
`scratch` does not establish node-local disk. GitHub distributes tracked code,
not installed environments, downloaded weights, caches or ignored results.

One request performs the following storage operations:

1. Python reads its executable/libraries and wrapper code.
2. Preparation scans code/package metadata, hashes source code, inventories
   checkpoint files, copies notebook evidence and inputs, and writes overlays.
   These operations touch files before the measured model load.
3. Runtime import reads the run-local adapted entry point, original upstream
   modules and installed packages/dynamic libraries. `upstream_code/` is evidence;
   it is not a complete relocated execution environment.
4. Initialization reads configurations and weights, constructs/deserializes the
   model and transfers parameters to GPU memory. The retained checkpoint directory
   inventory is approximately 12.2 GiB; this is not a measurement of bytes read
   per initialization, because not every inventoried file must be loaded and
   some checkpoints are loaded more than once.
5. Inference mainly uses in-memory inputs and the loaded model, while first-use
   dependency or kernel activity may still access caches.
6. Export writes assets; artifact hashing rereads the exported files. Process
   exit releases the model and GPU context, while filesystem/JIT caches may survive.

Moving checkpoints alone tests weight-storage placement. It does not relocate
the Python environment, upstream modules, output directory or all auxiliary
model caches. A fresh process still rebuilds the model even when file reads hit
cache; a resident process retains the actual model instance.

### 5.3 Cluster execution and preservation

The project provides interactive allocation and `sbatch` entry points. Batch
execution survives SSH disconnection; `Broken pipe` is not itself a job failure.
`squeue` shows current jobs, while `sacct` and retained reports/logs establish
historical status. New shells require path variables to be restored. Logs are
written relative to the submission/output paths, not necessarily the home directory.
`tail -f` waits for new content until interrupted; interrupting it does not stop
the Slurm job.

Completed results were copied back into ignored local `outputs/` directories.
Artifact receipt checks verified 18 exported files per completed model-reuse run,
54 across the three successful runs. These checks cover GLB/pose/splat files;
they are not an independently generated checksum of every telemetry/log file.

## 6. Performance investigation before model reuse

### 6.1 Timing and memory definitions

| Metric | Boundary and interpretation |
| --- | --- |
| Preparation | Input handling and provenance; includes many filesystem operations |
| Runtime import | Adapted entry point/dependencies plus CUDA availability/synchronization |
| Model initialization | Model construction/load, including synchronization |
| Inference | Complete model call, including preprocessing, conditioning, sampling, decoding and internal asset preparation |
| Export | Save GLB, native pose and optional splat; mesh generation is not confined to this stage |
| Wrapper end-to-end | `run()` entry through artifact completion; excludes interpreter startup and final report serialization |
| External process wall | Includes worker/interpreter startup and shutdown; excludes queue time |
| Post-cleanup memory | Allocator state after the request returns, garbage collection and CUDA synchronization |

PyTorch peaks include resident weights/caches and exclude external CUDA allocators.
Reserved memory is not equivalent to live tensors, and phase peaks must not be
added. GPU telemetry is sampled device state, not an exact trace of every kernel.

### 6.2 Initial cabinet measurement

The first retained wrapper cabinet request completed in **324.37 s**:

| Phase | Seconds |
| --- | ---: |
| Preparation | 10.79 |
| Runtime import | 139.45 |
| Model initialization | 129.77 |
| Inference | 43.14 |
| Export | 1.01 |

This established feasibility but was only one observation, not a stable latency
baseline. It reported `quality_acceptance: not_assessed`.
Source: [initial cabinet report](../outputs/sam3d-objects/office48-cabinet-20261109-215313/report.json).

### 6.3 Five fresh-process cabinet trials

The [startup experiment](../experiments/sam3d-startup-profile/README.md) fixed
inputs, seed, checkpoint/source and export setting, and ran five serial Python
processes in one A40 allocation. It used approximately 1 s telemetry, a baseline
period and 10 s gaps, without clearing caches. Run 001 was retained separately;
runs 002–005 supplied the subsequent-run statistics.

| Trial | Import (s) | Init (s) | Inference (s) | Wrapper total (s) |
| --- | ---: | ---: | ---: | ---: |
| 001 | 350.59 | 680.22 | 89.99 | 1139.80 |
| 002 | 292.17 | 301.79 | 66.70 | 683.11 |
| 003 | 316.35 | 861.95 | 109.80 | 1304.94 |
| 004 | 315.98 | 707.94 | 65.47 | 1115.32 |
| 005 | 253.13 | 692.69 | 75.04 | 1039.05 |

For runs 002–005, median import was **304.08 s**, initialization **700.31 s**,
inference **70.87 s**, export **1.30 s**, and wrapper total **1077.18 s**.
The startup fraction ranged from **86.95% to 91.81%**. Independently computed
phase medians do not necessarily sum to the median total. Peak Torch allocated
and reserved memory were approximately **17.58 GiB** and **22.29 GiB**.

The repeated runs did not monotonically become faster. Startup was dominant
and variable; the initial 324 s result was not representative of all later runs.
Source: [five-trial summary](../outputs/sam3d-startup-profile/cabinet-001/SUMMARY.md).

### 6.4 CPU/GPU evidence and interpretation

For the five-trial experiment, arithmetic sample means by phase were roughly:

| Phase | CPU utilization, one core = 100% | Device GPU utilization |
| --- | ---: | ---: |
| Runtime import | 5–7% | Approximately 0% |
| Initialization | 4–13% | 0.4–0.9% |
| Inference | 24–40% | 21–38% |

This suggests substantial waiting rather than continuous CPU/GPU saturation.
Candidates include shared-filesystem metadata/read latency, dependency/cache
behavior, scheduling, locks or initialization waits. These samples do not identify
a root cause. `rchar` is not physical disk throughput, and Linux `read_bytes`
does not comprehensively account for remote-filesystem traffic. Missing metrics
are not zero usage. Source: [raw telemetry](../outputs/sam3d-startup-profile/cabinet-001/resources.jsonl).

### 6.5 Other object inputs

Additional two-view requests completed for the TUM
`freiburg3_long_office_household` scene. These are distinct from the Office48
cabinet performance input. Their metadata describes manually traced/GrabCut-
refined masks, not a completed SAM3 review stage for every sample.

| Object | Source RGB indices | Import (s) | Init (s) | Inference (s) | Wrapper total (min) |
| --- | --- | ---: | ---: | ---: | ---: |
| Rear wooden chair | 1350, 1530 | 422–453 | 760–796 | 76–110 | 21.4–23.1 |
| Far black monitor | 1410, 1440 | 231–232 | 212–287 | 47–54 | 8.4–9.8 |
| Central divider/bin-end region | 1470, 1590 | 221–284 | 234–255 | 45–59 | 8.6–10.3 |

The chair ran on gl1504; monitor/divider requests ran on gl1528. These results
support startup dominance across more requests, but do not isolate object
complexity, frame-selection policy quality, mask quality or scene-level fidelity.
Sources: [chair](../rear_chair_inputs/results/),
[monitor](../monitor_2_inputs/results/), [divider](../divider_inputs/results/).
These input/result directories may be present locally without being tracked by Git.

## 7. Model reuse experiment

### 7.1 Hypothesis and implementation

Hypothesis: for multiple serial object requests, retaining the model avoids
repeated import and initialization and improves total completion time without
unbounded retained request memory.

The original pair-running scripts start a fresh Python process per input.
We added an opt-in `InferenceSession` to the wrapper, used by the
[reuse experiment runner](../experiments/sam3d-model-reuse/run.py). The ordinary
single-request CLI remains fresh-process execution. This is a controlled serial
experiment, not a production server, concurrent batching system or result cache.

| Setting | A: fresh | B: reuse |
| --- | --- | --- |
| Requests | 3 identical cabinet requests | Same 3 requests |
| Python processes | 3 serial workers | 1 worker |
| Runtime imports / model constructions | 3 / 3 | 1 / 1 |
| Seed | 42 per request | 42 per request |
| Export | GLB, pose and splat | Identical setting |
| Storage layout | Existing shared paths | Same paths |
| Between-request result cleanup | Return from wrapper, GC, CUDA sync | Same; model/runtime retained |

The session rejects a changed source/checkpoint/configuration/toolkit identity
key. The controller checks fixed input/code hashes and checkpoint inventories
before/after workers. It does not fully hash all weight bytes or prove absence
of every external environment change.

The main comparison is:

```text
speedup = sum(A worker lifetimes) / B worker lifetime
```

Both sides complete three saved outputs. Interpreter startup/shutdown counts;
controller identity checks, baseline sampling, inter-group gap and queue time do
not. Later-request latency is reported separately and is not substituted for B's
full cost. Reuse-path import/init timings are not new load measurements.

### 7.2 Incomplete pilots and timeout correction

Two early attempts ended before the first independent worker finished:

| Run | Job | Recorded outcome |
| --- | --- | --- |
| `cabinet-3req-ab-001` | 66557956, gl1518 | `TimeoutExpired` after 1800 s; last supplied logs were in checkpoint loading |
| `cabinet-3req-ab-002` | 66562003, gl1506 | `TimeoutExpired` after 3600 s; weights-completed message appeared, but no completed request was established |

These are failures of the configured worker time budget, not proof of model
incompatibility. A weights-completed log is not request completion. Neither
attempt supplied a completed A/B comparison. Failure details here are supported
by the supplied terminal transcripts; their complete directories are not part
of the currently downloaded successful-run evidence set.

The runner now defaults to no internal deadline (`--timeout 0`) and records the
policy. Slurm still imposes a seven-hour default allocation limit. Positive
timeouts remain supported. Failed output directories are preserved; a new
process cannot resume an already loaded model after the old one was terminated.

### 7.3 Completed experiment ledger

| Run directory | Order | Date | Job | Node | A total (min) | B total (min) | Speedup | Time reduction |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| `cabinet-3req-ab-003` | AB | Nov 21 | 66564531 | gl1516 | 96.43 | 12.92 | 7.47x | 86.61% |
| `cabinet-3req-ba-001` | BA | Nov 22 | 66624171 | gl1506 | 24.18 | 9.30 | 2.60x | 61.54% |
| `cabinet-3req-ab-004` | AB | Nov 22 | 66626318 | gl1508 | 22.04 | 8.53 | 2.58x | 61.29% |

Each run completed all six requests; all four worker processes per run exited 0.
The latest AB/BA pair has identical resolved requests and recorded identities.
Recorded environment fields differ only in job ID; actual node and GPU differ.
This does not prove all unrecorded system conditions were identical.

Primary evidence:
[first AB](../outputs/sam3d-model-reuse/cabinet-3req-ab-003/summary.json),
[BA](../outputs/sam3d-model-reuse/cabinet-3req-ba-001/summary.json),
[repeated AB](../outputs/sam3d-model-reuse/cabinet-3req-ab-004/summary.json).
Their adjacent `experiment.json`, per-request reports, worker records, snapshots
and `resources.jsonl` retain identities and measurement details. The local
Slurm logs for jobs 66564531 and 66624171 are also present; the job 66626318
Slurm stdout file was not found locally when compiling this document.

### 7.4 Latest AB versus BA: the main repeatability result

| Metric | Repeated AB (`ab-004`) | BA (`ba-001`) |
| --- | ---: | ---: |
| A mean process seconds per output | 440.90 | 483.56 |
| B amortized process seconds per output | 170.66 | 185.99 |
| B first request, worker-internal wall including cleanup (s) | 438.04 | 471.80 |
| B second request, same boundary (s) | 23.15 | 26.37 |
| B third request, same boundary (s) | 16.29 | 19.28 |
| B second inference only (s) | 12.47 | 12.53 |
| B third inference only (s) | 12.55 | 12.55 |
| Total minutes saved | 13.51 | 14.88 |

The first-request rows exclude interpreter startup/shutdown and therefore do
not sum directly to B's external process time. Complete later-request latency
still varies because preparation, provenance and filesystem work remain.

The latest AB/BA speedups are close despite reversed order. This supports a
repeatable benefit in this workload. It is not a confidence interval: each
order has one latest run, and allocations differ in node and time. Do not
average the first 7.47x result into a universal speedup claim.

### 7.5 Why the first AB was much slower

Independent-worker CPU time stayed similar while wall time changed greatly:

| Independent worker | External wall (min) | User + system CPU time (s) |
| --- | ---: | ---: |
| First AB A1 | 37.54 | 84.97 |
| First AB A2 | 40.36 | 82.32 |
| First AB A3 | 18.53 | 86.55 |
| BA A1 | 7.87 | 87.16 |
| BA A2 | 7.72 | 90.15 |
| BA A3 | 8.59 | 91.97 |

This supports reduced waiting as an explanation, rather than a large reduction
in CPU work. CPU time alone cannot separate GPU execution, filesystem waits,
synchronization, scheduling and other blocking. The first AB's independent-worker
import times were 444–723 s and initialization times 463–1331 s; BA's were
184–189 s and 177–217 s. AB also became faster within its own allocation.

Node conditions, shared-filesystem load, file/metadata/JIT caches, and resource
contention are hypotheses. No completed controlled storage experiment or
system-level trace identifies the root cause. The early 7.47x result combines
reuse with unusually variable startup conditions; it remains real recorded
evidence but is less suitable as the representative speedup.

### 7.6 Memory and output consistency

Across all three successful resident-model runs, each run's post-cleanup Torch
allocated memory was constant across its three requests at approximately
**12.822 GiB**. Reserved memory changed from **22.293 to 22.295 GiB** after the
second request and then remained stable. The latest runs' sampled device-memory
peak was approximately **22.663 GiB**. This is consistent with bounded short-run
retention and allocator reuse, not proof of no long-term leak.

All 18 pose files across the three successful runs have the same SHA256.
GLB and splat files differ within both fresh and resident groups. Basic GLB
inspection found vertex counts of 211352–211372 in `ab-004` and 211344–211370 in
`ba-001`, with closely matching bounding boxes. Differences therefore are not
only filename metadata. Counts/bounds are coarse checks, not geometric or visual
equivalence metrics. Fresh-process variation means hash differences alone cannot
diagnose state pollution in the resident session.

## 8. Completed work, open work and claim boundaries

| Area | Current status | Appropriate claim |
| --- | --- | --- |
| Environment compatibility | Real official-input and cabinet generation completed | Recorded A40 route is operational |
| Wrapper/provenance | Implemented and exercised by real GPU runs | Inputs and outputs can be audited from retained evidence |
| Full staged workflow | Implemented with CPU tests and import-only smoke evidence | Available orchestration; full real staged end-to-end acceptance remains open |
| Blender import | Real cabinet import and synthetic behavior checks completed | Assets can be saved/reopened with semantics and supplied transforms |
| Bounded silhouette alignment | Completed on original A and six B Office48 assets | Same development-only numerical policy; no metric-scale or hidden-surface accuracy claim |
| Fixed original A versus SAM B quality | Two targets evaluated under matched post-asset alignment | Chair improves locally; cabinet has no clear improvement; no independent agent-run comparison |
| Fresh-process profiling | Five trials plus later independent-worker measurements completed | Startup is dominant and variable |
| Three-request model reuse | AB, BA and repeat AB completed | Latest pair: approximately 2.6x total-process speedup |
| Mixed-input resident generation | One six-request cabinet/chair batch completed | Feasibility and short-run memory observations; no matched fresh/state-equivalence control |
| Long sequences | Not completed | No claim of production robustness or absence of long-term leaks |
| Output quality equivalence | Hash/coarse mesh checks only | No claim of equivalent reconstruction fidelity |
| GPFS versus local checkpoint experiment | Planned, not completed | No causal claim that GPFS is the bottleneck |
| Agent tool selection and verification repair | Broader project direction | Not demonstrated by these integration/performance experiments |

CPU tests cover input rejection, provenance, session reuse, result-reference
release, subprocess counts/order, timeout behavior and summary semantics. Synthetic
Blender tests cover hierarchy/material preservation, transforms, replacement,
duplicate-ID rejection and source preservation. These checks complement real run
records; they cannot replace GPU, quality or acceptance evidence.

Validation entry points:

```bash
python3 -m unittest discover -s scripts/tests -v
python3 -m unittest discover -s experiments/sam3d-startup-profile/tests -v
python3 -m unittest discover -s experiments/sam3d-model-reuse/tests -v
bash -n experiments/sam3d-model-reuse/run.sbatch
```

## 9. Next experiments, in priority order

**Active scope update (December 1):** future primary cohorts use the adopted
[fresh-A main protocol](STATIC_AB_MAIN_PROTOCOL.md). The current
[quality and cost plan](SAM3D_QUALITY_COST_PLAN.md) recommends complete cost
instrumentation first, followed by source-preselected new chair designs to
measure both quality replication and comparable-quality time/token savings.
The November 29 mixed historical/new shortlist, original low/high 3+3 design
and four-object/three-seed roadmap below remain planning history. They are not
additional active allocations. The completed cases retain their original
baseline/exposure limits and missing costs; they cannot become fresh independent
trials through relabeling. A formal complexity interaction would still require
balanced eligible low/high enrollment; no future result is claimed.


The earlier roadmap below provides backlog context. The immediate goal is a
stronger, falsifiable quality conclusion or a verified system improvement, not a
positive result for every target. The detailed
[follow-up plan](SAM3D_NEXT_EXPERIMENTS.md) maps the initial five directions onto
explicit hypotheses, budgets, controls, outcomes and stopping rules.

1. **P0: supplement frozen evidence, no generation.** Add post-hoc Boundary IoU
   and precision/recall under one fixed protocol; audit cabinet visibility,
   annotation, occluders and shape without changing the selected experiment.
2. **P1: new-target replication.** Intake four new physical objects, ideally two
   chair shapes and two storage objects across at least two additional videos,
   with verified original A scenes and camera caches. Freeze evidence before
   generating 12 assets (three seeds each). Fewer feasible targets must be
   reported honestly. Existing repeated chair instances are not new shape families.
3. **P2: verification-guided selection.** Freeze a development-only A-versus-B
   selection rule before new evaluation. Compare always-A, always-SAM and hybrid
   with the same candidate budget. Use P1 candidates, adding no new generations.
   Do not use an evaluation oracle or call simulated selection a generation-cost saving.
4. **P3a: controlled verifier/repair study.** If new A cases are unavailable,
   inject declared errors into existing assets and compare no-repair, random and
   verifier-guided repair with matched verification budgets. Keep synthetic
   projection ground truth separate from real-source fidelity.
5. **P3b: targeted frame-selection intervention.** Only after an input-view
   hypothesis is supported, compare two preregistered alternate generation frames
   with the original frame, using three seeds each and unchanged downstream policy.

Continue using resident generation. Longer memory sequences, fresh/reused quality
self-consistency, shared versus verified node-local storage, and sampler-step
tradeoffs remain a systems backlog. The six-request mixed batch does not close
those questions, but they are not prerequisites for the next quality study.
Preserve all failed and negative outcomes; do not keep regenerating until a
winner appears or change metrics after seeing which favors SAM.

## 10. Material for a report and presentation

### 10.1 Suggested report structure

1. **Motivation:** add image-conditioned assets for furniture whose appearance
   or shape is costly to reproduce procedurally.
2. **Baseline and contribution:** identify the pinned release and its omitted
   generation adapter; describe our operational integration and measurement work.
3. **System:** frame/mask provenance, environment separation, generation outputs,
   Blender placement contract and explicit review boundaries.
4. **Experimental method:** fixed cabinet/seed/configuration, fresh versus reused
   processes, timing boundaries, memory definitions and AB/BA ordering.
5. **Results:** startup/reuse findings plus matched Office48 A/B quality:
   chair +0.1814 IoU, cabinet +0.0014 with no clear gain.
6. **Limitations:** environmental variability, small object set, nonidentical
   fresh/reused outputs, fixed seen views, open mesh and missing causal diagnosis.
7. **Next steps:** new-target replication, development-only asset selection,
   and controlled verifier repair; retain systems questions as a separate backlog.

### 10.2 Suggested eight-slide narrative

| Slide | Main message | Evidence/visual |
| --- | --- | --- |
| 1 | Extend the current AHa-3D baseline with image-conditioned object assets | Baseline versus added-route diagram |
| 2 | Build an auditable frame/mask-to-GLB workflow | Source frame, reviewed mask, GLB and provenance files |
| 3 | Make generated assets usable in an editable scene | Blender import and placement contract; label identity-placement demos |
| 4 | Diagnose where time goes | Five-trial phase table/stacked timing chart |
| 5 | Test model reuse fairly | Three fresh workers versus one resident worker; AB/BA protocol |
| 6 | Obtain repeatable total-time savings | Latest AB: 22.04 to 8.53 min; BA: 24.18 to 9.30 min |
| 7 | Measure quality without hiding the counterexample | Chair 0.6855 to 0.8669; cabinet essentially tied; matched source/A/B panels |
| 8 | Test the next falsifiable improvement | New objects plus frozen verification-guided tool choice; bounded claims |

### 10.3 Report-ready results paragraph

> We integrated a SAM 3D Objects generation route with the pinned AHa-3D baseline,
> including reviewed image/mask inputs, reproducible execution records, native
> asset export and explicit Blender scene import. Fresh-process profiling showed
> that import and model initialization dominated single-request latency. In two
> latest order-reversed experiments, a resident model completed three identical
> cabinet requests 2.58x and 2.60x faster than three independent processes,
> reducing total process time by approximately 61%. Subsequent inference calls
> took approximately 12.5 seconds, and post-cleanup allocated GPU memory remained
> stable across three requests. Output geometry was not bitwise identical, and
> fresh/reused geometric equivalence and long-term stability remain open. In a
> separate fixed-room object comparison with matched post-asset alignment, the
> original procedural chair scored 0.6855 mean visible-mask IoU and three SAM
> seeds scored 0.8669 +/- 0.0101; the cabinet was essentially tied (0.2572 versus
> 0.2586 +/- 0.0046). This supports a local chair silhouette improvement, not
> universal quality gains or a completed independent-agent comparison.

### 10.4 Claims to avoid

- "We invented SAM 3D integration for AHa-3D": upstream documents a deferred pilot.
- "SAM 3D inference takes 12.5 s": qualify this as later calls on the fixed
  cabinet in a resident process; include first-request and preparation costs.
- "The system is 7.47x faster": identify that run and its variable conditions;
  use the latest AB/BA pair for the repeatability result.
- "GPFS is proven to be the bottleneck": a controlled storage test is still open.
- "Reuse preserves identical geometry" or "there is no memory leak": neither
  claim follows from the current output checks and three-request sequences.
- "Every generated asset is physically valid": B chair-44 has unresolved open
  volume checks; static diagnostics are not dynamics or full-room certification.
- "SAM 3D always improves AHa-3D quality": the matched quality study supports one
  chair silhouette improvement and has a cabinet counterexample; it is not an
  independent end-to-end agent or 3D ground-truth benchmark.

## 11. Evidence and reproducibility index

| Topic | Canonical code/protocol | Local run evidence |
| --- | --- | --- |
| Initial project scope | [Exploration plan](../Agentic_Real2Sim_Initial_Exploration_Plan.md) | Scope definition, not result evidence |
| Next quality experiments | [Follow-up plan](SAM3D_NEXT_EXPERIMENTS.md) | Proposed protocols only; no future result claimed |
| Fixed Office48 A/B | [B protocol](../experiments/office48-sam3d-ab/README.md), [A workflow](../experiments/office48-sam3d-ab/A_WORKFLOW.md) | [A/B report](../outputs/office48-sam3d-ab/a-run-001/README.md), [B report](../outputs/office48-sam3d-ab/agent-run-001/README.md), [generation batch](../outputs/office48-sam3d-ab/generation-001/batch.json) |
| Inference/runtime | [Wrapper guide](../scripts/sam3d_objects/README.md), [infer.py](../scripts/sam3d_objects/infer.py), [env.sh](../scripts/sam3d_objects/env.sh) | [Official smoke](../outputs/sam3d-official-smoke/official-smoke-0RCFvu/report.json), [cabinet](../outputs/sam3d-objects/office48-cabinet-20261109-215313/report.json) |
| Staged workflow | [Workflow guide](../scripts/sam3d_objects/WORKFLOW.md), [controller](../scripts/sam3d_objects/workflow.py) | [Import-only smoke](../outputs/sam3d-cases/workflow-import-smoke-001/case.json) |
| Blender import | [Importer](../scripts/sam3d_objects/import_blender.py), [placement example](../configs/sam3d_placement.example.json) | [Cabinet import](../outputs/sam3d-objects/office48-cabinet-blender-test/run-001/import_report.json), [synthetic checks](../outputs/sam3d-import-functional-001/) |
| Startup profiling | [Protocol](../experiments/sam3d-startup-profile/README.md) | [Five-trial root](../outputs/sam3d-startup-profile/cabinet-001/) |
| Model reuse | [Protocol](../experiments/sam3d-model-reuse/README.md), [runner](../experiments/sam3d-model-reuse/run.py), [Slurm launcher](../experiments/sam3d-model-reuse/run.sbatch) | [AB-003](../outputs/sam3d-model-reuse/cabinet-3req-ab-003/), [BA-001](../outputs/sam3d-model-reuse/cabinet-3req-ba-001/), [AB-004](../outputs/sam3d-model-reuse/cabinet-3req-ab-004/) |

Raw outputs, runtime environments and weights are not distributed by this Markdown
or by an ordinary Git clone. Links into `outputs/` and the extra object-input
directories require the preserved local/downloaded evidence. Historical requests
retain absolute remote paths; use explicit path overrides or the existing
machine configuration when reproducing elsewhere. Preserve raw reports and failed
runs rather than rewriting them to match current code. This document supersedes
older broad status statements in overview guides only where the evidence above
establishes later progress; operational protocols remain in their own READMEs.
