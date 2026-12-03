# Structural complexity: paired procedural A versus SAM 3D B

Current authority, December 1, 2026: future primary cohorts follow
[STATIC_AB_MAIN_PROTOCOL.md](../../docs/STATIC_AB_MAIN_PROTOCOL.md),
`static-fresh-procedural-ab-v1`. The
[quality and cost plan](../../docs/SAM3D_QUALITY_COST_PLAN.md) proposes the next
measurement-first replication. This directory retains the November 29 pilot
and earlier cohort designs; they do not define a new allocation. Known outcomes
remain exploratory with their recorded authoring exposure and incomplete costs.
The 3+3 design below is conditional on a separately frozen balanced cohort.

Prospective [cost collection](../../scripts/sam3d_objects/COST_COLLECTION.md)
now provides phase clocks, provider-usage hooks, SAM batch import and gated
JSON/CSV reports. New bundles support `run_b.py --cost-ledger PATH`. Real agent
API integration and a measurement rehearsal are still required before claiming
complete token coverage; no historical missing costs were filled in.

Protocol draft v1, November 29, 2026 (America/New_York).
Historical scope update: the user retained the two completed Office48 physical targets
and proposed four further objects. See the [six-object shortlist](OBJECT_SHORTLIST.md)
for exact identities, readiness, provisional structure groups, backup candidates
and evidence limits. Four new seed-42 requests were proposed. The two old
cases have measured quality but missing A authoring costs; H3 initially has four
newly timed pairs, not six. Historical cases are not prospective confirmation.

The rest of this draft retains the original fresh-six-target design as a
methodological reference. Its six-new-generation count, six-target startup
amortization and three-new-timed-pairs-per-group requirement are superseded by
the shortlist where they conflict. Freeze the actual intake manifest before
new authoring or generation; provisional group slots are not final enrollment.

Prepared shared inputs and current enrollment limits are documented in
[PREPARATION.md](PREPARATION.md). These inputs stop before the A/B asset fork.

## 1. Scope and hypotheses

Study low-texture static furniture while varying structural complexity:

- H1: SAM's advantage in source-visible geometric quality over procedural
  authoring is larger for high-complexity objects than for low-complexity objects.
- H3: SAM more often reduces reconstruction cost at comparable quality for
  high-complexity objects than for low-complexity objects.

Texture is controlled, not an experimental factor. The six new physical targets
must not reuse the original Office48 chair/cabinet as confirmatory cases. Those
cases remain exploratory development evidence. No learning, tool selector,
frame-ranking intervention, dynamics simulation or whole-room reconstruction is
part of this experiment. This is a paired object-route study, not a replicated
end-to-end agent benchmark.

| Group | Physical objects | A attempts | B attempts | SAM seed |
| --- | ---: | ---: | ---: | ---: |
| Low structural complexity | 3 | 3 | 3 | 42 |
| High structural complexity | 3 | 3 | 3 | 42 |
| Total | 6 | 6 | 6 | One seed per object |

There are 12 candidate assets/scenes, 24 development RGB/mask pairs and 36
final evaluation RGB/mask pairs. Source annotation needs six masks per object
(one generation, two development, three evaluation), or 36 object masks. RGB
frames can be shared between objects, but masks remain object-specific. Six
SAM generations are required; no best-of-seed selection or seed variance is
estimated. A also has one authoring attempt per target.

## 2. Target selection and structure classification

### Category and source controls

The preferred first study uses **six chairs of different designs**: three simple
and three complex. This holds the broad object category fixed while varying
structure. It supports a chair-family conclusion, not a claim about all furniture.
Simple chairs should still have the ordinary chair parts; four straight legs
alone do not make an object structurally complex.

Try to form three low/high matched pairs with similar source quality, object
image size, visibility and available view changes. Prefer at least two source
videos, ideally three, with low/high targets represented within each source
where feasible. Do not put all simple targets in one video and all complex
ones in another. Do not count duplicate chairs of the same design as independent
shape examples. Record unavoidable source/subtype confounding.

