# Pending SAM 3D commit plan

Prepared November 29, 2026. No staging, commits or push were performed while
preparing this plan. The current branch is `main`, tracking `origin/main`.
The index was empty at inspection. Use the seven groups below in order: later
shared/evaluation code imports the earlier Office48 helpers and metric scorer.

## Included changes

1. Matched fixed-original Office48 A workflow, freeze checks and run accounting.
2. Boundary IoU/precision/recall secondary scorer and regression checks.
3. New three-object shared inputs, resident B launcher/bundle and historical
   preparation source snapshots.
4. Fresh standalone procedural A builders, native validation and asset freeze.
5. Matched A/B placement, import/render controls and scene freeze.
6. Fixed-view A/B evaluation, scoring, visualizations and engineering gate.
7. Measured progress/planning and compact old/new result archives.

The two relevant CPU suites pass: 19 Office48 tests and 17 three-object tests.
Compact archives preserve copied evidence byte-for-byte with original-path/SHA
manifests. Full source assets, RGB/masks, native scenes and logs remain separate.

## Excluded local changes and artifacts

- `third_party/aha-3d/examples/office48/whitebox.blend` is modified locally.
  The submodule commit pointer is unchanged; this plan does not stage the binary
  or alter that existing local edit. It may remain dirty after these commits.
- `scripts/sam3d_objects/infer.py` currently has no uncommitted diff.
- `outputs/`, source video, weights, native/GLB rooms, input bundles, machine
  configuration, compiled `.so` and Python caches remain ignored/uncommitted.
- Compact original A and new evaluation evidence are intentionally included
  under `experiments/.../results/`; this is not a full runtime-data distribution.

## Commands

Run from the repository root. Each group stages only the listed paths, checks
whitespace and shows the staged summary before committing. Inspect the group
before its `git commit` if desired. Do not substitute `git add .` or `git add -A`.
The shared README updates are in the last group because they describe both code
and measured results; temporary forward documentation links across this series
are intentional. No index reset or unrelated file restoration is required.


### Commit 1

`feat(office48): add matched fixed-original A baseline`

```bash
git add -- \
  experiments/office48-sam3d-ab/a.py \
  experiments/office48-sam3d-ab/a_common.py \
  experiments/office48-sam3d-ab/a_align.py \
  experiments/office48-sam3d-ab/a_blender.py \
  experiments/office48-sam3d-ab/A_WORKFLOW.md \
  experiments/office48-sam3d-ab/run.py \
  experiments/office48-sam3d-ab/scene.py \
  experiments/office48-sam3d-ab/tests/test_a.py
git diff --cached --check
git diff --cached --stat
git commit -m "feat(office48): add matched fixed-original A baseline"
```


### Commit 2

`feat(metrics): add boundary IoU and precision recall analysis`

```bash
git add -- \
  experiments/office48-sam3d-ab/supplement.py \
  experiments/office48-sam3d-ab/SECONDARY_METRICS.md \
  experiments/office48-sam3d-ab/tests/test_supplement.py
git diff --cached --check
git diff --cached --stat
git commit -m "feat(metrics): add boundary IoU and precision recall analysis"
```


### Commit 3

`feat(experiments): add frozen inputs and resident three-object SAM batch`

```bash
git add -- \
  experiments/sam3d-structure-complexity/prepare_common.py \
  experiments/sam3d-structure-complexity/pack_b.py \
  experiments/sam3d-structure-complexity/run_b.py \
  experiments/sam3d-structure-complexity/run_b.sbatch \
  experiments/sam3d-structure-complexity/tests/test_prepare.py \
  experiments/sam3d-structure-complexity/tests/test_run_b.py \
  experiments/sam3d-structure-complexity/PREPARATION.md \
  experiments/sam3d-structure-complexity/B_RUN.md \
  experiments/sam3d-structure-complexity/OBJECT_SHORTLIST.md \
  experiments/sam3d-structure-complexity/reproduction/preparation-001
git diff --cached --check
git diff --cached --stat
git commit -m "feat(experiments): add frozen inputs and resident three-object SAM batch"
```


### Commit 4

`feat(experiments): author and validate standalone procedural A assets`

```bash
git add -- \
  experiments/sam3d-structure-complexity/author_asset_common.py \
  experiments/sam3d-structure-complexity/author_desk.py \
  experiments/sam3d-structure-complexity/author_operator_chair.py \
  experiments/sam3d-structure-complexity/author_chandelier.py \
  experiments/sam3d-structure-complexity/validate_a_assets.py \
  experiments/sam3d-structure-complexity/freeze_a_assets.py \
  experiments/sam3d-structure-complexity/A_ASSETS.md
git diff --cached --check
git diff --cached --stat
git commit -m "feat(experiments): author and validate standalone procedural A assets"
```


### Commit 5

`feat(experiments): align frozen A and B assets with matched placement`

```bash
git add -- \
  experiments/sam3d-structure-complexity/post_common.py \
  experiments/sam3d-structure-complexity/post_align.py \
  experiments/sam3d-structure-complexity/post_blender.py \
  experiments/sam3d-structure-complexity/post_report.py \
  experiments/sam3d-structure-complexity/tests/test_post_align.py \
  experiments/sam3d-structure-complexity/tests/test_post_native_a.py \
  experiments/sam3d-structure-complexity/POST_ASSET.md \
  experiments/sam3d-structure-complexity/A_ALIGNMENT.md
git diff --cached --check
git diff --cached --stat
git commit -m "feat(experiments): align frozen A and B assets with matched placement"
```


### Commit 6

`feat(experiments): evaluate preregistered A and B views and report metrics`

```bash
git add -- \
  experiments/sam3d-structure-complexity/evaluate.py \
  experiments/sam3d-structure-complexity/evaluate_blender.py \
  experiments/sam3d-structure-complexity/evaluation_report.py \
  experiments/sam3d-structure-complexity/tests/test_evaluate.py \
  experiments/sam3d-structure-complexity/EVALUATION.md
git diff --cached --check
git diff --cached --stat
git commit -m "feat(experiments): evaluate preregistered A and B views and report metrics"
```


### Commit 7

`docs(experiments): archive SAM3D comparisons and research progress`

```bash
git add -- \
  docs/SAM3D_OBJECTS_PROGRESS.md \
  docs/SAM3D_NEXT_EXPERIMENTS.md \
  docs/SAM3D_COMMIT_PLAN.md \
  experiments/office48-sam3d-ab/README.md \
  experiments/sam3d-structure-complexity/README.md \
  experiments/office48-sam3d-ab/results/a-run-001 \
  experiments/sam3d-structure-complexity/results/evaluation-001
git diff --cached --check
git diff --cached --stat
git commit -m "docs(experiments): archive SAM3D comparisons and research progress"
```


## Final check and user-controlled push

```bash
git status --short
git log -7 --oneline
git push
```

`git push` uses the current branch's configured upstream. This plan does not
create branches, fetch, rebase, amend or force-push. Remaining submodule dirtiness
is expected if the unrelated `whitebox.blend` edit is retained. Large experiment
artifacts still need separate transfer after the code/results push.
