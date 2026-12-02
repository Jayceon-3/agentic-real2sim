# Static object reconstruction pipeline: procedural A and SAM 3D B

This guide connects input preparation, asset construction, Blender import and
alignment, scene review/freeze and fixed-view silhouette evaluation. It records
the completed Office48 experiments and links their stage interfaces. New work
follows the adopted main protocol below; no runs or historical-result changes
are performed by this documentation.

Protocol compatibility was audited on December 1, 2026; see
[STATIC_AB_PROTOCOL_AUDIT.md](STATIC_AB_PROTOCOL_AUDIT.md). The stage sequence is
shared, but historical A and fresh procedural A are different baseline conditions.
On December 1 the user selected **fresh procedural A** for future primary cohorts:
[STATIC_AB_MAIN_PROTOCOL.md](STATIC_AB_MAIN_PROTOCOL.md), protocol ID
`static-fresh-procedural-ab-v1`. Both routes receive the same generation packet;
B uses seed 42 and the post-asset policy/evaluation is shared. Historical fixed A
remains reference evidence. Future quality and time/token tracks are organized in
[SAM3D_QUALITY_COST_PLAN.md](SAM3D_QUALITY_COST_PLAN.md).

**Scope:** one static target per saved room variant, with the room, other objects
and source-camera basis held fixed. The five evaluated physical targets are the
floor cabinet, guest chair, desk, operator chair and chandelier. They come from
two related experiments. These are staged object comparisons, not five fresh
whole-room reconstructions or a completed five-direction autonomous repair system.

## 1. Process and document authority

```mermaid
flowchart TD
    I[Review RGB, masks, room, cameras and object identity] --> F[Freeze shared inputs and view roles]
    F --> A[Route A: fresh procedural asset authoring]
    F --> B[Route B: SAM 3D Objects inference]
    A --> N[Inspect and freeze the native asset]
    B --> N
    N --> P[Import into a separate room copy and align on development views]
    P --> C[Reopen, check invariants and inspect actual images]
    C --> S[Freeze exact scene and placement selection]
    S --> R[Render fixed evaluation views with room occlusion]
    R --> M[Score masks and summarize per object]
    M --> H[Hand off scenes, evidence, scores and limitations]
```

Use this document for navigation. The experiment's frozen contract and actual
stage receipts identify what ran; the linked stage guides explain the interfaces.
Some older guides retain prospective wording such as "pending" or the original
six-object proposal. Completed freezes, operation logs and result archives below
identify the realized subset. Do not rerun old directories to reconcile that prose.

### 1.1 Common workflow versus one experimental protocol

This guide joins two completed protocols; it does not certify that every row
used the same asset-production experiment. The old cabinet/guest-chair A reuses
historical geometry; the three new A assets were freshly authored with disclosed
parent-session exposure. The old headline B result averages seeds 42/43/44,
whereas the new headline uses seed 42. Both studies matched their own A/B
placement/evaluation, using the same visible IoU definition and renderer.

For the adopted new execution, record `protocol_id=static-fresh-procedural-ab-v1`
and `A_mode=fresh-procedural`, seed-42 primary reporting, evidence/budget/clock
scope and the common versioned stopping policy. New A uses isolated authoring
contexts and complete observable timing/usage; the existing unblinded pilot does
not acquire those properties by relabeling. Historical fixed A and unrestricted
AHa-3D are separate conditions, not optional substitutions inside this cohort.
The main protocol governs future choices; frozen receipts govern what ran.