If six suitable chairs are unavailable, a declared alternative is two chair
pairs and one cabinet pair (each pair contains one low and one high object).
Both complexity groups then contain two chairs and one cabinet. Freeze this
choice at intake; do not fill all low cases with cabinets and high cases with
chairs, or switch categories after inspecting results. Show each category/pair
separately and keep the conclusion narrow. If neither design is feasible,
revise the scope before generation rather than padding it with unsuitable cases.

### Source-only rubric

Score each target from available source observations before examining new A/B
outputs. The rubric is an operational definition, not a universal complexity
measure. Use source images, not generated vertex counts, output quality or
post-hoc estimates of how difficult the baseline was to write.

| Axis | 0 | 1 | 2 |
| --- | --- | --- | --- |
| Curved shape | Predominantly planar/straight; trivial bevels/cylinders | One dominant simple bend/curve | Multiple spatially varying or integrated curved surfaces |
| Assembly and connections | Few standard parts with simple joints | Additional distinct parts or braces | Multiple nontrivial interlocking, branching or irregular connections |
| Openings and thin structure | Ordinary leg gaps; no extra structural openings | Additional open frame, holes or thin supports | Repeated/complex openings or dense branching/slender structure |

Sum the three scores (0 to 6): low = 0 to 2, high = 4 to 6. A score of 3 is
borderline and is not enrolled in this binary pilot. Log borderline/excluded
candidates and reasons before generation. Do not alter the rubric to admit an
object after its quality is known. Aim to vary complexity within a comparable
functional chair type; record subtype differences that cannot be matched.

A source-only reviewer records scores, a short rationale, reference frames,
texture eligibility and uncertainty. A second reviewer is preferable for
ambiguous cases; resolve disagreement before freezing the manifest. If source
views do not reveal the structure well enough to classify it, choose another
candidate at intake. This is observable structural complexity, not proof about
unseen internal construction.

### Texture and observation eligibility

Use predominantly uniform, opaque, low-pattern surfaces. Avoid prominent prints,
logos, rich decorative textures, transparent parts and strongly mirror-like
surfaces in this first study. Material appearance is still preserved and logged,
but is not scored as a research outcome. Complex shape must not be synonymous
with poor visibility or complex texture.

Each target needs a usable generation RGB/mask, two disjoint development views,
three disjoint evaluation views with meaningful angle change, existing room and
source cameras, and a confirmed semantic target ID. Match visible-area scale and
occlusion severity within each low/high pair as far as possible. Visible mask
area is observable; do not invent amodal occlusion percentages. Record truncation,
mask ambiguity, source resolution and viewpoint limitations. Do not replace
failed cases after seeing generated quality.

## 3. A/B routes and identical information

### A: fresh procedural target authoring

Start a new object-authoring task using the existing Blender/AHa-3D code-authoring
primitives and helpers. The fresh task receives the generation RGB and reviewed
mask, source-derived semantic/front/support intent, common room context and the
same position/size prior supplied to B. Freeze model, reasoning configuration,
prompt template and enabled tools for all A tasks in the declared cohort. Retain task logs, API
latency, tokens when available, commands and saved asset snapshots.

The target is built afresh from primitives/code. No SAM/other image-to-3D route,
prebuilt target mesh, copied historical target code or ready-made catalog target
is allowed in this **procedural-branch comparison**. Non-target room/context
reuse is allowed. This explicitly tests the procedural branch that produced the
original Office48 objects; it does not claim to outperform every upstream
AHa-3D asset-retrieval capability. A future unrestricted-baseline study would
need to freeze and report catalog availability separately.

