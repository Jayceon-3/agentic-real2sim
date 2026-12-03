# Operator-chair cost supplement: B execution guide

Prepared December 1, 2026. One new physical realization of the known Office48
operator-chair task; this is a targeted cost supplement, not a new unseen object.
No generation or paid CLI task was run while preparing this guide/package.

## Fixed scope

- Target: `operator-chair`, scene ID `furniture/chair-operator`.
- Same original generation RGB/mask, source frame 225; seed 42; one SAM request.
- Original input freeze: `f2b4f75503edf67ac9b5a05a932d60417f6061931a494dd0fb5b646d9a33a771`.
- One fresh GPU process/session. With one request this is a cold-start observation;
  runtime/model initialization is charged in full, with denominator N=1.
- No desk/chandelier generation, alternate seeds, source edits or quality retries.
- Generation/agent phase costs are separate from later room import/alignment.
  A and B will use the same permitted generation packet and review rules.

Keep B dispatch-agent usage, GPU tool runtime and later native-review usage as
separate components. The dispatch receipt is not complete B asset cost. SAM's
fixed inference launcher has no LLM call, but that does not make dispatch/review
tokens zero. The CLI adapter reports main-task usage, not hidden automatic-review
or other-process usage. Do not infer monetary savings from token totals.

## 1. Prepare the one-request package locally

The prepared package is `outputs/operator-chair-cost/b-inputs-001.tar.gz`, with
an adjacent `.sha256`. No Git push is required: code snapshots are inside it.
The existing cluster environment and `scripts/sam3d_objects/env.sh` are reused.

To rebuild deliberately, use a new bundle name, never overwrite the prepared one:

```bash
python3 experiments/sam3d-structure-complexity/pack_b.py \
  --preparation outputs/sam3d-structure-complexity/preparation-001 \
  --cases operator-chair \
  --out outputs/operator-chair-cost/b-inputs-002
```

The full source-freeze JSON remains intact for provenance. Only operator-chair
generation pixels and one request are copied. Verification must say **1 request**.

## 2. Measure the actual B dispatch task locally

Use a fresh Codex CLI invocation, not this long conversation or a resumed session.
The pinned model/reasoning setting below matches the inspected local configuration;
retain the same settings for A. The task inspects the source/mask and metadata,
then returns the actual dispatch decision. It does not generate geometry locally.
This is a measured task phase, not a throwaway token smoke test.

Run in a local terminal from the repository root:

```bash
export OCOST="$PWD/outputs/operator-chair-cost"
export OPACKET="$OCOST/b-inputs-001"

python3 "$OPACKET/code/run_b.py" --bundle "$OPACKET" --verify-only

python3 "$OPACKET/code/codex_usage.py" capture \
  --out "$OCOST/B-dispatch-001" \
  --phase B-operator-chair-dispatch \
  --prompt "$OPACKET/prompts/B-dispatch.md" \
  --fresh-session --timeout-seconds 300 -- \
  codex exec --json --sandbox read-only --skip-git-repo-check \
  --model gpt-6.1-sol -c 'model_reasoning_effort="high"' \
  --cd "$OPACKET/operator-chair" \
  --image "$OPACKET/operator-chair/rgb.png" \
  --image "$OPACKET/operator-chair/mask.png" \
  --output-schema "$OPACKET/prompts/B-dispatch.schema.json" \
  --output-last-message "$OCOST/B-dispatch-001/decision.json" -

python3 - <<'PY'
import json, os
from pathlib import Path
root = Path(os.environ['OCOST']) / 'B-dispatch-001'
decision = json.loads((root / 'decision.json').read_text())
receipt = json.loads((root / 'usage-receipt.json').read_text())
assert receipt['status'] == 'completed' and receipt['usage'] is not None
assert decision['ready'] is True
assert decision['object_id'] == 'furniture/chair-operator'
assert decision['source_frame'] == 225 and decision['seed'] == 42
print('Dispatch wall seconds:', receipt['wall_seconds'])
print('Dispatch task tokens:', receipt['usage']['tokens'])
print('Scope: dispatch only; GPU runtime and native review are separate.')
PY
```

If the decision is not ready or usage is unavailable, inspect the preserved
`decision.json`, `usage-receipt.json` and `stderr.log` before GPU submission.
Do not silently rerun until a favorable decision appears. If authentication,
model availability or CLI support fails, preserve the attempt; a corrected run
uses a new directory. No API keys are printed or supplied in these commands.

