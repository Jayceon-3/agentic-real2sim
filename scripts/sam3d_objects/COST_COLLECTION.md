# Prospective A/B cost collection

The standard-library-only [costs.py](costs.py) implements collection for
[`static-fresh-procedural-ab-v1`](../../docs/STATIC_AB_MAIN_PROTOCOL.md).
It does not launch an authoring agent, call an API, load SAM or change a frozen
experiment. All commands below run from the repository root with Python 3.10+ on
Linux/macOS. The cluster's Python 3.11 is suitable. No inference environment is
needed for the collector itself.

## 1. Create a ledger before dispatch

Use a new ledger directory per cohort/run. Freeze actual physical-object IDs,
agent model/reasoning/prompt/tool identities, source-input hashes, hardware,
request order and primary cost endpoint in a metadata JSON. Unknown values must
remain null with an explanation; the collector cannot certify agent isolation.
Do not supply credentials or environment dumps.

```bash
export COST_LEDGER="$PWD/outputs/sam3d-cost-pilot-001/ledger"
python3 scripts/sam3d_objects/costs.py init \
  --ledger "$COST_LEDGER" --cases chair-01 chair-02 chair-03 \
  --metadata /absolute/path/to/frozen-cohort-metadata.json
```

The metadata file is retained as parsed JSON in the initial contract. The collector
source is snapshotted. Every subsequent record is appended to `events.jsonl`
with a sequence, hash chain and writer lock/fsync. Start and stop commands may
be separate processes, but each clock must close on the same coordinator host
and boot. Remote tools may run elsewhere while that coordinator waits. Do not
copy an active ledger to two machines and later overwrite one copy with the other.
Transfer the complete directory after writers stop, or use one filesystem with
working POSIX file locks. An interrupted partial record is rejected, not erased.

## 2. Record inclusive phase clocks

For each A/B target, start `asset` before source inspection, prompt construction
or task dispatch. Stop only after native export, actual review and native freeze.
Keep reasoning/API waits, tool execution, technical corrections and manual
intervention inside this clock. There is one inclusive asset clock per route and
object; retries do not replace its earlier elapsed time.

```bash
python3 scripts/sam3d_objects/costs.py start \
  --ledger "$COST_LEDGER" --id A-chair-01-asset \
  --kind asset --route A --case chair-01

# Dispatch the isolated authoring task and review/freeze its actual native asset.
# Record every LLM call as described in Section 3 before closing this phase.

python3 scripts/sam3d_objects/costs.py stop \
  --ledger "$COST_LEDGER" --id A-chair-01-asset \
  --llm-calls 4 --evidence /absolute/path/to/A-native-freeze.json
```

`4` above is an illustrative call count, not a default. It must match the actual
four recorded calls, including failed calls. Omit `--llm-calls` when completeness
is unknown: token cost remains null. Specify `--llm-calls 0` only when the phase
was observed to make no LLM calls. Missing provider usage on any recorded call
keeps the total unknown even when the number of calls is known.

After the asset freeze, record a separate `post` clock using the same case/route.
It includes import, alignment, checks, visual review and the scene freeze:

```bash
python3 scripts/sam3d_objects/costs.py start \
  --ledger "$COST_LEDGER" --id A-chair-01-post \
  --kind post --route A --case chair-01

# Run the matched post-asset stages, including review and scene freeze.

python3 scripts/sam3d_objects/costs.py stop \
  --ledger "$COST_LEDGER" --id A-chair-01-post \
  --llm-calls 0 --evidence /absolute/path/to/A-scene-freeze.json
```

Use the same pattern for B. Both B clocks are still required; importing SAM
runtime logs does not supply them. A B asset clock must enclose the corresponding
SAM wrapper's recorded start/finish; otherwise the workflow endpoint is unknown.
Cross-machine UTC clocks must be synchronized for this enclosure check. Clock
skew must be resolved as a measurement issue, not fixed by backdating records.

Use `--status failed` or `--status interrupted` to retain a failed phase. These
do not require a successful freeze receipt. Open/missing/failed phases never
become a zero-cost completed workflow. No whole-workflow cost is inferred for a
failed pair; observed elapsed time remains in its phase records.

`preparation`, `setup`, `queue` and `evaluation` clocks are auxiliary and reported
separately. They are not added to `asset + post`. A queue wait that occurs inside
an inclusive task clock remains in its observed latency; separately logging it
does not subtract it automatically. The 20-minute cap and its queue/startup
exclusions are execution-policy responsibilities, not enforced by this timer.

