# SAM 3D Objects wrapper

For video extraction, SAM3 candidates, explicit human mask selection, optional Pi3X
reference building, GPU allocation and result packaging, start with the
[staged Great Lakes workflow](WORKFLOW.md). This page documents the lower-level
single-request inference wrapper, which remains usable independently.

For prospective A/B workflow clocks, actual provider usage and SAM batch startup
accounting, use [COST_COLLECTION.md](COST_COLLECTION.md). Runtime logs alone do not
measure the complete agent workflow or establish zero B token use.

This wraps the inference route exercised in the Great Lakes official-input smoke
test: upstream commit `f91db411c50efee93d8db7aeb323885650f6f722`, Python 3.11,
Torch 2.5.1+cu121, one A40, cluster CUDA module `cuda/12.1.1`, and locally built
Kaolin 0.17.0. That smoke test predates this wrapper; this wrapper still needs its
own real GPU validation. No weights, accounts or environments are installed by it.

The upstream [entry point](https://github.com/facebookresearch/sam-3d-objects/blob/f91db411c50efee93d8db7aeb323885650f6f722/notebook/inference.py)
overwrites `CUDA_HOME` with `CONDA_PREFIX`. The wrapper replaces exactly that line
in a saved, run-local copy before importing it, and sets `LIDRA_SKIP_INIT=true`.
It records both hashes and the substitution and never edits the external checkout.
Unknown entry-point layouts fail explicitly. Conda's CUDA toolkit crashed on the
recorded machine; the cluster CUDA toolkit passed a minimal compilation test.

## TUM rear-chair frame pair

`run_pair.sh` retains the two-frame TUM `freiburg3_long_office_household`
rear-chair invocation. From the repository root on an allocated Great Lakes GPU
node, run:

```bash
bash scripts/sam3d_objects/run_pair.sh
```

Provide the separately stored `rear_chair_inputs/` bundle with `rgb.png`,
`mask.png` and `source.json` under frames `1350/` and `1530/`. Each frame uses
seed 42 and object ID `rear-wooden-chair`; outputs go to `results/FRAME/` inside
the bundle. Existing result directories are refused by the wrapper; preserve
earlier results before starting another run. Local bundles and their duplicate
archives are ignored by Git. This TUM pair is separate from the Office48 A/B
protocol.

## Inputs

- `--image`: source RGB image. The original bytes are retained; inference uses RGB.
- `--mask`: same-size mask. Foreground is `value > --mask-threshold`
  (default 0, compatible with 0/1 or 0/255 masks). `--mask-channel auto` accepts
  grayscale and identical RGB channels (with opaque alpha if RGBA). Ambiguous
  colored images are rejected. Use `--mask-channel alpha` for an explicit alpha
  mask, or `--mask-channel last` to reproduce the official loader's last-channel
  behavior for multi-channel masks. Check `inputs/overlay.png` for actual identity.
  No crop, resizing, EXIF rotation, inpainting or automatic instance selection occurs.
- `--checkpoint`: a `pipeline.yaml` file or directory containing it, with its model
  files in the downloaded layout. This is not a single `.safetensors` path.
- `--upstream`: external SAM 3D Objects source checkout.
- `--out`: a new directory. Existing directories, including failed runs, are refused.
- `--seed`: default 42. This records the seed passed to the model; it does not
  promise bitwise determinism for all GPU kernels.
- `--input-metadata`: optional JSON recording video, frame, timestamp, object ID,
  mask generation/review and any frame preparation. It is retained as supplied
  metadata, not independently validated source evidence.
- `--checkpoint-revision`: optional downloaded HF revision. This is explicitly a
  user assertion, not a cryptographic binding of every weight file.
- `--save-splat`: additionally save the Gaussian PLY. GLB is always required.

Paths are resolved relative to the invoking shell's working directory. Use absolute
paths for remote/batch runs. Credentials belong in the existing HF authentication
store, never CLI flags, input metadata or logs.

## First run: repeat the official example with the wrapper

For an interactive Great Lakes Bash session, restore the installed environment
from the project root with:

```bash
source scripts/sam3d_objects/env.sh
```

This activates the existing Conda environment, loads cluster CUDA after activation,
sets cache paths and exports `SAM3D_PROJECT_ROOT`, `SAM3D_SRC` and `MODEL_CONFIG`.
Its runtime storage is `~/eecs442_scratch/real2sim/sam3d-objects`, resolved to a
physical path. It does not install dependencies, allocate a GPU or change directory.
Use `source`, not `bash`, so the settings remain in your current shell. Request a
GPU allocation before actual inference. Input and new output paths are still set
per experiment. The Slurm launcher already handles activation independently.

After syncing this project to Great Lakes, in its checkout:

```bash
export SAM3D_PROJECT_ROOT="$PWD"
export SAM3D_WORK="$(cd ~/eecs442_scratch/real2sim/sam3d-objects && pwd -P)"
export SAM3D_SRC="$SAM3D_WORK/src/sam-3d-objects"
export EXAMPLE_INPUT="$SAM3D_SRC/notebook/images/shutterstock_stylish_kidsroom_1640806567"
export MODEL_CONFIG="$SAM3D_WORK/checkpoints/hf-download/checkpoints/pipeline.yaml"
```

For a cheap input/provenance check, use the dedicated environment's Python. Choose
a new directory for the subsequent GPU run; validation directories are immutable too.

```bash
"$SAM3D_WORK/envs/sam3d-objects/bin/python" scripts/sam3d_objects/infer.py \
  --upstream "$SAM3D_SRC" --checkpoint "$MODEL_CONFIG" \
  --image "$EXAMPLE_INPUT/image.png" --mask "$EXAMPLE_INPUT/14.png" --mask-channel last \
  --object-id official-toy --seed 42 \
  --out "$SAM3D_PROJECT_ROOT/outputs/sam3d-objects/official-validate-001" \
  --validate-only
```

`validated_only` means paths, input dimensions/mask and provenance preparation
passed. It does not check weight loadability, CUDA, segmentation identity or quality.
Inspect the saved overlay yourself.

Submit from a persistent directory. Slurm writes `slurm-sam3d-JOBID.out` there;
the directory must exist before submission. The runtime variables above are
inherited by the batch job via the normal `sbatch` environment export.

```bash
sbatch scripts/slurm/sam3d_objects.sbatch \
  --checkpoint "$MODEL_CONFIG" \
  --image "$EXAMPLE_INPUT/image.png" --mask "$EXAMPLE_INPUT/14.png" --mask-channel last \
  --object-id official-toy --seed 42 --save-splat \
  --checkpoint-revision "$(cat "$SAM3D_WORK/logs/checkpoint_revision.txt")" \
  --out "$SAM3D_PROJECT_ROOT/outputs/sam3d-objects/official-gpu-001"
```

Replace the image/mask/object ID with one reviewed Office48 furniture instance for
the next experiment. Do not regenerate Pi3X references or render the whole room.

The batch defaults are `eecs442f26_class`, `spgpu`, one A40, four CPU cores, 32 GB
host RAM and two hours. Override Slurm options **before** the script filename, e.g.
`sbatch --time=01:00:00 scripts/slurm/sam3d_objects.sbatch ...`. Environment overrides
are `SAM3D_ENV`, `SAM3D_SRC`, `SAM3D_CONDA_MODULE`, `SAM3D_CUDA_MODULE` and
`SAM3D_CUDA_HOME`. These are machine configuration; do not commit personal paths.
The launcher uses `srun` and propagates the Python exit status. Disconnecting SSH
after successful `sbatch` submission does not stop the batch job.

```bash
squeue -u "$USER"
sacct -j JOBID --format=JobID,State,ExitCode,Elapsed,MaxRSS
tail -n 80 slurm-sam3d-JOBID.out
cat outputs/sam3d-objects/official-gpu-001/report.json
```

For direct execution within an existing GPU allocation, activate the dedicated
environment, load the validated toolkit **after** activation and run:

```bash
module load cuda/12.1.1
export CUDA_HOME=/sw/pkgs/arc/cuda/12.1.1
export PATH="$CUDA_HOME/bin:$PATH"
unset NVCC_PREPEND_FLAGS NVCC_APPEND_FLAGS
python -u scripts/sam3d_objects/infer.py \
  --upstream "$SAM3D_SRC" --cuda-home "$CUDA_HOME" \
  --checkpoint "$MODEL_CONFIG" \
  --image "$EXAMPLE_INPUT/image.png" --mask "$EXAMPLE_INPUT/14.png" --mask-channel last \
  --out "$SAM3D_PROJECT_ROOT/outputs/sam3d-objects/official-direct-001"
```

## Outputs and interpretation

| File | Meaning |
| --- | --- |
| `request.json` | Resolved arguments |
| `inputs/`, `inputs.json` | Original bytes, RGB/binary normalization, overlay and hashes |
| `checkpoint.json` | Config hash and weight-directory size/mtime inventory; optional claimed revision |
| `provenance.json`, `wrapper_snapshot.py`, `upstream_code/` | Code/runtime/package identities and notebook helper snapshot |
| `runtime/` | Actual adapted inference entry point and exact patch receipt |
| `object.glb` | Native exported mesh; no wrapper placement or scaling |
| `pose.json` | Native model rotation/translation/scale; not a Blender transform contract |
| `splat.ply` | Optional Gaussian splat, not a triangle mesh |
| `artifacts.json` | Output byte sizes and SHA256 |
| `report.json` | Status, stage, timing, GPU memory and explicit limitations |
| `error.txt` | Failure traceback when Python can catch the error |

Do not apply `pose.json` blindly to the GLB: audit native/exporter conventions
before aligning to AHa-3D. The wrapper does not replace furniture, import into
Blender, measure scale, run a geometric verifier or record visual acceptance.

Timing uses wall clock and CUDA synchronization around model load, inference and
export. Preparation and runtime imports are separate. End-to-end starts at wrapper
entry and includes input copying, provenance, model work, exports and artifact
hashing; it excludes Slurm queue time, shell/process startup and final report
serialization. First-use downloads/JIT compilation remain part of observed time;
this is not a warmed inference benchmark. Export timing depends on `--save-splat`.

Memory fields cover PyTorch allocated/reserved memory, not total process/device
memory (Kaolin, Warp and other allocators may be outside Torch). Stage peaks include
already resident weights and caches; they are not incremental allocations.

Python failures write `status=failed`, retain the failing stage and exit nonzero.
If Slurm kills the process for timeout/OOM, or the machine disappears, `report.json`
may remain `running`; use Slurm state/logs to identify interruption. No automatic
retry/resume, result caching or worker persistence is implemented in v1. Use a new
output directory for every retry and retain the failed one.

## Import an existing GLB into an AHa-3D scene

`import_blender.py` can run independently or through `run.sh import-scene` (see
[workflow instructions](WORKFLOW.md#import-a-generated-asset-into-an-existing-room)).
It reuses AHa-3D's semantic grouping helpers and does not run SAM3/SAM 3D.
Use an existing generated GLB and a saved room. Copy
`configs/sam3d_placement.example.json` to an experiment-specific JSON and supply
reviewed placement values. The example is identity placement, not a calibrated
Office48 cabinet pose.

```bash
blender --background --python-exit-code 1 \
  --python scripts/sam3d_objects/import_blender.py -- \
  --scene /absolute/path/room.blend \
  --glb /absolute/path/object.glb \
  --placement /absolute/path/placement.json \
  --object-id furniture/sam3d-cabinet-test \
  --out /absolute/path/new-import-run
```

When launching Windows Blender from WSL, convert **all** file arguments and the
script path with `wslpath -w`. Blender must be able to read the checkout and assets.

Placement schema 1 explicitly maps the coordinates **after Blender's glTF
import** into scene-world coordinates: `p_world = T @ R_XYZ @ S @ p_imported`.
Translation is in metres, Euler angles in degrees and scale is three positive
factors. Rotation/scaling pivot around the imported origin; no centering, floor
snapping, dimension fitting or native `pose.json` application is performed.
Scene unit scale must be 1. No canonical front direction is claimed automatically.
The importer preserves internal hierarchy and material assignments. Only static
mesh/empty GLBs are supported; animated/rigged imports are rejected.

`--object-id` is the scene's stable `instance_id`, which may differ from the SAM3
request ID. An existing ID is rejected unless `--replace` is explicit. Replacement
requires an existing static target, rejects nested semantic roots and articulated,
animated or constrained targets, and removes only that target hierarchy in the
new scene. Its old transform is recorded, **not inherited**. A supplied
`support_id` must identify another semantic root; otherwise replacement inherits
the target's support ID. Do not use static replacement for objects with external
driver/constraint references or independent controls.

Every run requires a new output directory and leaves the source scene untouched:

- `scene.blend`: new scene, reopened and checked for root transform, mesh hierarchy
  and material assignments.
- `semantics.json`: AHa-3D scene semantic inventory.
- `import_report.json`: input hashes, placement, bounds, timing, output hash and
  execution status; failures after initialization also write `error.txt`.

Existing relative asset paths are made absolute before saving so moving the blend
to the output directory does not break them. External dependencies are not packed;
this is not a portable scene bundle. Reopen checks do not prove texture appearance,
correct alignment, collision freedom or visual acceptance. Inspect source-camera
views and run AHa-3D's placement diagnostics before accepting a scene.

## Local checks

```bash
python3 -m unittest discover -s scripts/tests -v
bash -n scripts/slurm/sam3d_objects.sbatch
```

The tests use a fake runtime for control flow and output checks. They do not
validate real model quality, GPU performance, CUDA kernels or a live Slurm cluster.

For actual Blender checks with a small synthetic GLB (nested hierarchy, materials,
nonidentity placement, replacement, duplicate-ID rejection and source preservation):

```bash
blender --background --python-exit-code 1 \
  --python scripts/tests/blender_sam3d_import_smoke.py -- \
  --out /absolute/path/new-import-smoke
```