The adapter preserves `events.jsonl`, stderr, exact prompt, command, client wall
time and task-level usage. It accepts exactly one terminal `turn.completed`
summary from a fresh invocation. It does not add cached/reasoning subsets again,
sum cumulative turns, or pretend the task summary represents one API call.
API-call count is explicitly unknown. Task usage remains a separate receipt,
not a fabricated per-call entry in `costs.py`.

## 3. Upload the immutable GPU input package

From the local repository root:

```bash
scp \
  outputs/operator-chair-cost/b-inputs-001.tar.gz \
  outputs/operator-chair-cost/b-inputs-001.tar.gz.sha256 \
  dingxuan@greatlakes.arc-ts.umich.edu:/gpfs/accounts/eecs442f26_class_root/eecs442f26_class/dingxuan/real2sim/agentic-real2sim/
```

Keep `B-dispatch-001/` locally. The cluster inference process does not need Codex,
an LLM API client or the CLI login; only the existing SAM environment is used.

## 4. Verify and submit on Great Lakes

In a Great Lakes Bash shell:

```bash
cd "$HOME/eecs442_scratch/real2sim/agentic-real2sim"
source scripts/sam3d_objects/paths.sh
export OCOST="$SAM3D_PROJECT_ROOT/outputs/operator-chair-cost"
export STRUCT_B_BUNDLE="$OCOST/b-inputs-001"
export STRUCT_B_OUT="$OCOST/B-generation-001"

(
  set -e
  sha256sum -c b-inputs-001.tar.gz.sha256
  mkdir -p "$OCOST"
  test ! -e "$STRUCT_B_BUNDLE"
  test ! -e "$STRUCT_B_OUT"
  tar -xzf b-inputs-001.tar.gz -C "$OCOST"
  test -x "$SAM3D_ENV/bin/python"
  test -f "$MODEL_CONFIG"
  "$SAM3D_ENV/bin/python" "$STRUCT_B_BUNDLE/code/run_b.py" \
    --bundle "$STRUCT_B_BUNDLE" --verify-only
  "$SAM3D_ENV/bin/python" "$STRUCT_B_BUNDLE/code/costs.py" init \
    --ledger "$OCOST/ledger" --cases operator-chair \
    --metadata "$STRUCT_B_BUNDLE/manifest.json"
)
```

Expected: `B_BUNDLE_VERIFIED 1 request(s); seed 42; no model or CUDA loaded`.
If already extracted, verify it directly rather than extracting again. If any
command fails, stop and resolve it before running the submission block.

```bash
(
  set -e
  test -f "$OCOST/ledger/events.jsonl"
  test ! -e "$STRUCT_B_OUT"
  test ! -e "$OCOST/job-id.txt"
  OCOST_JOB_ID=$(sbatch --parsable \
    --job-name=operator-chair-cost-b --time=02:00:00 \
    --output="$OCOST/slurm-B-%j.out" \
    "$STRUCT_B_BUNDLE/code/run_b.sbatch" \
    --out "$STRUCT_B_OUT" --cost-ledger "$OCOST/ledger")
  OCOST_JOB_ID=${OCOST_JOB_ID%%;*}
  printf '%s\n' "$OCOST_JOB_ID" > "$OCOST/job-id.txt"
  printf 'Submitted job %s\n' "$OCOST_JOB_ID"
)
```

The launcher reuses the existing A40/Python/CUDA environment and requests one
GPU, four CPU cores and 32 GB memory. The two-hour value is a scheduler ceiling,
not a predicted duration or a forced amount of work. The only request is the
operator chair. `reused=false` is expected: the session is new and contains no
earlier request to reuse. Record initialization instead of disguising it as warm.

Monitor:

```bash
squeue -u "$USER"
tail -f "$OCOST/slurm-B-$(cat "$OCOST/job-id.txt").out"
```

Stopping `tail` does not cancel the job. Do not launch a second copy or overwrite
an output directory. Failed attempts and their costs must be retained.

## 5. Check completion, package and download

After the job has exited:

```bash
"$SAM3D_ENV/bin/python" - <<'PY'
import json, os
from pathlib import Path
root = Path(os.environ['OCOST']) / 'B-generation-001'
batch = json.loads((root / 'batch.json').read_text())
assert batch['status'] == 'completed'
assert batch['planned_attempts'] == 1 and len(batch['requests']) == 1
row = batch['requests'][0]
assert row['case'] == 'operator-chair' and row['seed'] == 42
assert row['status'] == 'completed' and row['reused'] is False
assert (root / 'operator-chair/object.glb').is_file()
assert not (root / 'desk').exists() and not (root / 'chandelier').exists()
assert not (root / 'cost-import-error.txt').exists()
print('B generation completed. Batch seconds:', batch['total_wall_seconds'])
print('Stage seconds:', row['timings_seconds'])
print('Native review, final asset-cost closure and quality remain pending.')
PY
```

