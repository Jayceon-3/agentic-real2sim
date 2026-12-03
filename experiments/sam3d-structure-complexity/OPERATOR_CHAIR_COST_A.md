# Operator-chair cost supplement: fresh procedural A

Prepared December 2, 2026. B has completed native review and is frozen locally.
This guide prepares/executes a new source-only A task; no historical target builder
or B mesh is supplied. Preparing this guide did not invoke a model or build A.

## Plan and endpoints

1. Prepare a fresh task directory with the exact B generation RGB/mask, metadata,
   numeric priors and a generic empty-scene Blender launcher.
2. Use a new CLI context with B's model/reasoning (`gpt-6.1-sol`, high) and a
   1200-second outer ceiling. Allow normal source-only drafting/inspection and
   technical correction; stop when ready rather than forcing the full budget.
3. Collect the selected editable `.blend`, evaluated GLB, builder and receipts.
4. Next run the same separate native inspection/review/freeze as B. Room
   alignment/evaluation follows both native freezes; no old quality score is reused.

The author task contains all its Blender tool calls: do not add their elapsed
durations again to CLI wall time. Keep all draft attempts. Native final review
is separate, like B. Raw reported CLI tokens are main-task usage, not a billing
statement or complete accounting of hidden reviewer processes. Failed B dispatch
costs and other technical failures remain in the supplement evidence.

## Local commands

From the local repository root, prepare the source-only packet:

```bash
export OCOST="$PWD/outputs/operator-chair-cost"
export COST_CODEX_BIN=$(python3 -c 'import json,os; from pathlib import Path; print(json.loads((Path(os.environ["OCOST"])/"B-review-001/usage-receipt.json").read_text())["command"][0])')

python3 experiments/sam3d-structure-complexity/cost_a.py prepare \
  --root "$OCOST" \
  --blender "/mnt/e/Blender Foundation/Blender 5.2/blender.exe"
```

Expected: `A_SOURCE_ONLY_TASK_READY`. This step copies only shared generation
inputs and generic infrastructure. The task's `AGENTS.md`/prompt prohibits old
target builders, B outputs, room/evaluation reads, catalog assets and image-to-3D
tools. This is declared evidence isolation with a fresh context, not an OS read
whitelist. Global/repository instructions may still be loaded by the CLI.

VS Code updates can remove the version-specific executable path recorded in B.
Check `test -x "$COST_CODEX_BIN"` before launching A. If absent, select an existing
packaged/new extension CLI and record its version; do not fall back silently to
the old global CLI. The December 2 A-author-001 attempt failed before process
launch for this reason. Keep that receipt, reuse the unchanged A-task-001 packet,
and use A-author-002 for the corrected task. Change both `--out` and
`--output-last-message` below to that new directory. No new authoring input
preparation is needed. Any client-version change from B remains a reported limit.

Run the measured authoring task:

```bash
python3 "$OCOST/b-inputs-001/code/codex_usage.py" capture \
  --out "$OCOST/A-author-001" \
  --phase A-operator-chair-procedural-authoring \
  --prompt "$OCOST/A-author-prompt.md" \
  --fresh-session --timeout-seconds 1200 -- \
  "$COST_CODEX_BIN" exec --json --sandbox workspace-write --skip-git-repo-check \
  --model gpt-6.1-sol -c 'model_reasoning_effort="high"' \
  --cd "$OCOST/A-task-001" \
  --image "$OCOST/A-task-001/rgb.png" \
  --image "$OCOST/A-task-001/mask.png" \
  --output-schema "$OCOST/A-author-schema.json" \
  --output-last-message "$OCOST/A-author-001/decision.json" -
```

Unlike B's fixed dispatch, A needs workspace-write to author and export geometry.
Permitted evidence remains the same. The generic launcher creates a separate
`builds/attempt-NNN` for each tool execution, saves its exact builder and log,
and caps an individual Blender invocation at 180 seconds. No target-building code
is provided. The CLI may be quiet while working; logs are under `A-author-001/`.

After capture completes successfully, inspect and collect:

