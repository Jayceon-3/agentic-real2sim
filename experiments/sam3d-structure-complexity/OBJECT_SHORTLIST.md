# Six-object shortlist: retain two completed cases and add four targets

Updated: November 29, 2026 (America/New_York).
This is a source-informed shortlist, not a completed/frozen enrollment manifest.
No new generation is authorized by the existence of a row alone; source identity,
group assignment and the six-view input protocol must be checked first. The user
has selected reuse of the two completed physical targets plus four additional
targets, rather than discarding the existing work or generating six new targets.

## Preparation update (November 29)

The user explicitly deferred the monitor because its source clip, matching room
and camera cache are unavailable. Shared source inputs for the three Office48
cases are staged and frozen; see [preparation details](PREPARATION.md). No new
A/B asset has been created. Source inspection classified the trestle desk as
rubric score 3 (borderline), so it is not enrolled as low. Do not confuse ready
source inputs with a fully enrolled binary-complexity study. Operator-chair
occlusion and the chandelier's limited view span are retained limitations.

## 1. Proposed primary list

| Study ID | Proposed stratum | Physical target | Source and exact identity | Existing evidence | Remaining work |
| --- | --- | --- | --- | --- | --- |
| low-01 | Low, box-dominated | Floor cabinet behind the desk | Office48; `furniture/cabinet` | Completed original A plus SAM seeds 42/43/44; frozen alignment/evaluation | Retain all results; use seed 42 for the single-seed primary table; source-only complexity review |
| low-02 | Low candidate, planar/straight-part construction | Main trestle desk | Office48; `furniture/desk` | Common room/camera, source video, original procedural desk and source-review records exist | Confirm desk-only mask excludes papers, bottle and other supported props; inspect whether braces make it borderline; select/review six views; fresh timed A and one B request |
| low-03 | Low candidate, panel plus stand | Far black monitor behind books | TUM `freiburg3_long_office_household`; historical object ID `monitor_2`, not the near silver monitor | `monitor_2_inputs/1410/` and `1440/` contain RGB/mask/source metadata; prior inference pilots exist | Locate matching full source clip, camera trajectory and target-removed A room; map ID to actual scene semantics; select six views; fresh timed A and one fixed-frame B request |
| high-01 | Curved-shape candidate; not automatically rubric-high | Entrance-side upholstered guest chair | Office48; `furniture/chair-guest-1` | Completed original A plus SAM seeds 42/43/44; frozen alignment/evaluation | Retain all results and limitations; use seed 42 for primary table; audit whether source-only rubric supports high rather than intermediate complexity |
| high-02 | High candidate, curved body and multi-part base | Swivel/operator chair behind the desk | Office48; `furniture/chair-operator` | Source/room/camera and original procedural target exist | Confirm target identity, base/arm/back visibility, static pose and enough distinct views; six masks; fresh timed A and one B request |
| high-03 | High candidate, ring, multiple arms/fixtures and thin structure | Ring chandelier above the desk | Office48; `lighting/chandelier` | Source/room/camera, authored target and prior landmark notes exist; source 78/146 are references, not frozen choices | Verify at least six usable distinct frames and sufficient angle changes; thin parts cannot be mostly clipped or unannotatable; fixed ceiling attachment; fresh timed A and one B request |

The intended final count is three low and three high objects. The group labels
above are provisional physical-structure judgments, not labels inferred from
which route won. The known Office48 guest-chair win does not establish a high
complexity score. Under the draft additive rubric, a curved chair with ordinary
connections may be intermediate; the trestle desk may also be borderline. Do
not change thresholds to force known outcomes into the desired groups. Review
source-only assignments before freezing new inputs. If the existing chair is
not rubric-high, retain it as a historical curved-shape reference and explicitly
revise the binary-group enrollment or obtain a replacement; do not claim that
three valid high-complexity cases have already been established.

## 2. Evidence locations and source-only intake

Office48 video, common room and camera remain:

- `data/local/office48/source.mp4`
- `outputs/office48-baseline-001/blender/furnished-v006/room.blend`
- `outputs/office48-baseline-001/inputs/camera-v001/camera.npz`
- Historical source observations: [baseline authoring record](../office48-baseline-001/BUILDING.md).
- Existing paired quality report: [A/B results](../../outputs/office48-sam3d-ab/a-run-001/README.md).

Monitor inputs are local, not guaranteed to be included in Git. Historical
metadata labels source RGB indices 1410/1440 as native clip frames 60/90;
never pass source indices directly as clip frame numbers without verifying the
actual decoder/clip. Only two input frames currently establish that pilot's
input availability, not a complete six-view evaluation case. Neither this
parent checkout's local dataset list nor the inspected input folders establish
that a matching TUM room/camera setup is ready. That is an intake dependency,
not a reason to generate first and solve evaluation later. Prior monitor
outputs have existed: report this context rather than claiming a blinded sample.

