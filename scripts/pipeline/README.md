# Integrated pipeline: select, verify, repair

Tools that connect the tasks into one procedure: build each object more than
one way (Task 1), choose between the candidates with the silhouette verifier
(Task 2) and put the chosen ones in one room; placement repair (Task 5) is an
optional step on the result.

```text
candidate scenes ──> select_asset ──> merge_objects ──> final room
 (procedural, SAM 3D)   (dev views)     (one room)        └─ repair_object (optional, dev views)
```

Both steps score against masks of **development views** only. Quality is
reported on separate evaluation views that neither step has seen.

| File | Purpose | Runs in |
| --- | --- | --- |
| [select_asset.py](select_asset.py) | Score candidate scenes of one object, select the highest | Python + Blender, numpy, Pillow, jsonschema |
| [../repair/repair_object.py](../repair/repair_object.py) | Repair scale and position of the selected object | same |
| [compare_rooms.py](compare_rooms.py) | Main comparison: whole rooms, every object scored on held-out views | same |
| [compare_policies.py](compare_policies.py) | Supporting comparison: five conditions per object, each in its own room | same |
| [office48_views.py](office48_views.py) | Turn the Office48 five-object bundle into views, mask folders and a manifest | Python, numpy, Pillow |
| [view_count_study.py](view_count_study.py) | Held-out IoU of repair against the number of fitting views | Python + Blender, numpy, Pillow, jsonschema |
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
python3 scripts/pipeline/compare_rooms.py --manifest outputs/pipeline/office48/manifest.json \
    --base /path/to/furnished-v006/room.blend --out outputs/pipeline/rooms-001
```

For each object the manifest names two candidate scenes (`procedural`, `sam3d`),
a development mask folder and an evaluation mask folder; the two must not share
a frame. The base room is the room as the reconstruction agent first built it.
Rooms are built from it, and every object is scored in each on its evaluation
masks, with the other objects present. Three rooms make the report table:

| Room | Content |
| --- | --- |
| `base` | The base room as it is |
| `sam3d` | Every object replaced by its SAM 3D candidate |
| `select` | Every object replaced by the candidate `select_asset.py` picks |

Two more show what `repair_object.py` does to a room and are not table rows:
`base_repair` and `select_repair`. Repair handles the objects in manifest order,
each in the room the previous repair left, and keeps a change only if the
development score rose.

`results.json` holds every room's scores with the selection and repair
summaries; `table_rows.tex` holds the three rows of the report table (one column
per object in manifest order, their mean, then the room's pooled IoU:
intersection pixels over union pixels summed over every object and evaluation
view, so large objects count more).

### Office48 result

Five annotated objects, SAM 3D seed 42, one run; held-out silhouette IoU with
all objects in one room (`outputs/pipeline/rooms-003`, not in git):

| Room | cabinet | chair | desk | operator chair | chandelier | Mean | Pooled |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `base` | 0.196 | 0.756 | 0.519 | 0.502 | 0.143 | 0.423 | 0.537 |
| `sam3d` | 0.300 | 0.877 | 0.545 | 0.659 | 0.206 | 0.517 | 0.615 |
| `select` | 0.300 | 0.877 | 0.545 | 0.659 | 0.253 | 0.527 | 0.628 |

Selection takes the SAM 3D candidate for four objects and the procedural one for
the chandelier.

Repair, outside the table:

| Room | cabinet | chair | desk | operator chair | chandelier | Mean | Pooled |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `base_repair` | 0.262 | 0.758 | 0.505 | 0.511 | 0.157 | 0.439 | 0.547 |
| `select_repair` | 0.300 | 0.877 | 0.545 | 0.659 | 0.253 | 0.527 | 0.628 |

It keeps a change on all five objects of the base room and on none of the
selected room, whose candidates Task 1 had already aligned to the same
development views.

### Per object, each in its own room

```bash
python3 scripts/pipeline/compare_policies.py --manifest manifest.json --out outputs/pipeline/main-001
```

This earlier comparison scores each object in its candidate rooms, without
merging. Five conditions produce a final scene, and each final scene is scored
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

For Office48, `office48_views.py --bundle BUNDLE --out outputs/pipeline/office48`
writes that manifest from Task 1's handoff: alignment views become development
views, evaluation views stay held out, and B is the seed-42 SAM 3D scene.

The score is the Task 2 CPU silhouette IoU, with the bundle's ignore regions
(`ignore/NNNNNN.png` in a mask folder) left out of both masks. Task 1's saved
numbers use a Cycles object-index render. On the ten unrepaired Office48 scenes
the two agree within 0.003 IoU on 27 of 30 evaluation views; the largest
difference is 0.019 (operator chair A, frame 45).

## How many views repair needs

```bash
python3 scripts/pipeline/view_count_study.py --prepared outputs/pipeline/office48 \
    --scene /path/to/furnished-v006/room.blend --out outputs/pipeline/view-count-001 --jobs 8