Prepare a common scene copy with the target geometry removed; preserve only
shared layout bounds/support priors. Do not let A simply reuse the original
scene's target mesh and count its authoring cost as zero. Existing historical A
geometry can be retained as an extra quality reference, but is not the new timed
A attempt. Use isolated object-authoring sessions to avoid one target's generated
code leaking into another attempt; preserve the same template/configuration.

### B: one SAM request per target

Use the same generation RGB/mask and common layout priors, seed 42, one frozen
source/checkpoint/configuration and one generated asset. No additional seed,
alternate input frame, score-based regeneration or manual geometric repair.
Use resident reuse for the declared batch of new requests. Interleave low/high request order where applicable,
freeze the order before the run and preserve per-request/session identities.
Report initialization separately and amortize it over the actual N attempted new requests, including failures.
Do not make the first object's intrinsic cost include all batch startup.

### Common post-asset stage

Freeze each native asset before development-view alignment. Apply the same
normalization checks, loss, transform bounds, orientation/support priors,
optimizer and search budget to both routes. Do not edit A geometry from the
alignment masks while keeping B geometry fixed. Only whole-object translation,
upright yaw and positive uniform scale are permitted in this stage.

Both routes receive the same two development views for placement, followed by
reviewed/frozen candidates before three-view evaluation. Preserve camera, room,
non-target objects and native target material. Use the same renderer/settings
within a pair, ideally the current Blender 5.2.1/Cycles CUDA, 32-sample pipeline.
At native image resolution, Boundary IoU uses the fixed 0.005-diagonal band rule.

New scenes may have uncalibrated scale. If transform bounds need normalization
to common target dimensions instead of Office48's absolute scene-unit limits,
define that policy at intake and apply it equally to both routes. Version it;
do not silently assume identical metric units across unrelated scenes.

## 4. Budgets, failures and timing

Proposed asset-production cap: **20 minutes per target per route**, excluding
queueing, one-time environment provisioning and B's separately measured shared
startup. Freeze this cap before execution; document platform feasibility before
starting the first target. Use the same cap across complexity groups. A can
iterate code/prototype inspection within the cap using generation evidence only;
B has one model generation under the cap. This is a comparison of the declared
routes at a common resource ceiling, not equal numbers of low-level tool calls.

No quality-based restart is allowed. A technical failure is an attempted case
with its error/time retained. If a common infrastructure failure prevents valid
execution, preserve it and declare a separate corrected run/version; do not
silently erase failed attempts or replace the difficult object. Unsafe session
state must not contaminate subsequent B requests. Record any required model
restart and charge its startup cost to the batch.

Use fixed/interleaved low/high order to reduce temporal confounding, and record
actual hardware/allocations, caches, renderer version, model configuration and
warm/cold state. Do not claim hardware-independent algorithmic speedups from
different deployment machines. If A and B run on different systems, describe
H3 as measured workflow cost on those named systems. Scheduling/queue delays
are separate from compute/service latency and should still be reported.

### Clock boundaries

- Shared preparation: frame/mask review and common room/camera preparation,
  recorded once and reported separately; it is not secretly free input for only B.
- A asset time: task dispatch through saved native asset, including agent/API
  waiting, code execution, inspection and in-budget corrections.
- B variable asset time: request entry through export/cleanup, including input
  handling and provenance. Shared runtime import/model loading is recorded once.
- Common placement/validation time: normalize/import, development-only search,
  static checks and candidate review. Report both automated time and any manual
  intervention separately; preserve failures and waiting.
- Final evaluation time: same view count/settings for both; report separately
  from time to a frozen candidate, and optionally show full delivery wall time.

For workflow-cost comparison, use each A target's asset plus placement/validation
time. For B, add its complete variable asset plus placement/validation time and
1/N of total shared startup/restart overhead. Complete variable asset cost includes
agent orchestration/native review, not just the neural request interval. Also show
raw variable cost and batch total; N is the actual attempted new request count,
not historical objects or only successful outputs. Use N=6 only for an actual
six-request batch. Show cold one-target startup as a separate deployment view.
Do not add nested phase times twice or
use original A alignment-only time as full A production cost. Record agent
review/decision time when available; otherwise label that component unmeasured
and avoid a complete end-to-end latency claim. Keep machine time, human minutes,
API tokens/cost and GPU allocation-seconds as separate quantities.