```bash
cat "$OCOST/A-author-001/decision.json"
cat "$OCOST/A-author-001/usage-receipt.json"

python3 experiments/sam3d-structure-complexity/cost_a.py collect \
  --root "$OCOST"
```

Collection checks unchanged packet/helpers/prompt, completed usage, the time cap,
model/reasoning parity, a completed selected tool attempt and a nonempty GLB/
native file. It copies to a new `A-generation-001/`; it does not claim six-view
review, physical validity or quality eligibility. Expected: `A_GENERATION_COLLECTED`.
For the corrected A-author-002 attempt, add `--author-run A-author-002` to collect.

If a phase fails, times out, loses usage or reports failed, retain its directory
and logs. Do not rerun into the same path, silently drop tool failures, or overwrite
the old completed A/B studies. A subsequent technical correction needs an explicit
new attempt and retained earlier costs; do not repair from evaluation feedback.

## WSL launch recovery without repeating LLM authoring

The A-author-002 task wrote a builder but both Windows Blender launches failed
inside its CLI sandbox. If Blender runs from the ordinary terminal, use the
following explicit infrastructure continuation. It requires the builder to match
the failed task's saved snapshot byte-for-byte and retains the original failed
decision, CLI usage and draft logs. It does not invoke an LLM or change geometry.

```bash
python3 experiments/sam3d-structure-complexity/cost_a.py recover \
  --root "$OCOST" --author-run A-author-002 --recovery-run A-recovery-001

python3 experiments/sam3d-structure-complexity/cost_a.py collect \
  --root "$OCOST" --author-run A-author-002 --recovery-run A-recovery-001
```

Only collect after recovery succeeds. A new tool attempt is created under the
existing task's builds directory; nothing is overwritten. External tool time is
recorded separately and added once to the earlier authoring interval; old failed
tool calls are already inside that CLI interval. This is a disclosed technical
continuation, not a clean single-task success or a reconstructed continuous wall
interval. Native technical/visual review remains pending. If recovery fails,
retain its receipt and log rather than running it repeatedly under the same name.

### Subsequent support-guard failure

External attempt-003 reached Blender but measured min-Z about 0.02 instead of 0.
Do not repeat the unchanged recovery command. `cost_a_support.py prepare` creates
a small no-tools metered decision task from that technical failure. Capture it
as `A-support-review-001`, using the same model/reasoning and its prepared prompt/
schema, without source images (this is technical repair, not new authoring).
Then `cost_a_support.py build` applies only an approved rigid root translation
in a new builder snapshot. Original construction/export code and the original
guard remain; the original evaluated-bounds block is run again after translation.
The original build.py is not rewritten. This generic normalizer is supplied as
a disclosed corrective tool, not an unassisted first-pass A success.

```bash
python3 experiments/sam3d-structure-complexity/cost_a_support.py prepare --root "$OCOST"
# Capture the prepared A-support-task-001/prompt.md with codex_usage.py,
# writing A-support-review-001/decision.json under the supplied schema.
python3 experiments/sam3d-structure-complexity/cost_a_support.py build --root "$OCOST"
python3 experiments/sam3d-structure-complexity/cost_a.py collect \
  --root "$OCOST" --author-run A-author-002 --recovery-run A-support-recovery-001
```

The repair receipt sums the measured original CLI interval, failed external
recovery interval, repair-decision CLI interval and new build interval once each.
The failed tool calls inside the original CLI must not be added again. All raw
records, client/setup failures and protocol deviations remain available. This
is component-time accounting, not one continuous end-to-end latency interval.

## Matched native inspection and review after collection

Use `cost_native.py prepare --condition A --root "$OCOST" --blender BLENDER_PATH`
to apply B's unchanged six-view renderer, native import/reopen checks, crop rule
and review rubric. It writes `A-native-001/`. Capture its prepared prompt/schema
and single contact image using the same CLI model/reasoning, writing review
outputs to `A-review-001/`. Finally run
`cost_native.py freeze --condition A --root "$OCOST"`.
This freezes the collected A GLB/editable asset hashes and retains external
recovery/normalization metadata. Existing B files are not changed. No room import,
alignment or final-view scoring occurs during this native stage.