The upstream sources are from the pinned `third_party/aha-3d` checkout at commit
`c4685f3a83b6aa9c55f8564b874ffbf34e2f0751` of
[KevinXu02/aha-3d](https://github.com/KevinXu02/aha-3d/tree/c4685f3a83b6aa9c55f8564b874ffbf34e2f0751).
They supply agent and scene conventions; this repository supplies the A/B protocol,
SAM 3D Objects adapter, matched placement experiments and scoring. Their rules are
linked rather than copied here:

| Source and provenance | What to consult it for |
| --- | --- |
| Upstream [AGENTS.md](../third_party/aha-3d/AGENTS.md) | Agent contract, source preservation, review and completion boundaries |
| Upstream [documentation router](../third_party/aha-3d/docs/INDEX.md) | Find only the current stage's references |
| Upstream [scene workflow](../third_party/aha-3d/docs/SCENE_WORKFLOW.md) | Reference-to-room authoring, complete semantic objects and source-view review |
| Upstream [coordination](../third_party/aha-3d/docs/COORDINATION.md) | Writer claims, output ownership and safe recovery during upstream scene work |
| Upstream [workflow acceptance](../third_party/aha-3d/docs/WORKFLOW_ACCEPTANCE.md) | Declared scope, exact candidate revisions, technical and visual evidence |
| Upstream [asset orientation](../third_party/aha-3d/docs/ASSET_ORIENTATION.md) and [scene variants](../third_party/aha-3d/docs/SCENE_VARIANTS.md) | Front direction, semantic roots, support and stable replacement identities |
| Upstream [placement check](../third_party/aha-3d/docs/PLACEMENT_CHECK.md) | Static geometry, collision/support diagnostics and unresolved coverage |
| Upstream [render execution](../third_party/aha-3d/docs/RENDER_EXECUTION.md) and [results](../third_party/aha-3d/docs/RESULTS.md) | Job completion, evidence-bound selection and delivery |
| Project [initial exploration plan](../Agentic_Real2Sim_Initial_Exploration_Plan.md) | Research responsibilities and dependencies among Directions 1 through 5 |
| Project [static baseline prompt](../prompts/office48_static_baseline_v1.md) | The original Office48 room-authoring scope and source-preservation constraints |

The upstream asset-search capability belongs to its general authoring workflow.
The fresh procedural A experiment deliberately restricts the target to newly
written geometry. This is a project experimental condition, not an upstream rule
or a claim to compare against every AHa-3D retrieval capability. Likewise, the
project's Great Lakes launcher defines the SAM runtime; an upstream local-machine
profile is not a Great Lakes scheduler configuration.

The upstream source-person and full-video obligations apply when those outputs
are requested. The object experiments here have static furniture and fixed-view
evaluation scope; they do not reconstruct people or certify a final room video.
Their freezes and metric reports are not upstream full-scene acceptance receipts.

## 2. Agent, code and teammate responsibilities

The agent coordinates the stages, writes or selects the procedural builder,
interprets native orientation, inspects actual source/render images, records
findings and selects exact saved revisions. Blender and Python perform the
operations; the placement optimizer performs the bounded numerical search.
Agent execution therefore does not imply code-free or exclusively manual fitting.

| Stage | Agent/reviewer work | Executable work and output |
| --- | --- | --- |
| Input preparation | Confirm target identity, source visibility, mask quality and view separation | Extract frames; validate and hash inputs; write frozen lock |
| A asset | Infer source-supported construction and document uncertain hidden parts | Write/run procedural Blender builder; save editable asset and inspection renders |
| B asset | Confirm the exact image/mask request and inspect output quality | SAM 3D inference; export GLB, native pose and runtime receipts |
| Orientation and placement | Review native axes/front/support; select only development evidence | Export triangles/cameras; optimize whole-object transform; import and reopen |
| Scene closeout | Inspect source comparisons and static exceptions; record limitations | Check camera, geometry/material binding and non-target invariants; freeze hashes |
| Evaluation | Review evidence and interpret metrics without changing the selected candidate | Render visible masks; compute per-view scores and aggregate |

Under the [project allocation](../Agentic_Real2Sim_Initial_Exploration_Plan.md#4-collaboration-and-dependencies),
Direction 1 owns generation/import integration and coordinates with Direction 4
on alignment. Direction 4 traces units, axes and coordinate/scale corrections.
Direction 2 owns verifier rendering, scoring and detection studies. Direction 3
supplies source-frame candidates and studies their effects. Direction 5 consumes
structured feedback for repair/re-verification. A cross-stage agent run can help
execute these tasks without changing their research ownership. The current five
object results do not demonstrate that all five directions are integrated.

## 3. Shared inputs: prepare once, then freeze

### 3.1 Establish the room and camera basis

Reuse the saved Office48 common room and its camera cache:

- Room: `outputs/office48-baseline-001/blender/furnished-v006/room.blend`.
- Camera cache: `outputs/office48-baseline-001/inputs/camera-v001/camera.npz`.
- Source: `data/local/office48/source.mp4`, 303 native frames at 30 fps,
  1280 x 720. Source frame `n` maps to Blender frame `n + 1`.

For a new video, first establish matching reference geometry, aligned cameras and
an authored room using the upstream [Pi3X reference guide](../third_party/aha-3d/docs/PI3X_GEOMETRY_REFERENCE.md)
and [scene workflow](../third_party/aha-3d/docs/SCENE_WORKFLOW.md). Pi3X geometry
is reference material, not the editable authored room. Reusing an existing room
does not require recomputing that reference. Record camera preprocessing,
interpolation, intrinsics and axis conversions. Office48 scene units are
uncalibrated predicted metres, not measured physical dimensions.

Confirm the target's stable `instance_id`, semantic class, complete hierarchy and
support. Fresh A/B trials use target-removed common room copies with the same
non-target geometry/materials and numeric layout priors. Historical A extraction
uses the original target asset under the distinct condition described below.

### 3.2 Separate the evidence roles

For each target, fix one generation view, two alignment/development views and
three evaluation views. Their source indices must be distinct within that target.
Under the active main protocol, routes receive the same generation RGB/mask and
permitted priors; development views determine placement; evaluation views measure
the frozen result. This is not a claim that historical A was originally authored
from only its later generation packet.

The realized Office48 view assignments are:

| Target | Generation source frame | Alignment source frames | Evaluation source frames |
| --- | ---: | --- | --- |
| Floor cabinet | 302 | 240, 270 | 210, 255, 285 |
| Guest chair | 225 | 0, 270 | 30, 195, 240 |
| Desk | 225 | 45, 270 | 15, 240, 302 |
| Operator chair | 225 | 30, 270 | 45, 240, 302 |
| Chandelier | 78 | 45, 120 | 30, 90, 146 |

These are the existing experiments' fixed views, not recommendations for a new
video. Earlier annotation and parent-session exposure prevent a claim that all
evaluation source content was strictly unseen.

Use native-resolution binary **L-mode PNG masks with values 0/255** for these
experiments. White means the visible target, excluding background, gaps and
occluded portions. A colored overlay or isolated model render is not the source
reference mask. Freeze source-ambiguous ignore regions before inspecting A/B
scores and apply them equally. Inspect actual images; a segmentation confidence
score or a recorded review flag alone does not establish annotation quality.

SAM3 can prepare mask candidates through the [staged tool workflow](../scripts/sam3d_objects/WORKFLOW.md).
The three new local Office48 objects instead used manually specified/refined
visible annotations because SAM3 was unavailable locally. This is recorded in
[PREPARATION.md](../experiments/sam3d-structure-complexity/PREPARATION.md).
Reviewed annotations remain approximate source evidence, not physical 3D truth.

### 3.3 Freeze before the A/B fork

The freeze binds source identities, target IDs, image/mask/ignore bytes, frame
roles, room and camera identities, shared priors and review records. New inputs
or corrected labels require a new preparation revision, not edits to an old lock.
Generation-only branch packets exclude evaluation annotations.

| Realized experiment | Shared input contract | Preparation interface |
| --- | --- | --- |
| Cabinet and guest chair | `outputs/office48-sam3d-ab/frozen-v1/lock.json` | [Two-object protocol](../experiments/office48-sam3d-ab/README.md), `run.py extract` and `freeze` |
| Desk, operator chair, chandelier | `outputs/sam3d-structure-complexity/preparation-001/frozen-v1/lock.json` | [Preparation guide](../experiments/sam3d-structure-complexity/PREPARATION.md), `prepare_common.py audit` and `freeze` |

These runners validate experiment-specific contracts. They are not one generic
command accepting any new scene or object ID. A new study needs its own declared
manifest, output paths, budget and any required adapter changes.

## 4. Route A: procedural construction

### 4.1 Fresh A for the three new objects

Inputs are the frozen generation RGB/mask, permitted common layout/support priors
and reviewed object identity. The agent authors the target with Blender primitives,
curves, modifiers and project/upstream helpers. It documents inferred unseen
construction. No SAM target mesh, ready-made catalog target, copied historical
target code or B placement is used to construct this restricted A candidate.

The actual builders are `author_desk.py`, `author_operator_chair.py` and
`author_chandelier.py` under `experiments/sam3d-structure-complexity/`, supported
by `author_asset_common.py`. Each starts in an empty background Blender process.
They preserve editable native parts and save an evaluated static GLB for technical
comparison. Native orientation is reviewed: Z up, chair access toward local -Y,
and the desk's long dimension along local X.

The asset stage saves `asset.blend`, `object.glb`, evaluated geometry, inspection
views, input bindings and source/native review. `validate_a_assets.py` reopens
the native asset and checks the GLB round trip; `freeze_a_assets.py` writes
`native-assets-freeze.json` before any room import or placement fitting.

See [A_ASSETS.md](../experiments/sam3d-structure-complexity/A_ASSETS.md) for the
prepared-run prerequisites and exact execution/closeout interface. The run's
operation log records actual command order, technical failures and review.

The completed run is `outputs/sam3d-structure-complexity/A-assets-001/`.
Separate Blender processes were used, but the same parent agent already knew B
and development evidence. The realized authoring is **unblinded exploratory A**,
not independent blind authoring sessions. Partial authoring clocks do not supply
missing API latency, tokens or complete workflow cost.
Future primary runs must satisfy the [adopted main contract](STATIC_AB_MAIN_PROTOCOL.md),
including actual agent-context isolation and cost collection. Existing builders
and stage code alone do not supply that dispatcher/instrumentation.

### 4.2 Historical A for cabinet and guest chair

The older comparison extracts the original code-authored targets from the saved
room. It normalizes their coordinate representation for matched fitting, preserves
their geometry/materials, and optimizes placement under the same recorded B policy.
It does not create a fresh target or measure original authoring cost.

The stage sequence is `a.py init -> prepare -> align -> build -> development ->
freeze -> evaluate -> report`. The completed run is
`outputs/office48-sam3d-ab/a-run-001/`; exact commands and constraints are in
[A_WORKFLOW.md](../experiments/office48-sam3d-ab/A_WORKFLOW.md).
Report this condition as fixed historical procedural A, separately from fresh A.
Sections 4.1 and 4.2 describe different historical realizations. Section 4.2 is
reference evidence outside the selected fresh-A primary protocol; it cannot
substitute for new A or provide missing production costs. The decision is recorded
in the [protocol audit](STATIC_AB_PROTOCOL_AUDIT.md#3-a-unified-run-must-choose-one-a-definition).

## 5. Route B: SAM 3D Objects

Inputs are the same allowed generation RGB/mask, a fixed seed, upstream source
and checkpoint configuration. A request does not consume evaluation masks.

[`infer.py`](../scripts/sam3d_objects/infer.py) validates and copies inputs, records
source/runtime identities, adapts the known upstream CUDA initialization in a
run-local copy, loads the model, infers the object and exports native artifacts.
The upstream checkout is not edited. The lower-level
[run guide](../scripts/sam3d_objects/README.md) documents CUDA, mask channels,
checkpoint layout, validation-only behavior and phase timing.

| B artifact | Meaning |
| --- | --- |
| `object.glb` | Generated native mesh and appearance; not yet a room-aligned candidate |
| `pose.json` | Native model pose/scale; not a ready-to-apply Blender room transform |
| `request.json`, `inputs.json`, `inputs/` | Exact request, copied/normalized image-mask inputs and overlay |
| `report.json`, `events.jsonl` when enabled | Status, phase timings, GPU memory and failure stage |
| `provenance.json`, `checkpoint.json`, `artifacts.json` | Source/runtime/checkpoint metadata and artifact identities |
| `batch.json` for resident runs | Request order, completion, shared model/session identity and batch cost |

On Great Lakes, use the existing dedicated SAM environment and configured Slurm
launcher. No inference runs on a login node. Submit only the declared requests;
retain initialization time, failures and attempted counts. Each output directory
is new. A scheduler submission or `--validate-only` result is not completed
inference, and `completed` is not a visual quality judgment.

The older B run contains two objects x seeds 42/43/44, retained under
`outputs/office48-sam3d-ab/generation-001/`; its procedure is the
[two-object protocol](../experiments/office48-sam3d-ab/README.md).
The new B run contains desk, operator chair and chandelier at seed 42, retained
under `outputs/sam3d-structure-complexity/B-generation-001/`. Follow
[B_RUN.md](../experiments/sam3d-structure-complexity/B_RUN.md) for its upload,
verification, single-process resident execution and completion checks.

The new batch reused one model/session in order `false, true, true` and recorded
476.247 seconds under its batch timing scope. This is a generation-batch
measurement, not total agent reconstruction time. Do not add seeds or regenerate
to obtain a more favorable asset without declaring a separate experiment.

## 6. Common stage: import and development-view alignment

### 6.1 Inspect axes, then apply an explicit placement contract

Inspect native front/side/back geometry and materials before fitting. Record the
asset orientation, support anchor and any missing shape. A native `pose.json`
must not be applied blindly, and an identity placement file is only a placeholder.

The [generic importer](../scripts/sam3d_objects/README.md#import-an-existing-glb-into-an-aha-3d-scene)
defines placement after Blender's glTF import:

```text
p_world = T @ R_XYZ @ S @ p_imported
```

Translation is in scene metres, XYZ Euler angles are in degrees and scale is
positive. The generic importer supports three scale factors; the A/B experiment
restricts them to **uniform** scale. The imported origin is the pivot. There is
no implicit centering, floor snap, measured size fitting or canonical front.
The reviewed normalization and support policy must supply those choices.

B imports its frozen GLB. Fresh A appends its frozen editable hierarchy from
`asset.blend`, retaining parts/modifiers/materials. Historical A transforms the
complete original target root. Each candidate starts from its matching common
room, and only that target changes. Other objects remain as fixed occluders.

### 6.2 Run bounded fitting on the two alignment views

The three-object executable chain is documented in
[POST_ASSET.md](../experiments/sam3d-structure-complexity/POST_ASSET.md) for B and
[A_ALIGNMENT.md](../experiments/sam3d-structure-complexity/A_ALIGNMENT.md) for A:

1. Initialize a new run with `post_common.py init` for B or `init-a` for A.
2. Use `post_blender.py --stage export` to export native evaluated triangles,
   unchanged room occluders and alignment cameras, plus inspection views.
3. Inspect native orientation and bind the real review/export evidence into the
   run contract. Compile the existing C++ proxy rasterizer in the new run.
4. Run `post_align.py` for each case. It fits the complete object's transform,
   never its raw geometry, using alignment annotations and permitted priors.
5. Use `post_blender.py` stages `import`, `render` and `diagnostics` to save/reopen
   candidates, render development evidence and retain static findings.
6. Collect results with `post_report.py collect`, inspect them and record review.

This is numerical optimization coordinated by the agent. The recorded new-object
policy uses differential evolution (seed 442, population factor 7, up to 24
iterations), then Powell refinement (up to 220 function evaluations), with
320/640-pixel CPU triangle proxies. Seed 442 is a search seed, distinct from SAM
generation seed 42. The loss and bounds are shared between the paired A/B runs.

| Three-object constraint | Recorded policy |
| --- | --- |
| Translation | X/Y bounds of +/-0.50/0.55 scene metres about the common prior |
| Scale | Uniform multiplier 0.65 to 1.45 relative to shared prior height |
| Pitch/roll | Fixed upright after reviewed native normalization |
| Desk and operator-chair yaw | 90 +/-25 degrees in the normalized convention |
| Chandelier yaw | Full yaw; no declared semantic front |
| Desk/operator-chair support | Minimum Z at the shared lower bound |
| Chandelier support | Maximum Z at the shared upper bound; no floor snapping |

These are uncalibrated historical layout priors and case-specific constraints,
not universal physical placement rules. Do not widen bounds after seeing the
evaluation result. The older two-object search has its own retained conventions
and a 150-second global-search callback cutoff; consult
[A_WORKFLOW.md](../experiments/office48-sam3d-ab/A_WORKFLOW.md) and the historical
[B snapshots](../experiments/office48-sam3d-ab/reproduction/agent-run-001/README.md).
Those snapshots require their original layout and are not portable CLI tools.

## 7. Technical checks, visual review and scene freeze

After import, reopen the actual saved `.blend` and verify:

- The stable semantic target root and complete hierarchy exist.
- The selected transform and native evaluated geometry/material binding remain
  consistent; no nonuniform stretching or target geometry repair was introduced.
- Non-target geometry, transforms/material assignments and camera basis remain
  unchanged under the experiment's recorded checks.
- All 303 camera poses/intrinsics pass the recorded camera-cache comparison.
- The selected support anchor and static placement diagnostics are recorded;
  open meshes, collisions, unknown support and unverified volume checks remain
  visible rather than silently accepted.

The agent then inspects actual native/source/development images and the detailed
diagnostic findings. Image paths, observations, reviewer identity, uncertainty
and unresolved issues belong in the review record. Successful checks and hashes
establish technical consistency, not source fidelity or full-room acceptance.
Use the upstream [placement-check interpretation](../third_party/aha-3d/docs/PLACEMENT_CHECK.md)
and [review requirements](../third_party/aha-3d/docs/WORKFLOW_ACCEPTANCE.md) as the
referenced conventions; retain the experiment's narrower scope.

Freeze **all candidates in the declared evaluation batch** before examining its
evaluation scores. For the new experiment, `post_report.py freeze` writes
`frozen-candidates.json`, binding scenes, placements and review. A also binds its
native asset freeze and paired policy-equivalence audit. The older workflow
similarly freezes two A scenes and six B scenes in their own run records.

Freeze means the selected bytes are fixed for evaluation. A poor candidate can
remain a valid frozen experimental observation. Subsequent corrections require
new development outputs and a clearly distinct comparison; preserve the original.

## 8. Fixed-view rendering and mask evaluation

### 8.1 Render the frozen scene, preserving occlusion

The shared renderer is [`scene.py`](../experiments/office48-sam3d-ab/scene.py).
It reads the saved source camera, selects the semantic target hierarchy, retains
other scene occluders, hides reference-only geometry and exports RGB plus a
binary Object Index mask from the same render. Historical production settings
were Blender 5.2.1 LTS, Cycles CUDA, 32 samples, render seed 0 and 1280 x 720.
Mask antialiasing and denoising are disabled. Keep A/B settings identical and
document any platform/device differences.

The three-object [evaluation guide](../experiments/sam3d-structure-complexity/EVALUATION.md)
defines `evaluate.py init`, `evaluate_blender.py`, `evaluate.py score` and
`evaluation_report.py`. Initialization binds the fixed candidates, view list,
renderer/scorer identities, task order and aggregation before evaluation renders.
It requires the already prepared/frozen upstream artifacts, not an empty run
directory alone. Follow that stage contract for a separate declared run.

The older A runner's `evaluate` stage and B protocol use the same visible-mask
renderer. An isolated object render includes surfaces that the source camera
cannot see behind occluders; it is useful for inspection, not as the prediction
for a visible-reference silhouette score.

### 8.2 Compute scores on the original raster

For reference mask G, predicted visible mask P and non-ignored region V:

```text
Mask IoU = |G intersect P intersect V| / |(G union P) intersect V|
```

The scorer preserves the full source raster. It checks view completeness,
binary mask format, dimensions and artifact identities; it does not translate,
crop or resize a prediction to improve overlap. Empty predicted foreground scores
zero when valid reference foreground exists; missing/failed outputs need an
explicit reason rather than an invented score.

The existing [secondary-metric protocol](../experiments/office48-sam3d-ab/SECONDARY_METRICS.md)
adds Boundary IoU, precision, recall and error diagnostics. Its fixed interior
boundary width is 0.005 of the image diagonal, rounded to seven pixels at
1280 x 720. It documents ignored-boundary neighborhoods and undefined metrics.
Thin structures can occupy nearly the entire boundary band, so Boundary IoU
may provide little additional information for the chandelier.

Report every per-view score and the equal-weight mean over three views per
asset. For the old B condition, then report the mean/sample standard deviation
over three seeds; A has one fixed asset. The three new objects have one A and
one B candidate each, so they do not estimate generator seed variation. Do not
replace these means with pooled pixel counts or count camera views as independent
object/room replicates.

IoU alone does not identify whether a mismatch was caused by geometry, scale,
translation, camera calibration or an incorrect occluder. Direction 2's controlled
perturbation/failure-detection study is a separate next use of these artifacts.
Direction 5's repair loop would use development feedback and new scene revisions;
it must not optimize against the fixed evaluation annotations.

## 9. Realized five-object results and evidence map

| Object | A realization | B assets | A mean Mask IoU | B mean Mask IoU |
| --- | --- | --- | ---: | ---: |
| Floor cabinet | Historical procedural | Seeds 42/43/44 | 0.257198 | 0.258628 |
| Guest chair | Historical procedural | Seeds 42/43/44 | 0.685508 | 0.866870 |
| Desk | Fresh procedural, unblinded | Seed 42 | 0.497606 | 0.506274 |
| Operator chair | Fresh procedural, unblinded | Seed 42 | 0.590724 | 0.646953 |
| Chandelier | Fresh procedural, unblinded | Seed 42 | 0.251397 | 0.206036 |

The B means for the first two rows average three per-seed view means; the other
rows each have one B asset. There are **14 selected room scenes and 42 evaluation
RGB/mask pairs**: eight scenes/24 pairs from the old experiment and six scenes/18
pairs from the new one. Each scene changes one target; these are not fourteen
different rooms or one final room with all five SAM replacements.

For a consistent single-seed descriptive endpoint, the earlier shortlist already
specified seed 42. Recomputing the two old seed-42 means gives cabinet B=0.254622
(B-A=-0.002575) and guest-chair B=0.878312 (B-A=+0.192804). The three new rows are
already seed 42. This selects ten existing scenes/thirty image pairs from the
fourteen-scene archive, without new generation or evaluation. See the audit's
[five-row seed-42 table](STATIC_AB_PROTOCOL_AUDIT.md#existing-single-seed-reporting-cross-check).
It standardizes seed aggregation only; historical and fresh A remain separate
strata. Preserve the original +0.181362 three-seed guest-chair result above.

| Evidence | Git-tracked compact record | Large local run root |
| --- | --- | --- |
| Old A/B comparison | [A/B archive](../experiments/office48-sam3d-ab/results/a-run-001/README.md) | `outputs/office48-sam3d-ab/a-run-001/` |
| Old six B selections | [B archive](../experiments/office48-sam3d-ab/results/agent-run-001/README.md) | `outputs/office48-sam3d-ab/agent-run-001/` |
| New A assets | [A asset procedure](../experiments/sam3d-structure-complexity/A_ASSETS.md) | `outputs/sam3d-structure-complexity/A-assets-001/` |
| New matched placements | [A alignment](../experiments/sam3d-structure-complexity/A_ALIGNMENT.md), [B alignment](../experiments/sam3d-structure-complexity/POST_ASSET.md) | `outputs/sam3d-structure-complexity/{A,B}-alignment-001/` |
| New final A/B evaluation | [Three-object archive](../experiments/sam3d-structure-complexity/results/evaluation-001/README.md) | `outputs/sam3d-structure-complexity/evaluation-001/` |

The desk is a borderline structural-complexity case, not an enrolled low-group
example. The intended six-object grouping is incomplete. Chair improvement,
near-zero cabinet difference, mixed desk metrics and worse chandelier scores
are all retained. The engineering quality gate qualifies only the operator-chair
pair in the new run; it is not physical acceptance or a completed cost result.
Original A authoring cost and complete matched new A/B cost remain unavailable.
These findings do not establish general complexity benefits or full-pipeline speedup.

## 10. Direction 2 handoff and resumption boundaries

For a new execution, distinguish failure recovery from a new quality experiment:

| Situation | Next action |
| --- | --- |
| Input path, mask dimensions or hash check fails | Correct preparation in a new revision before consuming it |
| Inference fails or Slurm stops the process | Retain reports/logs and completed requests; diagnose, then declare a new output attempt |
| Asset is technically generated but visually poor | Record the limitation; retain the fixed-budget candidate instead of selecting favorable reruns |
| Native orientation or development placement is unresolved | Continue only within the declared development policy; retain unsuccessful attempts |
| Final scene or mask changes after freeze | Treat it as a new revision; the old receipts no longer identify that changed file |
| Evaluation exposes a mismatch | Report it against the frozen candidate; any later repair is a separately labeled development experiment |
| Data transfer appears damaged | Check archive size/SHA256, extract to a new directory and verify the indexed files before rerunning producers |

The local artifact package is
`outputs/direction2-five-object-handoff-20261130-v001.zip`. It contains the fourteen
unchanged final scenes, reference inputs/ignore masks, camera cache, placements,
development/evaluation renders, metrics and review records. Its root README,
`scenes.csv`, `evaluation_views.csv` and `handoff.json` provide portable relative
paths; `tools/verify_handoff.py` checks SHA256 identities and independently
recomputes all 42 saved Mask IoUs with NumPy/Pillow. It does not rerender Blender.

The package was also freshly extracted and all fourteen extracted scenes opened
read-only in Blender 5.2.1 with their target root and source camera present.
Required external textures/linked libraries were absent; three A scenes retain
only weak append-provenance paths. The adjacent `.zip.sha256` and
`.integrity-check.json` record the archive check. These are local generated
artifacts, not files guaranteed to exist in a Git-only checkout.

Tracked source and compact result records are available through Git. Source
video, model weights/environments, native generation bundles, original preparation
templates and temporary search caches are excluded from this selected handoff.
A live remote-cluster inventory was not checked. Historical manifests keep
their original paths and may reference excluded data; this is a verifier dataset
handoff, not a claim that every original full-pipeline command resumes from the
archive alone. Use the indexed saved scenes/masks for verifier work, and restore
the full prerequisites when reproducing the original authoring/generation study.

The separate `frame_selection_verifier_handoff_v2.zip` is a **TUM** experiment
with rear chair, monitor and divider, six native SAM outputs, 640 x 480 RGB and
574 x 434 camera preprocessing. Its existing GLBs are not evidence of completed
room placement. Do not mix its object IDs, camera basis, masks or placements
with this Office48 dataset.

For a new run, record the source and code identities, declared scope/budget,
agent model/settings when known, input masks/views, native asset freeze, reviewed
orientation, placement policy and traces, final scene selection, render receipts,
all view scores, runtime/cost coverage, failures and manual interventions. Use
new output paths and retain unresolved findings. Independent unattended agent
experiments follow their separate [EXP protocol](../experiments/README.md);
these staged A/B runs must not be relabeled as unattended independent trials.
