# Verification-guided repair loop

Task 5 tooling: turn structured verifier feedback into bounded scale and
position corrections of objects in a Blender scene, then verify again.

```text
verifier feedback ──> policy.plan ──> apply_repair (Blender) ──> new candidate
        ^                                                            │
        └──────────────────── verify again ──────────────────────────┘
```

The loop currently runs with a **mock verifier** that compares object boxes with
the clean scene. It knows the answer, so its results show that the loop works,
not how well repair works on real data. Connecting the Task 2 silhouette
verifier is the open step; see [Status](#status).

These tools are separate from the pinned AHa-3D baseline. They do not change
`third_party/aha-3d`, its `AGENTS.md` or its skills, and the agent does not call
them.

## Files

| File | Purpose | Runs in |
| --- | --- | --- |
| [feedback.schema.json](feedback.schema.json), [feedback.py](feedback.py) | Format a verifier must produce, and its validator | Python |
| [policy.py](policy.py) | Feedback to bounded actions; probing; stop rule | Python |
| [apply_repair.py](apply_repair.py) | Apply actions to a `.blend`, write a new candidate and a log | Blender |
| [scene_boxes.py](scene_boxes.py) | Export each object's box, size and support | Blender |
| [mock_verifier.py](mock_verifier.py) | Boxes versus ground-truth boxes to feedback | Python |
| [loop.py](loop.py) | The verify, repair, re-verify loop over an abstract backend | Python |
| [run_loop.py](run_loop.py) | Command line: inject errors, run the loop through Blender | Python + Blender |
| [examples/feedback_mock.json](examples/feedback_mock.json) | A valid feedback document | |

Python 3.11+ with `jsonschema`. Blender scripts were developed with Blender
5.2.1 in background mode on the CPU; no GPU is used.

## Quick start

```bash
export BLENDER_BIN=/path/to/blender

cat > /tmp/inject.json <<'EOF'
{"actions": [
  {"object_id": "chair_front_guest", "type": "scale", "applied": [1.08, 1.08, 1.08]},
  {"object_id": "desk_front_1", "type": "translate", "applied": [0.04, 0.03, 0.0]}
]}
EOF

python3 scripts/repair/run_loop.py --source /path/to/clean/room.blend \
    --inject /tmp/inject.json --mode sized --out outputs/task5/demo
```

`--source` is a saved scene whose objects carry an `instance_id` property, such
as an AHa-3D whitebox room. It is treated as ground truth and is never modified.
The injection plan corrupts a copy; the loop then repairs that copy. The command
prints one line per affected object (score before and after, verifications,
outcome) and writes everything to the new `--out` directory, including
`loop_log.json`. `run_loop.py --help` lists the directory layout.

`--mode` sets how much the mock verifier reveals about a failing object:

| Mode | Feedback | Policy response |
| --- | --- | --- |
| `sized` | Error type and the correction that fixes it | Apply it, within limits |
| `typed` | Error type only | Probe in small steps |
| `score-only` | Score only | Nothing; the no-usable-feedback reference |

Single steps can be run by hand:

```bash
blender -b room.blend --python scripts/repair/scene_boxes.py -- --out boxes.json
python3 scripts/repair/mock_verifier.py --truth truth.json --candidate boxes.json --out feedback.json
blender -b room.blend --python scripts/repair/apply_repair.py -- --plan plan.json --out NEW_DIR
```

No command replaces an existing output.

## Feedback format

One document per verified candidate; one record per object:

```json
{"object_id": "desk_front_1", "status": "fail", "score": 0.71,
 "metrics": {"area_ratio": 1.17},
 "diagnoses": [{"type": "scale_mismatch", "confidence": 0.8, "factor": [0.926, 0.926, 1.0]}]}
```

- `status` is `pass`, `fail` or `unknown`; the verifier owns the threshold.
  Only `fail` objects are repaired.
- `score` is higher-is-better and decides whether a correction is kept.
- `metrics` takes any extra numbers.
- A diagnosis is `scale_mismatch`, `position_mismatch` or `silhouette_mismatch`
  (mismatch of unknown cause; never acted on). The correction size is optional:
  `factor` is multiplicative along the object's own axes, `delta_m` is a world
  offset in scene metres (Z up).

## Repair rules

Per round and object, the most confident actionable diagnosis is used (scale
wins ties), so a score change maps to one action.

- **With a size:** apply it, clamped. If the score does not improve, undo it
  and probe that kind of correction from then on.
- **Without a size:** probe. Scale probes are uniform, grow first; position
  probes move along ±X then ±Y in the floor plane. A step is kept if the score
  rises by at least `min_gain`. When a direction stops helping, or all have
  failed, the step is halved until it falls below the minimum.
- **Trial rounds:** all planned corrections go into a trial scene, which is
  verified once. The next candidate contains only the corrections that helped.
- **Supports:** an object resting on another is carried when its support is
  scaled or moved (it keeps its size and its relative spot on top). It is not
  corrected itself while the support is failing.

| Default | Value |
| --- | --- |
| Scale change per round / in total | ±10% / ±25% per axis |
| Translation per round / in total | 5 cm / 20 cm |
| First probe step, scale / position | 5% / 2.5 cm |
| Smallest probe step | 1% / 0.5 cm |
| Minimum confidence to act | 0.5 |
| Minimum score gain to keep a step | 0.005 |
| Verifications per object | 8 |
| Gap for "rests on" | 2 cm |
| Mock verifier pass score (box IoU) | 0.95 |

Scaling holds the bottom centre of the object's world bounding box fixed, so an
object stays on its support whatever its origin is.

## Tests

```bash
python3 -m unittest discover -s scripts/repair/tests            # CPU; Blender suites skipped
BLENDER_BIN=/path/to/blender python3 -m unittest discover -s scripts/repair/tests
```

The second command also runs the Blender-side suites (`tests/blender_*.py`) and
end-to-end runs of `run_loop.py` on a synthetic scene, in about ten seconds.

## Limitations

- The mock verifier needs the clean scene and reports exact corrections, which
  no image-based verifier can. Treat its numbers as a functional check.
- Only scale and translation are repaired. Rotation, shape and missing objects
  are not.
- "Rests on" detects top surfaces only: not a chair seat, a shelf board or a
  wall mount. Undetected riders stay where they are. Structure (semantic class
  `structure/...`) never carries anything.
- Scaling shrinks or grows an object toward its bottom centre, so it can open a
  gap to a neighbour it touched, such as a desk against a partition.
- Position probing searches one axis at a time. A diagonal offset of a few
  centimetres can exhaust the default eight verifications before it passes.
- After a round in which only some corrections were kept, scores of the
  unchanged objects are carried over from the previous verification. This
  assumes objects do not affect each other's scores, which silhouettes with
  occlusion can violate. The final candidate is always verified directly.
- Movement of carried objects does not count toward their own correction budget.

## Status

Done: feedback format, policy, Blender apply step, mock verifier, automatic loop.

Open:

- An adapter from the Task 2 verifier's outputs (accept/reject, IoU, precision,
  recall, area ratio, centroid displacement) to this feedback format, deriving
  diagnoses from those metrics.
- Running the loop with that verifier on shared assets, with held-out
  evaluation views, and reporting quality, latency and verifier calls.
