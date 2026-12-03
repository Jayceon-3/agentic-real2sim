# SAM 3D next studies: quality replication and comparable-quality cost

Updated December 2, 2026. The user adopted the second baseline condition:
[fresh procedural A versus seed-42 SAM B](STATIC_AB_MAIN_PROTOCOL.md).
This remains the prospective cohort plan. A known-operator-chair supplement has
since completed quality evaluation and a retrospective asset-only cost audit:
recorded task tokens decrease 84.18%, while cold asset component time increases
72.89%. Complete workflow clocks/usage and independent new-object replication
remain unavailable. See the [completed supplement](OPERATOR_CHAIR_QUALITY_COST_RESULTS.md).
No new experiment or budget is launched by this documentation update.

## 1. Two claims, one paired cohort where feasible

| Track | Research claim to test | Required evidence | Insufficient evidence |
| --- | --- | --- | --- |
| Quality replication | SAM gives a repeatable visible-geometry improvement for a declared object family | Fresh paired A/B on preselected new physical designs, fixed inputs/budgets and final views; every outcome retained | Finding more favorable rendered examples after inspecting outputs |
| Cost at comparable quality | SAM reduces time and/or language-model token use while retaining the declared quality/validity | Full new route clocks/usage, cold/resident accounting, final quality gate and all failures | Timing only inference or Blender; treating missing A tokens as zero |

These tracks are not mutually exclusive. Instrument the routes first; each
subsequent new object can supply quality and cost evidence in one run. A large
unmetered quality cohort would need new timed trials to answer the cost question.

## 2. Quality: targeted selection with a testable boundary

Existing development evidence is encouraging for chairs: the historical guest
chair and new operator chair improve, under their different disclosed baseline
conditions. Desk is mixed; thin chandelier geometry is worse. These observations
motivate a focused chair-family study, not a general complexity claim.

Suggested first intake: three new chair designs, preferably across at least two
videos with usable existing rooms/cameras. Include two curved/upholstered or
irregular seat/back designs and one simpler or open-frame comparison. Freeze
source-defined selection criteria before any new A/B output. This size is a
small replication pilot, not a power calculation or completed low/high 3+3 study.

- Select by source shape, visibility, maskability, camera variation and data
  readiness. Category-focused selection is legitimate when the conclusion stays
  within that family; target-specific SAM output quality is not an intake criterion.
- Avoid duplicate instances of the same design as independent shape examples.
  Record exclusions and known prior exposure. Pair source visibility/target size
  and frame availability where possible; do not make all curved examples badly
  occluded and all controls clean.
- Keep other families as clearly declared boundary cases. Thin supports/open
  frameworks and continuous solid curves may behave differently despite similar
  total complexity scores; record these source features before outcomes.
- Run one fresh A and one B seed 42 for every enrolled target. Under this pilot,
  three eligible new objects mean three B calls, not a new authorized allocation.
  If seeds 43/44 are later studied, predeclare the whole robustness set rather
  than repeat only winners. Repeated seeds still are not independent objects.

Primary report: every per-object `Q_B-Q_A`, three fixed-view outcomes, Boundary
IoU/precision/recall, static issues and failed attempts. Describe family-specific
consistency and counterexamples; keep scenes as strata. A positive chair pilot
would support the sampled family, not prove unrestricted-AHa superiority or a
universal rule about complex objects. The original H1 interaction needs its own
balanced eligible low/high cohort before it can be estimated.

## 3. Cost: measure the complete route before extending the cohort

First implement and audit a small measurement rehearsal, not a favorable case
search. Verify that the chosen independent agent launcher exposes its configured
model/prompt/tool identity, call-level timing and actual provider usage. If usage
is absent, keep tokens unmeasured and use the observable time endpoint rather
than invent token counts. Rehearsal/debug objects are not new blind test targets.

The [cost collector and usage bridge](../scripts/sam3d_objects/COST_COLLECTION.md)
were implemented with CPU accounting tests and an optional terminal-batch hook
in `run_b.py`. The known-chair supplement now verifies five completed fresh CLI
task summaries, one cold SAM batch and final quality, with failures preserved.
Its retrospective component audit still lacks inclusive coordinator clocks,
complete supervisory usage and manual/transfer/setup coverage. Close those gaps
before treating a new cohort as a complete workflow-cost experiment.