For nested command timing, use an open parent and a distinct tool ID:

```bash
python3 scripts/sam3d_objects/costs.py run \
  --ledger "$COST_LEDGER" --id A-chair-01-native-check \
  --parent A-chair-01-asset -- \
  python3 /absolute/path/to/native-check-command.py
```

This runs an argument array without a shell, preserves the tool's output and
failure, and records a diagnostic child duration. Child time is never added again
to the inclusive parent. The caller remains responsible for closing the parent
after review, rather than treating command exit as candidate acceptance.

## 3. Attach actual LLM usage

Prefer the Python integration at the existing provider-call site. The collector
does not guess an SDK, scrape chat transcripts or estimate tokens from code.

```python
from scripts.sam3d_objects.costs import Ledger

ledger = Ledger(cost_ledger_path)
response = ledger.llm_call(
    span="A-chair-01-asset",
    call_id=unique_call_id,  # Unique per API attempt, including corrections/retries.
    provider=configured_provider,
    model=configured_model_id,
    action=existing_provider_call,
    extract_usage=lambda response: response["usage"],  # Adapt to the actual client.
    mapping={"input_tokens": "/input", "output_tokens": "/output"},
)
```

The example's `input`/`output` names are hypothetical. The adapter must return
the actual raw usage JSON and explicitly map its semantics. The wrapper reserves
the call ID before dispatch, records call duration/usage, returns the original
response, and preserves provider exceptions. Failed calls without obtainable
usage are recorded with null tokens. Extraction errors also leave usage unknown.
This bridge must be connected to every actual agent API call, including B
orchestration/review and both routes' common-stage review, before claiming complete
token coverage. Existing interactive Codex conversations do not automatically
expose per-call provider usage through this collector.

For a fresh Codex CLI task, [codex_usage.py](codex_usage.py) now captures the
raw JSONL, client wall time and one task-level `turn.completed.usage` summary.
It is deliberately separate from this collector's per-API-call records: a task
summary must not be represented as one API call. The
[single-chair B guide](../../experiments/sam3d-structure-complexity/OPERATOR_CHAIR_COST_B.md)
provides the measured dispatch invocation. Future native review and GPU costs
remain separate phases, and missing task/API usage remains unknown.

Alternatively import a final, per-call usage receipt while the phase is open:

```bash
python3 scripts/sam3d_objects/costs.py usage \
  --ledger "$COST_LEDGER" --span A-chair-01-asset \
  --call-id actual-distinct-call-id --provider configured-provider \
  --model configured-model-id \
  --raw /absolute/path/to/raw-usage.json \
  --mapping /absolute/path/to/usage-mapping.json
```

The mapping is a JSON object from canonical fields to JSON pointers into raw
usage, for example `{"total_tokens": "/usage/total"}`. Supported fields are
`input_tokens`, `output_tokens`, `total_tokens`, `cached_input_tokens`, and
`reasoning_output_tokens`. Missing fields remain null. The input/output values
must be inclusive totals; cached input and reasoning output are diagnostic
subsets and are never added again. If both inclusive input/output are present,
their sum must agree with any explicit total. An incompatible provider needs an
explicit adapter, not an assumed mapping. Use only final per-call receipts, not
cumulative session totals or every cumulative streaming chunk. Duplicate
provider/call IDs are rejected. Raw usage, mapping and its canonical hash remain
in the ledger; no API pricing is inferred.

## 4. Import SAM initialization and batch evidence

After terminal generation, import the existing `run_b.py` batch:

```bash
python3 scripts/sam3d_objects/costs.py import-sam-batch \
  --ledger "$COST_LEDGER" \
  --batch /absolute/path/to/new-B-generation/batch.json
```

Newly packed structural-complexity bundles include the collector snapshot.
Their `code/run_b.py` accepts `--cost-ledger "$COST_LEDGER"` to perform this import
automatically on successful or failed real generation. The flag does not start
asset/post clocks and is refused for validate-only. Old bundles need repacking
for automatic import; existing terminal batches can be imported manually without
altering their files. Do not import the same batch both ways.

