# Static A/B protocol compatibility audit

Audited December 1, 2026. This document compares the actual frozen experiments
behind the two chair improvements. It changes no historical inputs, scenes,
placements, masks, scores or run metadata. The user selected `fresh-procedural`
as the prospective main mode on December 1; see the
[adopted main protocol](STATIC_AB_MAIN_PROTOCOL.md). This does not reinterpret
completed assets as independent, fully metered new trials.

## 1. Same pipeline structure, different experimental conditions

The two studies share input review, native asset inspection, paired whole-object
alignment, scene review/freeze and visible-mask evaluation. Both matched A/B
within their respective experiment. The IoU definition and production renderer
are the same; the quoted gains do not use different metric units.

| Item | Cabinet / guest-chair study | Desk / operator-chair / chandelier study |
| --- | --- | --- |
| A asset origin | Existing procedural target in the previously authored full Office48 room | Newly written standalone procedural target |
| A authoring evidence | Earlier whole-room reference workflow; not restricted to the later single generation packet | Current per-target reads use generation RGB/mask and shared priors; parent already saw B/development evidence |
| A tool scope | Original room task allowed asset search; the selected targets were code-authored | Explicitly excludes catalog targets, historical target code/meshes and image-to-3D tools |
| A authoring budget/cost | Original production cost unavailable | 20-minute asset cap; partial dispatch-to-review clocks, incomplete API/setup/token/full-workflow cost |
| B assets per object | Seeds 42, 43 and 44 | Seed 42 only |
| Quoted B endpoint | Mean of three per-seed, three-view means | One seed's three-view mean |
| View roles | Same 1 generation / 2 alignment / 3 evaluation role pattern, with target-specific indices | Same role pattern, with different target-specific indices |
| Mask preparation | Reviewed SAM3 candidates for the original targets | Source-only manually specified/refined masks; frozen ignore regions on early operator-chair views |
| Global search | DE seed 442, population factor 7, max 24 iterations, plus a 150-second callback | DE seed 442, population factor 7, max 24 iterations, no 150-second callback |
| Refinement | 640 px Powell, at most 220 evaluations | Same |
| Native normalization | Original-world target geometry normalized into a reviewed front/up convention | Frozen native asset already authored/exported in the reviewed convention |
| Support/facing | Floor anchors; source-reviewed per-object yaw | Floor anchors or chandelier ceiling anchor; source-reviewed per-object yaw |
| Rendering | Same Blender 5.2.1 / Cycles CUDA / 32 samples / native 1280 x 720 Object Index masks | Same |
| Main validity limit | Historical authoring/input exposure and missing production cost | Unblinded same-parent fresh A and incomplete production-cost coverage |

The cutoff is a recorded policy difference, not evidence that it caused the
quality differences. Available old B search summaries finish in roughly 26--56
seconds including refinement, so their 150-second global cutoff was not reached.
Both studies have a numerical-policy audit for their own A/B pairing; those
audits do not assert complete cross-study protocol identity.

Source records:
[historical A run contract](../experiments/office48-sam3d-ab/results/a-run-001/run.json),
[old matched-search guide](../experiments/office48-sam3d-ab/A_WORKFLOW.md),
[new A authoring contract](../experiments/sam3d-structure-complexity/results/evaluation-001/generation/A-authoring-run.json),
[new parity audit](../experiments/sam3d-structure-complexity/results/evaluation-001/identities/policy-equivalence-audit.json),
and [new evaluation contract](../experiments/sam3d-structure-complexity/results/evaluation-001/evaluation-inputs-freeze.json).

## 2. Distinguish the two quoted chair gains

The historical guest-chair result is:

`mean(B_seed42, B_seed43, B_seed44) - A_historical = 0.1813618152`.

The operator-chair result is:

`B_seed42 - A_fresh_unblinded = 0.0562289235`.

They can be displayed as two local observations with their condition labels.
They must not be called two identically controlled independent baseline trials
or pooled as a single uniform authoring/efficiency experiment.

### Existing single-seed reporting cross-check

The earlier shortlist already specified seed 42 for a one-seed comparison and
seeds 43/44 as a robustness appendix. Applying that reporting convention to the
existing saved scores requires no generation, alignment or rerendering:

| Object | A provenance | A mean IoU | B seed-42 mean IoU | B42 minus A |
| --- | --- | ---: | ---: | ---: |
| Floor cabinet | Historical | 0.257198 | 0.254622 | -0.002575 |
| Guest chair | Historical | 0.685508 | 0.878312 | +0.192804 |
| Desk | Fresh, unblinded | 0.497606 | 0.506274 | +0.008669 |
| Operator chair | Fresh, unblinded | 0.590724 | 0.646953 | +0.056229 |
| Chandelier | Fresh, unblinded | 0.251397 | 0.206036 | -0.045360 |

