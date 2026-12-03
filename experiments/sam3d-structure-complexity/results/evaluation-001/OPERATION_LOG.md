# Frozen A/B evaluation operation log

November 29, 2026 (America/New_York). Raw events use UTC. This task evaluates
existing frozen scenes only; no asset production or placement was repeated.

1. Claimed `evaluation-001`. Revalidated shared sources, native A, paired B,
   both candidate freezes, each scene/placement and alignment review evidence.
2. Wrote an immutable evaluation input contract before rendering: exact frames,
   A/B labels, B seed 42, metrics, aggregation, boundary band, unchanged renderer/
   scorer SHA256 and object-interleaved order. Source/evaluation frames are
   distinct from generation/alignment frames.
3. Ran seventeen CPU tests including wrong-frame/role, duplicate/leaked-view,
   post-freeze scene mutation and undefined metric guards; all passed.
4. Ran one background Blender GPU process sequentially: A/B desk, A/B operator
   chair, A/B chandelier. All six tasks and eighteen RGB/mask views completed.
   Settings match the alignment/paired baseline renderer. Source-camera checks
   and input hashes are recorded in each render receipt. No saved scene changed.
5. Scored every native full-frame mask using unchanged existing Mask/Boundary
   IoU, precision and recall implementation, with the original chair ignore
   region. All eighteen primary-IoU direct cross-checks pass. Preserved per-view
   counts, every per-asset three-view mean and B-minus-A comparisons.
6. Created PNG/SVG/PDF scientific plots and nine paired full/focus source/A/B
   comparison rows. Inspected all nine actual RGB/overlay/focus comparisons.
7. Applied the pre-existing study's 0.02 engineering quality gate. Preserved a
   protocol snapshot before result-document updates. Only the operator-chair
   pair passes the stated quality/static gate; full matched cost remains missing.
   This post-scoring implementation does not change margins or select new outputs.
8. Recorded mixed outcomes and their limits. Preserved all static placement,
   source-mask/calibration, unblinded-authoring, seed/group and cost limitations.
9. Verified both candidate freezes, native/source resources and all output
   identities again; saved result/code/review inventories and completion receipts.
   No quality-based rerender, asset repair, placement edit or annotation change.

## Actual entry points

```bash
python3 experiments/sam3d-structure-complexity/evaluate.py init \
  --run outputs/sam3d-structure-complexity/evaluation-001

'/mnt/e/Blender Foundation/Blender 5.2/blender.exe' --background \
  --python-exit-code 1 \
  --python "$(wslpath -w "$PWD/experiments/sam3d-structure-complexity/evaluate_blender.py")" \
  -- --run "$(wslpath -w "$PWD/outputs/sam3d-structure-complexity/evaluation-001")"

python3 experiments/sam3d-structure-complexity/evaluate.py score \
  --run outputs/sam3d-structure-complexity/evaluation-001
python3 experiments/sam3d-structure-complexity/evaluation_report.py \
  --run outputs/sam3d-structure-complexity/evaluation-001
python3 experiments/sam3d-structure-complexity/evaluation_report.py \
  --run outputs/sam3d-structure-complexity/evaluation-001 --quality-gate-only
```

Logs and observed exit statuses are under `logs/`; code snapshots are under
`source/`. Renderer internal batch time is 168.58 s, excluding interpreter/input
preflight and agent/scoring/review time. It is evaluation-only machine time,
not generation performance or complete H3 workflow cost. All writers exited.
Completion denotes a preserved visible-projection comparison, not room acceptance.