## 5. Quality, cost and decision rules

### H1: complexity moderates quality advantage

For target i, compute its three-evaluation-view mean Mask IoU Q and
`delta_i = Q_B,i - Q_A,i`. Report Boundary IoU, precision/recall, every view,
static issues, failures and source visibility as secondary evidence.

The primary descriptive interaction is:

`D_quality = mean(delta_high) - mean(delta_low)`.

A positive high-group B-minus-A alone is insufficient: low-group gains could be
larger. H1 receives directional support only if high-group mean delta is positive
and D_quality is positive. Inspect whether Boundary IoU agrees and whether one
case or scene dominates. Report individual values and the three matched low/high
pair contrasts. With three objects per group, this is an exploratory estimate,
not a statistical-significance or population-generalization claim. One seed
provides no SAM seed-variance estimate.

### H3: cost advantage at comparable quality

Raw speed is not sufficient if the output is worse. Predeclare an engineering
quality-eligibility gate for each B-versus-A pair:

- Both outputs are completed and the common static checks have no errors or
  warnings. Unresolved volume checks are recorded separately for this render-only
  study; they are not a claim of collision certification.
- B's final mean Mask IoU is at least A minus 0.02.
- B's final mean Boundary IoU is at least A minus 0.02.

The 0.02 margins are fixed descriptive tolerances, not statistical noninferiority
margins or tuned thresholds. Both IoUs and all eligibility failures remain visible.
Fast, low-quality or invalid outputs cannot count as efficiency wins. Cases where
both routes are poor still need their absolute scores displayed; comparable
quality is not necessarily acceptable reconstruction quality.

For each completed pair report `R_i = T_A,i / T_B,i` with the defined timing scope.
A **quality-qualified cost win** requires the gate above and `R_i >= 1.25`
(B at least 20% faster). Report the win count out of all three attempted targets
in each group; failures stay in the denominator. Display every raw ratio, time,
quality and validity flag. Do not average only successful SAM wins.

H3 receives directional descriptive support if the high group has a larger
quality-qualified win fraction than the low group and at least two of the three
high targets qualify. Report ties or contrary results honestly. Raw group speed
ratios provide context but do not override the quality gate. This rule is a
small-pilot decision aid, not a significance test.

Final evaluation is used once to assess these frozen hypotheses and gates,
never to tune the assets, thresholds, source frames or complexity assignment.
One frozen final candidate per route does not measure the earliest time to a
quality threshold: do not call the endpoint cost result 'time to quality'. A
true quality/time curve would require a separately specified checkpoint protocol.

## 6. Required manifest and execution order

Before authoring/generation, record for each of `low-01..03`, `high-01..03`:
physical object/design identity, source video/hash, scene/camera paths and hashes,
category/subtype, matched-pair ID, three rubric scores and justification,
low-texture eligibility, visibility/truncation notes, semantic target ID,
generation/development/evaluation frame indices and mask paths/review hashes,
common bounds/front/support priors, model/configuration, authoring cap and timing
policy. Missing required data means the target is not yet enrolled. This draft
is not permission to fill missing facts with guesses.

1. Intake and rubric review; freeze six targets, masks, model/tool settings,
   authoring cap, metrics, quality margins and request order.
2. Prepare target-removed scene copies and shared priors. Keep evaluation
   images/masks unavailable to authoring/placement tasks where possible.
3. Run six fresh A procedural-authoring attempts and six B requests with seed 42;
   record assets, code, timing, startup and failures. Freeze native assets.
4. Apply identical development-only placement and review. Freeze all completed
   final candidates before evaluating any of them. Retain incomplete cases.
