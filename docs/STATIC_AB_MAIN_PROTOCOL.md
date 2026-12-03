# Static asset A/B main protocol: fresh procedural A versus SAM 3D B

Status: adopted by the user on December 1, 2026 (America/New_York).
Protocol ID: `static-fresh-procedural-ab-v1`.
Baseline mode: `fresh-procedural`.

This is the prospective main protocol for asset-route quality and cost studies.
It governs new cohorts; it does not rewrite the completed Office48 experiments
or authorize new generation by its existence. The comparison is the procedural
asset branch versus SAM 3D, not the unrestricted full AHa-3D agent with retrieval.
The [pipeline guide](STATIC_AB_PIPELINE.md) describes stage interfaces; the
[compatibility audit](STATIC_AB_PROTOCOL_AUDIT.md) identifies historical deviations.
The [next-experiment plan](SAM3D_QUALITY_COST_PLAN.md) gives the two research tracks.

## 1. Research questions and unit of comparison

For the same physical target and permitted source evidence:

- Quality: does SAM improve final fixed-view visible geometry over fresh
  procedural authoring under the declared resource ceiling?
- Cost: at comparable final quality and validity, does SAM reduce agent wall
  time or language-model token use? Time, tokens, GPU use and money are distinct.

The unit is one physical object paired across A/B. One seed or several cameras
does not create independent objects/agent trials. Define object families and the
scope of any conclusion before seeing the new outputs. Scalar complexity is an
optional source-only attribute; testing the earlier low/high H1 interaction still
requires its declared balanced enrollment and cannot be inferred from a chair pilot.

## 2. Shared evidence and intake freeze

Before either route runs, freeze:

1. Target identity, category/design, source-video/room/camera identities and hashes,
   native resolution/timing, source-supported facing/support and scale uncertainty.
2. One generation RGB plus reviewed visible mask; two distinct alignment views;
   three distinct evaluation views. All six indices are disjoint per object.
   Apply consistent selection/visibility rules, not identical frame numbers across objects.
3. Binary native-resolution masks, any source-ambiguous ignore regions, reviewers,
   annotation effort and visibility/truncation/angle limits. Freeze ignores before outputs.
4. A target-removed common room, unchanged non-target objects, cameras and numeric
   layout/support priors. No original target mesh/reference geometry is an A template.
5. Cohort roster/selection reason, routes, asset cap, request order, tool/model/
   checkpoint/code versions, metric/gate definitions, cost endpoints and missing-data rules.

A/B receive the same generation RGB/mask and permitted prior packet. Record
actual consumption separately: SAM's neural call consumes RGB/mask; shared numeric
priors are also available to orchestration/normalization/placement. Do not claim
the model consumes numeric metadata merely because it is stored in a request.
Neither route may use alignment/evaluation evidence to author or repair geometry.

## 3. Asset routes

| Requirement | A: fresh procedural | B: SAM 3D |
| --- | --- | --- |
| Output | New editable target and frozen evaluated static export | Native generated GLB and original model/runtime receipts |
| Generation | Agent writes new Blender/RoomKit primitives/curves/modifiers | One predefined RGB/mask call, seed 42 |
| Disallowed | Historical target code/mesh, catalog target, B output or another image-to-3D route | Best-of-seed/frame selection and manual geometry repair |
| Generic infrastructure | Fixed generic helpers allowed; identify/version them before tasks | Fixed launcher/environment/source/checkpoint; record actual identity |
| Native review | Same declared identity/orientation/export checks and review rubric | Same rubric; retain defects and failure evidence |

Use a new isolated authoring-agent context per A target, with the same configured
model/reasoning setting, prompt template and tool permissions. An empty Blender
process alone is not agent isolation. A must not see B outputs or development/test
evidence; the paired generation coordinators must not leak those into prompts.
Record the configured model identifier rather than infer it from an application name.
Unknown settings or prior exposure are deviations, not proof of controlled equality.

The asset-production ceiling is 20 minutes per target per route, matching the
existing proposed ceiling. The cap excludes queueing, one-time environment
provisioning and B's separately measured shared startup. Exclusion from this
per-target cap does not make startup free: charge all initialization/restarts to
the cold or amortized workflow costs in Section 6. A can inspect/correct
generation-based drafts within that cap and stop normally when ready; do not
force it to spend the full cap or
withhold useful generic tools to favor B. B gets one model candidate, not extra
quality retries. Keep technical failures/corrections and their costs. Declare
any common-infrastructure corrected attempt separately before rerunning.

B uses resident reuse for its actual new batch. Log request order, PID/session/
model identity, initialization and cleanup. Optional seed-43/44 replication is a
separate preregistered robustness stratum applied to the declared targets, not
only favorable outputs. No new calls are implied by this document.

## 4. Identical post-asset treatment

Freeze each native asset before alignment. Permit only positive uniform scale,
upright yaw and whole-object translation. Preserve native geometry/materials and
all non-target room objects. Use source-defined facing and floor/ceiling support
rules; different object priors are allowed under the same declared rule.

For Office48, use the maintained iteration-limited `post_align.py` policy:
XY +/-0.50/0.55 scene metres about the shared prior; relative scale 0.65--1.45;
source-facing yaw +/-25 degrees, or full yaw only for a declared nondirectional
object; pitch/roll zero; shared min-Z for floor objects or max-Z for hanging fixtures.
Use the same loss, DE seed 442/population factor 7/max 24 iterations and 640 px
Powell max 220 calls for both routes, with 320/640 px proxies. No 150-second
legacy callback. Standard algorithm convergence may produce different actual call counts.

