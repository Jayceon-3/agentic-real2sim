# Generate the three prepared B assets on Great Lakes

For the December 1 single-operator-chair cost supplement, use
[OPERATOR_CHAIR_COST_B.md](OPERATOR_CHAIR_COST_B.md). It runs only one request and
preserves a measured Codex dispatch phase separately from cold SAM runtime.

Scope: desk, operator chair and chandelier, one seed (42) each. A is not run.
The monitor is deferred. The desk is rubric-borderline and is not a low-group
H1 target; this can still be an explicitly exploratory asset-generation batch.
Source-mask/thin/emissive/view limitations remain in the preparation record.

December 1 instrumentation: newly packed bundles also include `code/costs.py`.
The runner accepts optional `--cost-ledger /absolute/path/to/existing-ledger` to
import terminal runtime receipts, including failures. See the
[cost collection guide](../../scripts/sam3d_objects/COST_COLLECTION.md) for
prospective asset/post clocks and actual LLM usage. This flag alone does not
measure full B workflow cost; do not rerun the completed pilot for bookkeeping.

## 1. Portable package

The prepared upload files are local:

- `outputs/sam3d-structure-complexity/b-inputs-001.tar.gz`
- `outputs/sam3d-structure-complexity/b-inputs-001.tar.gz.sha256`

The archive contains only three generation RGB/mask packets, provenance/numeric
priors, a source-freeze receipt and code snapshots. No evaluation annotations,
weights or new generated assets are included. The archive includes the new
runner and current inference wrapper, so these files do not require a separate
Git push/pull to run. Existing repository `scripts/sam3d_objects/env.sh`, paths,
upstream source, model weights and Python/CUDA environment must already exist
on the cluster as in the previous B run.

To rebuild after a deliberate source/code change, use a new bundle name:

```bash
python3 experiments/sam3d-structure-complexity/pack_b.py \
  --preparation outputs/sam3d-structure-complexity/preparation-001 \
  --out outputs/sam3d-structure-complexity/b-inputs-002
```

Do not overwrite input bundles, raw frozen evidence or existing generation runs.
The old Office48 two-target runner is not this three-target entry point.

## 2. Cluster input verification (no GPU/model load)

Upload the archive and adjacent SHA256 file to the cluster repository root using
your established file-transfer method. Then use a Bash shell in that root:

```bash
source scripts/sam3d_objects/paths.sh
export STRUCT_B_BASE="$SAM3D_PROJECT_ROOT/outputs/sam3d-structure-complexity"
export STRUCT_B_BUNDLE="$STRUCT_B_BASE/b-inputs-001"
export STRUCT_B_OUT="$STRUCT_B_BASE/B-generation-001"

(
  set -e
  sha256sum -c b-inputs-001.tar.gz.sha256
  mkdir -p "$STRUCT_B_BASE"
  test ! -e "$STRUCT_B_BUNDLE"
  tar -xzf b-inputs-001.tar.gz -C "$STRUCT_B_BASE"
  test -x "$SAM3D_ENV/bin/python"
  test -f "$MODEL_CONFIG"
  "$SAM3D_ENV/bin/python" "$STRUCT_B_BUNDLE/code/run_b.py" \
    --bundle "$STRUCT_B_BUNDLE" --verify-only
)
```

Expected: `B_BUNDLE_VERIFIED 3 request(s); seed 42; no model or CUDA loaded`.
If the archive was already extracted, verify the existing bundle directly;
do not extract over it. An input-preflight failure is not successful generation.
No missing environment variable should resolve to `/outputs`; sourcing paths
from the repository root establishes SAM3D_PROJECT_ROOT first.

## 3. Submit one job

After verification succeeds:

```bash
(
  set -e
  test ! -e "$STRUCT_B_OUT"
  sbatch "$STRUCT_B_BUNDLE/code/run_b.sbatch" --out "$STRUCT_B_OUT"
)
```

This uses the same recorded defaults as the earlier cluster route: one A40,
four CPU cores, 32 GB host memory and a seven-hour allocation. Override scheduler
account/partition/time options at submission if your allocation requires it.
Do not launch another SAM GPU job on the same allocated GPU. No independent
shell loop of three Python inference processes is used.

Monitor with `squeue -u "$USER"` and
`tail -f slurm-structure-sam3d-b-JOB_ID.out` (replace JOB_ID with the number
returned by sbatch). Stopping `tail` does not stop the job. First import/model
loading can take minutes; stage receipts are under each object's `report.json`
and `events.jsonl`. Follow job/log status rather than treating slow loading as
proof of a hang. No short internal inference deadline is imposed by this runner;
Slurm still applies its allocation limit.

The Slurm script activates the existing validated environment, then executes the
bundled runner once. `session = InferenceSession()` is constructed before the
loop; each request uses `run(..., session=session)`. After the first model load,
model instance identity and reuse reports are checked for the other two calls.

## 4. Successful outputs and validation

```text
B-generation-001/
  batch.json
  desk/object.glb
  desk/pose.json
  operator-chair/object.glb
  operator-chair/pose.json
  chandelier/object.glb
  chandelier/pose.json
```

Each case also preserves its native inputs, source metadata, artifact hashes,
wrapper/upstream snapshots, stage timing, GPU memory and failure evidence.
The batch retains input manifest, runner snapshot, session/model IDs and process
PID. To inspect completion after the job ends:

```bash
"$SAM3D_ENV/bin/python" - <<'PY'
import json, os
from pathlib import Path
root = Path(os.environ['STRUCT_B_OUT'])
data = json.loads((root / 'batch.json').read_text())
print('Batch:', data['status'])
for row in data['requests']:
    print(row['case'], row['status'], 'reused=', row.get('reused'))
assert data['status'] == 'completed'
assert [r['status'] for r in data['requests']] == ['completed'] * 3
assert [r['reused'] for r in data['requests']] == [False, True, True]
assert len({r['model_instance_id'] for r in data['requests']}) == 1
PY
```

If a request fails, its record/error remains and later requests stay not-started.
Do not delete the failed batch, retry in-place, or regenerate because an output
looks poor. Diagnose technical failures and use a separately named corrected
attempt, retaining original costs. A generation success is not a quality pass:
`quality_acceptance` remains `not_assessed` until later asset inspection,
matched placement, freeze and evaluation. No best-of-seed selection is allowed.

The three-request batch includes startup and cleanup; report shared startup
against three actual requests, not four candidates or six historical-plus-new
objects. Preserve its logs before any later comparison.

## 5. After generation

Copy the full B-generation directory and Slurm log back for inspection, then
import each unmodified asset into its corresponding target-removed common scene.
The chandelier needs ceiling-attachment handling rather than floor snapping.
These are later stages; this launch guide does not execute A or evaluate B.

CPU validation includes an actual wrapper validate-only path with no model load,
and fake-runtime checks of single model/session identity, exact reuse order,
input tampering and failure preservation.

The user subsequently completed and downloaded batch 66998716. Its three seed-42
assets retain one model/session identity with reuse false/true/true, completing
in 476.247 s under the recorded batch scope. Local inspection/import/alignment
is now saved in `outputs/sam3d-structure-complexity/B-alignment-001/`; see the
[post-asset procedure](POST_ASSET.md) and [result report](../../outputs/sam3d-structure-complexity/B-alignment-001/README.md).
Known static placement/geometry defects remain; this is not full-room acceptance
or a completed A/B comparison.