```

Every annotated view of an object (generation, alignment and evaluation masks)
is held out once, two at a time. On the remaining views, in a seeded random
order, `repair_object.py` is run with the first 1, 2, 3 and 4 as reference
masks, and each result is scored on the held-out pair. `results.json` lists
every run and, per number of fitting views, the mean held-out IoU before and
after and how many runs got better or worse. The scene should hold the objects
as first placed, not after Task 1's alignment. This study reuses the main
comparison's evaluation views for fitting, so its numbers stand apart from that
table.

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
replaced one stays where the base room had it. `compare_rooms.py` builds and
scores its rooms this way. Objects occlude each other differently once merged,
so a merged room's scores differ from those of the per-object rooms.

## Use by the reconstruction agent

What reaches Codex is a 39-line addition to AHa-3D's `blender-roomkit` skill,
kept here as [agent/skill-select-repair.patch](agent/skill-select-repair.patch)
because the AHa-3D submodule points at a repository we cannot push to. Condition
`cond/select-repair` is AHa-3D `82f4b11` plus that patch:

```bash
git -C third_party/aha-3d switch -c task5/select-repair 82f4b11
git -C third_party/aha-3d apply ../../scripts/pipeline/agent/skill-select-repair.patch
git -C third_party/aha-3d commit -am "feat: select and repair objects in layout review"
git -C third_party/aha-3d tag cond/select-repair
git -C third_party/aha-3d switch --detach 82f4b11
scripts/make_exp_worktree.sh exp-NNN cond/select-repair
```

The skill tells the agent to run `select_asset.py`, then `repair_object.py`, on
an object during layout review. It applies only where the run's checkout holds
these given inputs (prompts do not name the tools):

| Folder in the checkout | Content |
| --- | --- |
| `references/object_masks/<scene_id>/<object_id>/` | Development-view masks; required for either tool |
| `references/object_candidates/<scene_id>/<object_id>/<name>.blend` | Alternative versions of the object, one saved room each; enables selection |
| `references/object_views/<scene_id>/` | Prepared views, for reconstructions other than AHa-3D TUM runs |

Evaluation masks are never placed in the checkout. Mount the tools with
`--input scripts/pipeline --input scripts/repair --input scripts/geometric_verifier`
([run protocol](../../experiments/README.md)). Each alternative is a whole room
that differs in one object, so a run handles one object; `merge_objects.py`
combines the results afterwards. This condition replaces the desk-only pilot
(`ours-v1`, [../repair/agent/skill-ours-v1.patch](../repair/agent/skill-ours-v1.patch)).

[office48_agent_run.sh](office48_agent_run.sh) does one such run for an Office48
object: fresh checkout, given inputs, new EXP record, isolation check, Codex in
the experiment container, then session statistics and the checkout's outputs
copied into the record:

```bash
scripts/pipeline/office48_agent_run.sh outputs/pipeline/office48 chair
```

## Tests

```bash
python3 -m unittest discover -s scripts/pipeline/tests     # CPU; Blender test skipped
```

With `BLENDER_BIN` and `GEOMETRIC_VERIFIER_BASELINE_ROOT` set, the end-to-end
tests also run on the archived EXP-002 scene (about twenty seconds).