5. Render/evaluate once; score all masks and Boundary IoU. Count attempted,
   completed, quality-eligible and qualified-cost-win outcomes.
6. Save the per-object table, three matched-pair contrasts, group interaction,
   failure ledger, source/A/B panels and an operation log. No score-based rerun.

A preferred result table is:

| Object | Complexity score/group | A quality | B quality | B-A | A cost | B cost including startup share | Quality eligible | Cost win | Issues |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Pending intake | Pending | Not measured | Not measured | Not measured | Not measured | Not measured | Not assessed | Not assessed | Pending |

Store this new study separately from Office48. Existing Office48 scripts fix
its video, two target IDs and three B seeds; they cannot directly run this
six-object/one-seed study. Generalize the manifest, room/camera/target handling,
request list, A authoring/timing and summary accounting before execution. Do not
change the old frozen protocol or recast existing A assets as freshly timed runs.

## 7. What the result can establish

- H1 only: a bounded complexity-dependent geometry-quality advantage.
- H3 only: similar measured geometry with a bounded workflow-cost advantage.
- Both: stronger evidence for this procedural-versus-SAM route choice on the
  tested low-texture shape family.
- Neither: a useful limitation or counterexample, not permission to regenerate
  until a desired answer appears.

The broad category/source choice is still an intake decision; the group sizes,
one-seed design and hypothesis focus are the user's current requirements.
No texture, unseen-surface correctness or unrestricted-AHa-3D superiority claim
follows from this pilot. A result cannot estimate seed stability with one seed.

The portable three-request B launch is now implemented and CPU-tested; see
[B_RUN.md](B_RUN.md) for the upload package and Great Lakes commands. Real GPU
generation is not claimed by those tests.


November 29 execution update: the available three-case B subset has now completed
real generation and local inspection/import/alignment. See [post-asset procedure](POST_ASSET.md)
and [B alignment report](../../outputs/sam3d-structure-complexity/B-alignment-001/README.md).
The six-view alignment metrics are development evidence; final A/B evaluation
and quality-qualified efficiency remain pending. Known placement/geometry
exceptions are retained, and the desk remains outside the binary H1 groups.


Standalone A authoring update: three fresh procedural assets have now been saved,
source-reviewed, technically validated and native-frozen before room import.
See [A asset procedure and limitations](A_ASSETS.md). Current parent-session
prior B/development exposure means this realization is exploratory and unblinded;
separate Blender processes are not independent authoring-agent sessions. A scene
alignment, final A/B quality and full H3 workflow cost remain pending.


Matched alignment update: the three fresh A assets have reached the same reviewed/
frozen scene stage as B. See [A_ALIGNMENT.md](A_ALIGNMENT.md) and the
[A alignment report](../../outputs/sam3d-structure-complexity/A-alignment-001/README.md).
Alignment-only metrics and static exceptions are retained. Final three-view A/B
evaluation and quality-qualified efficiency are still pending.


Fixed-view evaluation update: all eighteen preregistered A/B renders are scored.
SAM improves operator-chair mean Mask IoU by 0.056229; desk is mixed (+0.008669
Mask IoU with worse Boundary IoU), and chandelier worsens by 0.045360. Only the
operator-chair pair meets the existing engineering quality-eligibility gate;
full matched cost remains missing. See [EVALUATION.md](EVALUATION.md) and the
[final report](../../outputs/sam3d-structure-complexity/evaluation-001/README.md).
The unblinded, one-scene/one-seed subset cannot estimate the binary high-minus-low
H1 interaction or complete H3 quality-qualified efficiency.


Git-only result handoff: [compact evaluation archive](results/evaluation-001/README.md)
contains CSV/JSON, scientific plots and provenance without raw source/render data
or meshes. Historical preparation scripts are archived unchanged under
[reproduction/preparation-001](reproduction/preparation-001/README.md).