If the check fails, keep/download the failed directory and logs for diagnosis;
do not issue a quality-based retry. On successful completion, package the return:

```bash
(
  set -e
  test ! -e "$OCOST/B-return-001.tar.gz"
  OCOST_JOB_ID=$(cat "$OCOST/job-id.txt")
  tar -czf "$OCOST/B-return-001.tar.gz" -C "$OCOST" \
    B-generation-001 ledger job-id.txt "slurm-B-$OCOST_JOB_ID.out"
  cd "$OCOST"
  sha256sum B-return-001.tar.gz > B-return-001.tar.gz.sha256
)
```

From a local terminal in the repository root:

```bash
scp \
  dingxuan@greatlakes.arc-ts.umich.edu:/gpfs/accounts/eecs442f26_class_root/eecs442f26_class/dingxuan/real2sim/agentic-real2sim/outputs/operator-chair-cost/B-return-001.tar.gz \
  dingxuan@greatlakes.arc-ts.umich.edu:/gpfs/accounts/eecs442f26_class_root/eecs442f26_class/dingxuan/real2sim/agentic-real2sim/outputs/operator-chair-cost/B-return-001.tar.gz.sha256 \
  outputs/operator-chair-cost/

(
  set -e
  cd outputs/operator-chair-cost
  sha256sum -c B-return-001.tar.gz.sha256
  test ! -e B-generation-001
  test ! -e ledger
  tar -xzf B-return-001.tar.gz
)
```

Retain the local CLI receipt alongside the returned GPU artifacts. Next perform
standalone native/export checks and a separately metered review before B asset
freeze. Only then import/align and evaluate the new asset with the matched A.
Do not copy the old B quality score onto this new asset merely because the seed
and source input match. The runtime ledger intentionally has no fabricated
complete asset/post clocks, no guessed agent tokens and no cost-win conclusion.

## 6. Local native inspection, metered review and freeze

The returned first supplement completed generation, but its CLI dispatch decision
was `ready=false` because a read-only shell could not set up a heredoc. Preserve
that attempt and its token usage. Deterministic input validation can be performed
without rewriting the original decision. The following native review explicitly
uses no shell/tool calls and does not request a replacement generation.

From the local repository root:

```bash
export OCOST="$PWD/outputs/operator-chair-cost"
export OPACKET="$OCOST/b-inputs-001"
export COST_CODEX_BIN=$(python3 -c 'import json,os; from pathlib import Path; print(json.loads((Path(os.environ["OCOST"])/"B-dispatch-002/usage-receipt.json").read_text())["command"][0])')

python3 experiments/sam3d-structure-complexity/cost_native.py prepare \
  --root "$OCOST" \
  --blender "/mnt/e/Blender Foundation/Blender 5.2/blender.exe"

python3 "$OPACKET/code/codex_usage.py" capture \
  --out "$OCOST/B-review-001" --phase B-operator-chair-native-review \
  --prompt "$OCOST/B-native-001/review-prompt.md" \
  --fresh-session --timeout-seconds 300 -- \
  "$COST_CODEX_BIN" exec --json --sandbox read-only --skip-git-repo-check \
  --model gpt-6.1-sol -c 'model_reasoning_effort="high"' \
  --cd "$OCOST/B-native-001" \
  --image "$OCOST/B-native-001/native-contact.png" \
  --output-schema "$OCOST/B-native-001/review-schema.json" \
  --output-last-message "$OCOST/B-review-001/decision.json" -

python3 experiments/sam3d-structure-complexity/cost_native.py freeze \
  --root "$OCOST"
```

Run each command only after the previous one succeeds. New output directories
are exclusive; preserve a failed native/tool/review attempt rather than rerunning
into it. The freeze refuses source/inspection changes, absent usage, wrong review
images, identity mismatch or a reported major visible defect. It retains the
dispatch-gate deviation. The native view uses Workbench material colors; it is
not an appearance benchmark, source-camera IoU test or physical certification.

Successful closeout creates `B-native-assets-freeze.json`. Keep the original
GLB, `B-native-001/tool-receipt.json`, both successful/failed dispatch directories
and `B-review-001/usage-receipt.json`. This closes the B native-asset stage with
component-level measurements. A still needs its own new measured authoring and
native review; both new assets then need matched placement/evaluation before
any quality-qualified A/B cost conclusion.

After the B native freeze, follow the
[fresh procedural A cost guide](OPERATOR_CHAIR_COST_A.md) to author a new target
under the same generation evidence and CLI model/reasoning configuration.