Other scenes need a versioned adapter/normalization and support/bound policy
before intake freeze. Current Office48 code contains fixed raster, camera and
room-bound assumptions; it is not automatically valid for a TUM clip. Do not
resize source data or reuse Office48 bounds to make a different camera basis fit.

Save/reopen; verify native binding, non-target invariants, camera trajectory,
static findings and actual source/development views. Freeze both routes' exact
scenes/placements before decoding evaluation evidence. Geometry or placement
correction after evaluation belongs to a separate development study.

## 5. Final quality and engineering gate

Render the same three fixed evaluation views per object under the same native
raster, source cameras, occluders, Blender/Cycles/device/samples/seed and mask pass.
The recorded Office48 configuration is Blender 5.2.1/Cycles CUDA, 32 samples, seed 0,
binary Object Index masks, no antialiasing/denoising and 1280 x 720. Freeze any
platform change as a cohort version before execution.

Primary quality is equal-weight three-view mean visible Mask IoU. Report all
view scores, Boundary IoU (0.005-diagonal interior band), precision/recall and
static findings. Undefined metrics remain explicit, not dropped from means.
Thin structures may be entirely boundary; that is not independent metric confirmation.

Retain the existing descriptive cost-eligibility gate:

- Both routes complete and static reports have no errors or warnings.
- `Q_B >= Q_A - 0.02` for mean Mask IoU.
- `BoundaryIoU_B >= BoundaryIoU_A - 0.02`.

Unverified volume/facing coverage stays visible; eligibility is not physical
acceptance. Display absolute quality because two equally poor candidates are
not necessarily useful reconstructions. Margins are fixed engineering tolerances,
not statistical noninferiority claims. Gate failures remain in attempted counts.

## 6. Cost collection and endpoints

Record task dispatch before any per-object source inspection/prompt/authoring
starts. End asset time at the saved, reviewed native-candidate freeze. Separately
record common import/alignment/check/review through final scene freeze. Capture
agent/API waiting, tools, inspection, corrections and failures; do not equate
Blender execution time with route completion. Final evaluation time is separate.
Use wall-clock intervals without double-counting overlapping/nested phases.

Shared frame/mask/room preparation and one-time infrastructure setup are logged
separately for both methods. Any target-specific manual intervention is charged
to its route. Freeze the schema/order before targets, and audit it on a small
measurement rehearsal before claiming a cost study.

| Cost | Required records and interpretation |
| --- | --- |
| Agent-visible latency | Full per-route task dispatch through frozen candidate; separate queue/setup and named-machine deployment differences |
| B runtime startup | Runtime/model initialization, all restarts and actual batch overhead; cold first use and resident operation reported separately |
| B amortized cost | Startup/restarts divided by the actual N attempted new requests, including failures, not historical objects or only successes |
| Language-model tokens | Raw provider usage for generation/orchestration, tool continuations, native review, corrections and common-stage review; input/output/cache/reasoning categories as actually exposed |
| Missing usage | `not_measured`/null; no estimation from code length or conversation length, no inferred zero |
| GPU/CPU use | Named device/allocation, process/compute time and peak memory when observed; not convertible to language-model tokens |
| Money | Only from recorded provider/billing rates and usage; preserve timestamp/billing scope, do not infer from token savings alone |

SAM inference itself is not a language-model call, but B's complete agent workflow
can consume tokens. Count those calls. Avoid double-counting provider categories
that are subsets of other totals. Use the same agent configuration/common review
rubric across routes; equal rules do not require artificially equal call counts.

For a shared B batch, report variable per-request cost, whole-batch total,
single-target cold use and the declared amortized resident use. Do not credit
only warm requests while hiding initialization. Distinguish measured cold first
use from a derived cold-cost estimate for later requests. Any comparison across A40 and
local workstation deployments is a workflow result on those systems, not a
hardware-independent speedup.

Report paired `T_A/T_B` and token totals/ratios/differences, all with scope and
missing-data flags. The existing qualified-time-win rule remains quality gate
plus `T_A/T_B >= 1.25` (B at least 20% faster). Report token reduction separately;
no new binary token threshold is adopted here. A token gain with higher latency/
GPU cost supports a token-only claim, not an unqualified overall-cost claim.
Choose primary cost endpoints before runs; report both time and tokens even if
only one is favorable. If usage is inaccessible, that token endpoint is unmeasured.

## 7. Historical evidence and implementation status

Historical cabinet/guest-chair A and the three same-parent fresh A examples
remain exploratory/development strata with their original freezes and limits.
They do not become independent, fully timed main-protocol trials through relabeling.
Use known outcomes to formulate the new cohort's source-defined hypothesis,
then retain every preregistered new target/result rather than selecting winners.

Existing stage code covers the realized Office48 mechanics. The
[cost collector](../scripts/sam3d_objects/COST_COLLECTION.md) now provides
prospective phase clocks, an explicit provider-usage bridge, SAM batch runtime
import and candidate-bound quality/cost reporting. It does not discover unlogged
API calls, dispatch isolated agents or adapt arbitrary scenes. Connect every
real API call and verify the complete measurement on a rehearsal before calling
a new cohort fully instrumented. Documentation and CPU tests do not establish
actual provider-usage access or enforce every execution rule.
