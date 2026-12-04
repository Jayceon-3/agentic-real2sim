# Verification-guided repair loop

Task 5 tooling: turn structured verifier feedback into bounded scale and
position corrections of objects in a Blender scene, then verify again.

```text
verifier feedback ──> policy.plan ──> apply_repair (Blender) ──> new candidate
        ^                                                            │
        └──────────────────── verify again ──────────────────────────┘
```

Two verifiers can drive the loop:

- **mock**: compares object boxes with the clean scene. It knows the answer, so
  it only shows that the loop works.
- **silhouette**: the [Task 2 geometric verifier](../geometric_verifier/README.md).
  It renders the object's visible mask from the source cameras and scores it
  against reference masks. The loop sees 2D measurements only and has to infer
  the correction. Any authored object can be scored (`--object-id`), in any
  reconstruction whose source views are prepared (`--views`, see
  `silhouette_verifier.py --help`). The runs below use `desk_front_1` in
  EXP-002 v6, source frames 0 and 193, unless stated otherwise.

In both cases the errors are injected into a clean scene and the reference
comes from that scene, so these are controlled experiments, not evidence about
real reconstructions; see [Limitations](#limitations).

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
| [silhouette_verifier.py](silhouette_verifier.py) | Task 2 renderer and `score_masks` to feedback | Python + Blender, numpy, Pillow |
| [diagnose_metrics.py](diagnose_metrics.py) | Task 2 metrics to scale/position diagnoses | Python |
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

`--mode` sets how much of the diagnosis reaches the policy:

| Mode | Feedback | Policy response |
| --- | --- | --- |
| `sized` | Error type and a correction size | Apply it, within limits |
| `typed` | Error type only | Probe in small steps |
| `score-only` | Score only | Nothing; the no-usable-feedback reference |

The mock verifier's sizes are exact. The silhouette verifier's are estimates
(next section).

### With the Task 2 silhouette verifier

```bash
export BLENDER_BIN=/path/to/blender
export GEOMETRIC_VERIFIER_BASELINE_ROOT=/path/to/EXP-002-baseline-tum-office-auto/worktree_outputs

echo '{"actions": [{"object_id": "desk_front_1", "type": "scale", "applied": [1.08, 1.08, 1.08]}]}' > /tmp/inject.json

python3 scripts/repair/run_loop.py --verifier silhouette --inject /tmp/inject.json \
    --out outputs/task5/silhouette-demo
```

`--source` defaults to the archived `whitebox_v6.blend`. The reference masks are
rendered from that clean scene, so the unedited scene scores 1.0; the pass score
is mean IoU 0.90, Task 2's development-only cutoff. One verification (box
export, two rendered views, scoring) takes about four seconds on a laptop CPU.
The injection must target the scored object (`--object-id`, default
`desk_front_1`). The same check on `chair_front_guest` (frames 0 and 193,
prepared views passed with `--views`): +8% scale went from mean IoU 0.711 to
0.953 in 2 verifications, and a 5 cm X shift from 0.838 to 0.914 in 3.

Task 2 reports measurements and attributes no cause.
[diagnose_metrics.py](diagnose_metrics.py) adds the diagnosis:

- **Scale** if, in every view, the rendered/reference area ratio is on the same
  side of 1 by more than 5% and the bounding box grew (or shrank) in both width
  and height. The size estimate is the mean of sqrt(area ratio), since projected
  area goes with the square of length. For an injected ±8% this was within 2%.
- **Position** otherwise, without a size. A shift also changes the area ratio
  (occlusion) and the centroid, so neither alone separates the two.
- The other kind is listed second, so the policy can fall through to it.

`silhouette_verifier.py` can also be run on its own; see its `--help`.

### Against manual source masks

Without `--inject` the loop repairs the scene as given, and `--reference DIR`
replaces the rendered reference with the masks in `DIR` (`000000.png`,
`000193.png`; one mask per source frame, named by frame number). Together they
run the loop on a real reconstruction against
independent masks:

```bash
python3 scripts/repair/run_loop.py --verifier silhouette \
    --reference /path/to/source_masks --out outputs/task5/manual-demo
```

No pass score is defined for real masks, so the default 0.90 is not expected to
be reached: the loop keeps each correction that gains at least 0.005 and stops
at the verification budget or when nothing is left to try.

On the delivered EXP-002 v6 scene with the two Task 2 manual masks of
`desk_front_1` (masks are kept outside Git):

| | Frame 0 IoU | Frame 193 IoU | Mean IoU |
| --- | ---: | ---: | ---: |
| As delivered | 0.749 | 0.766 | 0.757 |
| After repair | 0.768 | 0.822 | 0.795 |

