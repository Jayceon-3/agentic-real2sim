# Integrated pipeline: select, verify, repair

Tools that connect the tasks into one object-level procedure: build an object
more than one way (Task 1), choose between the candidates with the silhouette
verifier (Task 2), then repair the chosen one (Task 5).

```text
candidate scenes ──> select_asset ──> repair_object ──> final scene
 (procedural, SAM 3D)   (dev views)     (dev views)
```

Both steps score against masks of **development views** only. Quality is
reported on separate evaluation views that neither step has seen.

| File | Purpose | Runs in |
| --- | --- | --- |
| [select_asset.py](select_asset.py) | Score candidate scenes of one object, select the highest | Python + Blender, numpy, Pillow, jsonschema |
| [../repair/repair_object.py](../repair/repair_object.py) | Repair scale and position of the selected object | same |
| [compare_policies.py](compare_policies.py) | Main comparison: five conditions per object, scored on held-out views | same |
| [merge_objects.py](merge_objects.py) | Collect the chosen objects from their rooms into one room | Blender |

## Select between candidates

```bash
export BLENDER_BIN=/path/to/blender
python3 scripts/pipeline/select_asset.py --object-id chair_front_guest \
    --candidate procedural=A/room.blend --candidate sam3d=B/room.blend \
    --reference masks/chair_front_guest/dev --views views/ \
    --exclude-collection REFERENCE_ONLY --out outputs/pipeline/chair/select
```

Each candidate is a saved room that holds its version of the object under the
same `instance_id`. `selection.json` lists every candidate's equal-view mean IoU,
the selected one and its margin over the runner-up. The first listed candidate
wins a tie, so list the editable procedural one first. A candidate whose object
is missing or not visible is recorded with its error and never selected.
`select_asset.py --help` describes the inputs.

## Main comparison

```bash
python3 scripts/pipeline/compare_policies.py --manifest manifest.json --out outputs/pipeline/main-001
```

For each object the manifest names two candidate scenes (`procedural`, `sam3d`),
a development mask folder and an evaluation mask folder; the two must not share
a frame. Five conditions produce a final scene, and each final scene is scored
once on the evaluation masks:

| Condition | Final scene |
| --- | --- |
| `procedural` | Procedural candidate |
| `sam3d` | SAM 3D candidate |
| `select` | Candidate chosen by `select_asset.py` on development views |
| `procedural_repair` | Procedural candidate after `repair_object.py` on development views |
| `select_repair` | Chosen candidate after repair |

A repair that does not raise the development score keeps the candidate.
`results.json` holds every score with the selection and repair summaries;
`table_rows.tex` holds the five rows of the report table (one column per object
in manifest order, then the mean; `--` where a scene could not be scored).
The manifest format is in `compare_policies.py --help`.

The score is the Task 2 CPU silhouette IoU, without ignore regions. Task 1's
published A/B numbers use a Cycles object-index render and ignore regions, so
they need not match to the last digit; compare the two on the unrepaired
candidates before reporting.

## One room with every chosen object

Selection and repair leave each object in its own copy of the room. To show the
result as one scene:

```bash
blender -b base/room.blend --python scripts/pipeline/merge_objects.py -- \
    --take chair_front_guest=outputs/pipeline/main-001/chair/repair-sam3d/repaired.blend \
    --take desk_front_1=outputs/pipeline/main-001/desk/repair-procedural/repaired.blend \
    --out outputs/pipeline/final-room
```

Each taken object replaces the object with the same `instance_id` in the base
room, keeping its parts, materials and world placement; `merge_log.json` records
the sources. Nothing else in the base room changes: an object resting on a
replaced one stays where the base room had it. The merged room is for
presentation. Scores in the comparison come from the per-object rooms, and
objects can occlude each other differently once merged, so score the merged
room again before quoting a number for it.

## Tests

```bash
python3 -m unittest discover -s scripts/pipeline/tests     # CPU; Blender test skipped
```

With `BLENDER_BIN` and `GEOMETRIC_VERIFIER_BASELINE_ROOT` set, the end-to-end
tests also run on the archived EXP-002 scene (about twenty seconds).