Reuse the main protocol's 20-minute asset ceiling. Allow A normal source-only
inspection/correction within the cap; retain its actual stopping time. Do not
force a long A runtime to manufacture a speedup or restrict it to a deliberately
weak shape. B gets one predefined generation plus the same common review rules.

Capture at least:

| Phase | A | B |
| --- | --- | --- |
| Shared preparation | Same data/annotation/room setup, separately recorded | Same |
| Asset production | Source/prompt ingestion, reasoning/API wait, code, execution, review and corrections | Agent orchestration, model import/init, one inference/export, review and technical corrections |
| Common post-asset | Import, bounded alignment, checks, review and final freeze | Identical rules and accounting |
| Evaluation | Separate fixed-view rendering/scoring cost | Same |

Store complete wall intervals, API usage categories, tool calls, failures/retries,
manual minutes and named-device allocation/compute records. Do not add nested
phase clocks to an already inclusive total. Do not infer usage from generated
code length. SAM's neural forward pass uses no LLM API tokens itself, but its
agent orchestration/review can; B's whole route is not automatically token-free.

B must show both single-target cold cost and resident batch cost. Amortize
startup/restarts over actual attempted new requests, including failures. Never
divide by old objects or exclude startup while charging A its complete task.
Different A/B machines permit a named-deployment workflow conclusion, not an
algorithmic hardware-independent speedup.

Apply the existing final quality gate: no static errors/warnings in either
route and B within 0.02 of A on both mean Mask/Boundary IoU. Unknown volume/facing
coverage stays explicit. Report absolute quality even when both outputs are poor.
Retain all attempted pairs and failure reasons in the denominator.

Report time and tokens separately on every object. A quality-qualified time win
uses the existing `T_A/T_B >= 1.25` rule. Token savings use measured totals and
paired differences/ratios; no additional token cutoff has been selected. Reduced
tokens with slower wall time or greater GPU use is a tradeoff, not an overall
cost reduction. Missing complete costs mean the outcome is unmeasured, not a
failure counted as zero or a free baseline. Monetary savings need actual rates.

## 4. Recommended execution order

1. Adopt/version the main contract, prompt/evidence permissions, allowed generic
   helpers, model/settings, asset cap, metrics and cost scope. This document fixes
   the route; a cohort manifest fixes actual targets and allocation.
2. Verify isolated authoring contexts and timing/token collection on a rehearsal.
   The existing Office48 launcher is not yet a complete metered agent harness.
3. Select/freeze a small source-defined new cohort and common inputs. Confirm
   room/camera/native-raster support; another video may require an adapter before
   freeze. Do not regenerate known objects merely to relabel them as independent.
4. Run fresh A and resident B under the recorded order, then identical native
   freeze, alignment, inspection and scene freeze. Keep all attempts.
5. Evaluate fixed views once; report both quality and costs. Do not adjust poses,
   masks, candidate roster, thresholds or selected endpoints after seeing scores.
6. Decide whether to expand the declared family, study a failure mechanism or
   design a prospective verifier-based selector on new targets. The existing
   chair's slight alignment-IoU disadvantage despite test gain shows why a simple
   development-score selector is not already validated.

The next prospective step is complete coordinator/usage coverage, followed by
new quality replication with that instrumentation. The existing supplement can
already support its narrower recorded-token/cold-time tradeoff; a new cohort
must preserve unfavorable as well as favorable outcomes.

## 5. Permitted conclusions

- Quality only: in the declared family and budget, SAM improves fixed-view visible
  geometry over fresh procedural A; report the sampled objects and failures.
- Cost only, after the gate: SAM reduces measured time or tokens at comparable
  endpoint quality on the named deployment; report which resource and startup scope.
- Both: SAM supplies a useful quality/cost option within the procedural asset
  workflow on the tested family. This supports adding it as a tool, with verification.
- Mixed/neither: retain the outcome and refine the source-defined applicability
  hypothesis on development data before another prospective test. It is not a
  reason to keep generating until a positive subset appears.

Full AHa-3D versus AHa-3D-plus-SAM tool availability/routing is a later system
study with retrieval/tool policies controlled. The present main protocol does
not claim to have completed that broader comparison.
