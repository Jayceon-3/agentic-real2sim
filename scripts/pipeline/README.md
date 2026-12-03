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

## Tests

```bash
python3 -m unittest discover -s scripts/pipeline/tests     # CPU; Blender test skipped
```

With `BLENDER_BIN` and `GEOMETRIC_VERIFIER_BASELINE_ROOT` set, the end-to-end
test also runs on the archived EXP-002 scene (about ten seconds).