The importer retains receipt hashes, session/PID, per-request status, GPU/memory
when available, wrapper timings and initialization. It counts actual started
requests, including failures; `not_started` entries and historical objects do
not enter the denominator. A reused request's small import/model checks stay in
variable cost. Missing first-load timing stays unknown. Closed stage events can
recover failed initialization durations when available. One frozen batch is
supported per ledger. If a technical correction requires a model restart/new
batch, use a separately identified run and retain both; the current launcher
does not automatically combine such runs into one main-protocol cost claim.

Record shared B agent orchestration outside per-object clocks as `overhead`,
with route `B` and no case. It must not overlap B asset/post clocks. Record its
usage and close it with an actual call-count attestation. Even an observed
zero-call overhead phase must be explicitly recorded; absence means unknown,
not free overhead. Target-specific orchestration belongs inside its asset clock.

For N actual attempted requests, the resident time endpoint is:

`B_asset_inclusive + B_post - B_case_startup + (all_batch_startup + shared_B_overhead) / N`

The same actual N apportions shared B orchestration tokens; fractional shares
are accounting allocations, not fractional API tokens. The cold column is a
derived estimate adding all observed batch startup/overhead to one target's
variable workflow, not a separately measured cold trial. Both are named-deployment
latencies. Per-object clocks may include waiting on other batch requests; never
sum overlapping object latencies and label the sum batch compute/service time.
Inspect raw batch wall time and all gaps separately. The collector cannot discover
unlogged agent work or certify that orchestration overhead was fully observed.

## 5. Gate cost claims using the same frozen candidates

Create a quality adapter JSON from the final evaluation, with this structure:

```json
{
  "pairs": [{
    "case": "chair-01",
    "A": {
      "completed": true,
      "mask_iou": 0.60,
      "boundary_iou": 0.30,
      "static_counts": {"error": 0, "warning": 0, "unverified": 1},
      "asset_freeze_sha256": "SHA256_OF_A_NATIVE_FREEZE_RECEIPT",
      "scene_freeze_sha256": "SHA256_OF_A_SCENE_FREEZE_RECEIPT"
    },
    "B": {
      "completed": true,
      "mask_iou": 0.59,
      "boundary_iou": 0.29,
      "static_counts": {"error": 0, "warning": 0, "unverified": 1},
      "asset_freeze_sha256": "SHA256_OF_B_NATIVE_FREEZE_RECEIPT",
      "scene_freeze_sha256": "SHA256_OF_B_SCENE_FREEZE_RECEIPT"
    }
  }]
}
```

The numbers above are examples, not experimental evidence. Scores must be the
equal-weight means over all three fixed views; static counts must come from
the corresponding final reports. Hashes must match the exact receipt files
passed at the relevant `stop --evidence` boundaries. A mismatched/missing binding
leaves eligibility unknown. No quality decision is copied from a user-entered
`eligible` boolean: the collector recomputes both 0.02 margins and the zero
error/warning rule. Unverified coverage remains visible, not physical acceptance.

```bash
python3 scripts/sam3d_objects/costs.py report \
  --ledger "$COST_LEDGER" \
  --quality /absolute/path/to/final-quality-adapter.json \
  --out "$PWD/outputs/sam3d-cost-pilot-001/report-001"
```

Omit `--quality` for a collection-readiness report; no quality-qualified win is
then claimed. Outputs are `cost-summary.json` and `comparison.csv`. Existing
report directories are refused. JSON uses null and CSV uses empty cells for
missing values. The report keeps the entire enrolled roster, attempted count,
unstarted cases, failed/open phases, raw call/resource records and ledger-head
hash. The time-win rule is quality eligibility plus `T_A/T_B >= 1.25`; token
reduction is a separate descriptive endpoint without a new magnitude threshold.
No monetary savings follow automatically from either result.

For separate manual/device/allocation observations, append a resource JSON:

```bash
python3 scripts/sam3d_objects/costs.py resource \
  --ledger "$COST_LEDGER" --span A-chair-01-post \
  --values /absolute/path/to/manual-or-device-observation.json
```

Label units, actual hardware, observation method and scope in that JSON, for
example `manual_seconds`, `gpu_allocation_seconds`, `peak_memory_bytes` and a
`measurement_scope`. These observations are retained without adding them to
inclusive wall time or converting them to tokens/money.

## Validation

```bash
python3 -m unittest discover -s scripts/tests -p test_sam3d_costs.py -v
python3 -m unittest discover -s experiments/sam3d-structure-complexity/tests -p test_run_b.py -v
```

These are CPU accounting/integration tests. They do not establish real provider
usage access, GPU performance, agent isolation or experiment quality.