The loop moved the desk 2.5 cm along -X and 1.25 cm along +Y, keeping two of
seven probes within the default 8 verifications (20 s). With a budget of 24 it
tried finer shifts and scale changes in both directions, kept none, and stopped
at the same scene after 18 verifications (50 s). The diagnosis was "position":
the model is 18% larger than the mask in frame 0 and 15% smaller in frame 193,
which no uniform scale explains.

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

Per round and object, one correction is applied, so a score change maps to one
action. Diagnoses are tried from the most confident down (scale wins ties):
when one has nothing left to try, the next is used. A probe that has made
progress is continued until it runs out of steps, even if the verifier then
ranks another diagnosis higher.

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
With `GEOMETRIC_VERIFIER_BASELINE_ROOT` set as well, the silhouette verifier is
tested on the archived EXP-002 scene (about twenty seconds more).

## Limitations

- The mock verifier needs the clean scene and reports exact corrections, which
  no image-based verifier can. Treat its numbers as a functional check.
- Injected-error runs use masks rendered from the clean scene as the reference,
  so the target is known to be reachable and free of annotation noise.
- The manual-mask result is one object in one scene, with no acceptance
  threshold. Most of the gap remains (0.795): the teddy bear occludes the desk
  in frame 0, the masks include tabletop clutter, and the cameras are estimated
  (Task 2 record). Scale and translation cannot remove those.
- Both available views guide the repair. There is no held-out evaluation view,
  so a higher score may partly be a fit to these two masks.
- The scale/position rules were set from one object in two views and are not
  validated elsewhere. Rotation is not diagnosed.
- A pass at mean IoU 0.90 still leaves a residual error: in the controlled runs
  up to about 2% in size or 2.5 cm in position.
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

## Use by the reconstruction agent

[repair_object.py](repair_object.py) is the one command meant for the agent:
scene, object ID and reference masks in; `report.json` and, when the score
improved, `repaired.blend` out. It runs the loop above on the scene as given.

```bash
source kimodo_blender/env.local.sh   # in an exp-* worktree; sets BLENDER_BIN, PI3X_MESH_PY
"$PI3X_MESH_PY" ../scripts/repair/repair_object.py \
    --scene scenes/tum_office/blender/tum_office_whitebox_v6.blend \
    --object-id desk_front_1 \
    --reference references/object_masks/tum_office/desk_front_1 \
    --out runs/tum_office/repair/desk_front_1_v6
```

The experiment container mounts this repository's `scripts/` read-only, so the
tool is not copied into AHa-3D. What reaches the agent is a 17-line addition to
the `blender-roomkit` skill, kept here as
[agent/skill-ours-v1.patch](agent/skill-ours-v1.patch) because the AHa-3D
submodule points at an upstream we cannot push to. Condition `ours-v1` is
AHa-3D `82f4b11` plus that patch:

```bash
git -C third_party/aha-3d switch -c task5/repair-tool 82f4b11
git -C third_party/aha-3d apply ../../scripts/repair/agent/skill-ours-v1.patch
git -C third_party/aha-3d commit -am "feat: call the repair tool in layout review"
git -C third_party/aha-3d tag ours-v1
scripts/make_exp_worktree.sh exp-ours-v1 ours-v1
```

One trial has been run (record EXP-004, kept outside Git). The worktree held
the finished EXP-002 run and the two manual masks, and the prompt asked for the
layout review of `desk_front_1` in the delivered v6 scene without naming the
tool. Codex read the skill, ran the command once as written, reported the
scores (mean IoU 0.757 to 0.795, shift -2.5 cm X and +1.25 cm Y), rendered its
own before/after views, and named `repaired.blend` as the candidate to carry
forward "not as a fully accepted layout". The run took 2.4 minutes and 13 shell
commands with no human input. It shows that the agent can use the tool from the
skill text alone. It is a review-only run from an existing scene, so it says
nothing about a full reconstruction and is not comparable with EXP-002/003.

The skill applies only to objects with masks under
`references/object_masks/<scene_id>/<object_id>/`; these masks are a given
input of the experiment. `repair_object.py` accepts any object ID; the frames
scored are those of the reference masks. With `--views DIR` it works on any
reconstruction whose source views and cameras are prepared in `DIR`; without it,
on an AHa-3D TUM reconstruction (`--baseline-root`).
`--exclude-collection PREFIX` leaves collections out of the render by name prefix,
for scenes that keep reference-only geometry (`REFERENCE_ONLY ...`) visible.

## Status

Done: feedback format, policy, Blender apply step, mock verifier, automatic
loop, Task 2 silhouette verifier adapter with diagnosis rules, controlled
silhouette runs on `desk_front_1` and `chair_front_guest`, one repair run against
manual source masks; any object and prepared views (`--object-id`, `--views`).

Open:

- Held-out evaluation views, more objects, and a size estimate for position
  errors (back-projecting the centroid displacement with the source cameras).