The shortlist was informed by source RGB/metadata and existing build records.
Baseline isolated renders confirm identity/resources only; they must not be used
as the reference for deciding real-object structural complexity. Review the
source video for the desk, operator chair and chandelier before final grouping.
For every new object keep one generation, two alignment and three evaluation
frames, distinct per object; assess clipping, visible area and annotation trust.
Uniform-color/low-pattern texture and material limitations remain controls.

## 3. Backups and exclusion reasons

- **Office48 ladder shelf, `furniture/shelf`:** strongest same-scene backup for
  the chandelier if ceiling framing or tiny support masks are unusable. It has
  repeated openings and thin supports, but source-only scoring may classify it
  as intermediate rather than high. Freeze a replacement before new generation.
- **TUM rear wooden chair, `rear-wooden-chair`:** existing RGB/masks at source
  1350/1530 are useful intake material, but do not assume it is structurally high.
  It may be a moderate curved shell with simple legs; matching A room/cameras
  and enough views also need verification.
- **Office48 entry wall cabinet, `furniture/entry-wall-cabinet`:** not a first
  choice for the low-texture control. Source image and build code show a mirror,
  introducing reflection/material difficulty despite a simple box outline.
- **TUM divider/bin-end pilot:** not a first choice because the historical ID
  describes a divider surface and wooden end region beside a bin, rather than
  an already unambiguous complete independent object. Identity and attachment
  boundaries would need resolution before scoring it as a target.
- **Second identical Office48 guest chair:** useful operational check, but does
  not add an independent structural design to the completed guest-chair case.

Do not choose or replace a backup after viewing its newly generated quality.
Five of the six proposed targets are Office48 and object category is not
balanced across strata. Even with the TUM monitor, this is an exploratory
heterogeneous case series. It cannot isolate complexity from category/source
or generalize across scenes. A stronger balanced replication remains future work.

## 4. Reuse and the revised budget

Keep the old original A assets/scenes, all six B assets, all masks, placements,
score files, failed/debug attempts and the original three-seed results unchanged.
For a new one-seed comparison, take the **already completed seed 42** for each
old target. It is the predetermined seed for all six objects, not an evaluation-
best seed; do not replace the cabinet's seed-42 result with a better old seed.
Seeds 43/44 remain a separate within-object robustness appendix, not extra
physical objects or independent runs.

Primary six-object quality table: two historical targets plus four additional
physical targets. New SAM requirement is **four seed-42 requests**, not six or
12. New source masks: 4 x 6 = 24. New A/B final candidates: 4 x 2 = 8, with
24 new evaluation RGB/mask pairs. Existing seed-42 A/B views supply the other
12 pairs in the six-object primary table (36 pairs total). Shared RGB frames
need not be duplicated, but object-specific masks remain separate.

The original Office48 objects were observed before the structural hypothesis
and new grouping. Label them historical/development evidence and show the four
additional cases separately. A six-row table does not turn all six into a
prospective or unseen test set. No new structural-group assignment can erase
this history. One B seed per target gives no new seed-variance estimate.

## 5. H1 and H3 have different available evidence

**H1 quality:** retain all six targets' paired scores, using consistent single-
seed reporting. Show existing two versus additional four separately, plus any
rubric-borderline classifications. Binary-group interaction is exploratory and
must disclose category/source and historical-case confounding.

**H3 efficiency:** original A authoring time for the two completed targets was
not measured. Their alignment time is not total reconstruction cost, and the
old B inference runs cannot supply missing A costs. Mark those two H3 entries
`not_measured`, never zero. Initially test timed quality/cost on the **four new
objects**, proposed two per group. If a row fails enrollment, revise counts.
The original H3 three-per-group plan is not fully satisfied by reusing old scores.

For the new four-request B batch, account for startup across **four attempted
requests**, not the six historical-plus-new physical targets. Do not combine
historical and new batch amortization denominators. Record native asset time,
placement/validation, agent/human time, failures and named hardware. Reuse the
same quality gate/cost-win rules for completed newly timed pairs.

If H3 must cover all six later, run fresh, fully timed A authoring for the two
old targets and pair its new final quality with an explicitly matched cost
protocol. That produces supplementary new A candidates; it does not reconstruct
the missing cost of the old A assets. Do not overwrite historical quality or
claim those old instances are newly unseen.

## 6. Next action before execution

Perform source-only intake on these four candidates: desk, far black monitor,
operator chair and chandelier. Confirm TUM room/camera access first; inspect
Office48 source view coverage and the complexity rubric. Fill and freeze the
actual target/frame/mask manifest, including any rejected candidate. Only then
extend the Office48-specific code to this multi-case list and run new assets.
No new inference or A authoring has started as part of preparing this shortlist.