This table standardizes **seed aggregation only**. Its two A provenance strata
remain different. The historical +0.1814 result is still correct for its original
three-seed endpoint; +0.1928 is the guest-chair seed-42 endpoint. Do not replace
or relabel the frozen historical three-seed summary. The cabinet's tiny sign
change likewise comes from using a different reported seed statistic, not a new
asset or improved reconstruction.

Derivation: average the three IoUs for `cabinet-seed-42` / `chair-seed-42` in the
[old per-view CSV](../experiments/office48-sam3d-ab/results/agent-run-001/evaluation-per-view.csv),
subtract the corresponding fixed-A mean in the
[old summary](../experiments/office48-sam3d-ab/results/a-run-001/summary/summary.json),
and retain the three rows in the
[new comparison CSV](../experiments/sam3d-structure-complexity/results/evaluation-001/metrics/comparison.csv).
No statistical seed-variance estimate follows from the seed-42 table.

## 3. A unified run must choose one A definition

`STATIC_AB_PIPELINE.md` is the common stage guide. A run additionally needs a
single explicit baseline mode, recorded before asset production:

| Mode | A definition | Existing compatible A assets | What a five-object uniform comparison would still require |
| --- | --- | --- | --- |
| `historical-fixed` | Reuse the original target geometry in the frozen room | Old cabinet/guest chair | Extract original desk/operator-chair/chandelier rather than substitute their fresh A assets; match a single versioned placement policy for all pairs |
| `fresh-procedural` | Author afresh from the same generation evidence under a fixed tool/budget contract | New three-object assets, with their disclosed unblinded/cost limits | Fresh A for cabinet/guest chair; an actually independent/fully instrumented cohort requires new isolated authoring for all enrolled targets |
| `aha-standard` | Run the declared pinned AHa-3D authoring capabilities, including retrieval if available | Neither current set establishes this complete independent-agent condition | Freeze catalog/tool availability, prompts/model/settings, evidence and budgets; run the chosen full baseline consistently |

**Selected by the user on December 1: `fresh-procedural`.** Future primary cohorts
follow `static-fresh-procedural-ab-v1`, with same generation evidence, seed-42 B,
matched postprocessing and fixed evaluation. Historical fixed A remains separate
reference evidence. `aha-standard` is a possible later system-level study, not a
substitution within this selected condition. Selection defines the main design;
it does not launch new assets or erase old exposure/cost limits.

Do not silently call the restricted procedural baseline the full unrestricted
AHa-3D pipeline. Do not equate a new empty Blender process with a fresh/blinded
authoring-agent session. A new agent/session context and known model/prompt/tool
identity need their own records; missing data remain unknown.

### Fields required by the selected main mode

- One `protocol_id` and one `A_mode` per primary cohort; preserve legacy labels
  separately. Bind actual data/code/source identities and exposure/cost limits.
- One generation RGB/mask, two alignment views and three disjoint evaluation
  views per target; freeze before asset production. Same split/visibility rules
  do not mean every object must use the same frame numbers.
- B seed 42 for the one-seed primary endpoint; any 43/44 study is an explicitly
  declared robustness stratum, never a winner-selected replacement.
- Same declared evidence permissions, authoring tools/budgets and clock scope
  for all A tasks. A 20-minute cap does not reconstruct missing old costs.
- One shared placement loss, normalization/support rule, numerical budget and
  stopping policy for both routes and every included target. For new Office48
  continuation, the maintained `post_align.py` iteration-limited policy can be
  selected; it does not retroactively remove the old callback or alter its logs.
- Source-defined facing/support bounds: floor vs ceiling and different native
  yaw centers are legitimate object-specific priors, not arbitrary advantages.
- Same renderer/native raster/ignore policy and equal three-view aggregation;
  masks are shared within each pair. Keep all failures and secondary metrics.
- Native assets and scenes frozen before evaluation; later corrections are a
  separately labeled development study, not edits to these saved results.
- Report quality independently from full measured cost and physical validity.
  Same-scene views/seeds are not independent objects or agent repetitions.

Changing seed aggregation alone can be done from existing CSVs. Changing A origin
requires new A candidates; changing search policy requires a separate placement
run for affected pairs. Those are new versions, not clerical documentation fixes.
Already evaluated Office48 content remains historical/development evidence even
after a consistent rerun; standardization does not make its source views unseen.
