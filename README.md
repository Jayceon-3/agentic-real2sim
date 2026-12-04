# Agentic Real2Sim

EECS 442 course project: verification-guided tool selection for indoor reconstruction.

We study how an agent selects and validates reconstruction tools to turn indoor
videos into editable simulation scenes.

## Current milestone

Reproduce the original AHa-3D static reconstruction baseline on one indoor RGB
video. Preserve the original modeling and verification workflow before introducing
new reconstruction tools or decision policies.

Baseline outputs should include an editable Blender scene, matched source-view
comparisons, verification and repair records, and run configuration and cost logs.
Generating reference geometry alone does not complete the baseline: an agent must
still construct and refine the Blender scene.

## Getting started

Clone this repository with its pinned upstream dependency:

```bash
git clone --recurse-submodules git@github.com:Jayceon-3/agentic-real2sim.git
cd agentic-real2sim
```

For an existing clone:

```bash
git submodule update --init --recursive
```

Follow [AHa-3D setup](third_party/aha-3d/docs/SETUP.md) and the
[static reference guide](third_party/aha-3d/docs/PI3X_GEOMETRY_REFERENCE.md).
Inspect the Static installation plan from the upstream repository root:

```bash
cd third_party/aha-3d
bash tools/setup.sh --level static --plan
```

The installation plan does not install the environment. Completed experiment
results are documented below; a new machine still needs model weights and a
compatible Blender installation prepared separately. The original
scene-authoring workflow also requires a configured agent; record its model and
instructions for each experiment.

## Repository structure

```text
configs/         Experiment configurations
scripts/         Office48 baseline scripts, SAM 3D Objects wrapper, Slurm launcher and unattended-run scripts
docker/          Container image for unattended agent runs
prompts/         Versioned agent instructions
experiments/     Small run records and observations
data/            Data acquisition and provenance instructions
third_party/aha-3d/  Upstream baseline pinned as a Git submodule
```

## Task map

| Task | Topic | Code | Results |
| --- | --- | --- | --- |
| 1 | SAM 3D Objects as an asset tool; Office48 A/B | [scripts/sam3d_objects/](scripts/sam3d_objects/README.md) | [A/B pipeline](docs/STATIC_AB_PIPELINE.md), [progress summary](docs/SAM3D_OBJECTS_PROGRESS.md) |
| 2 | Geometric (silhouette) verifier | [scripts/geometric_verifier/](scripts/geometric_verifier/README.md) | [EXP-002 v6](experiments/geometric-verifier/exp002-v6/README.md) |
| 3 | Source-frame selection | [experiments/task3_frame_selection/](experiments/task3_frame_selection/README.md) | [report](experiments/task3_frame_selection/REPORT.md) |
| 4 | Scale and placement audit | [scripts/audit_blender_placement.py](scripts/audit_blender_placement.py), [scripts/eval_pi3x_tum_ate.py](scripts/eval_pi3x_tum_ate.py) | [Task 4 scale audit](experiments/task4-scale-audit/README.md) |
| 5 | Verifier-guided repair loop | [scripts/repair/](scripts/repair/README.md) | [repair README](scripts/repair/README.md) |
| All | Integrated selection, repair and main comparison | [scripts/pipeline/](scripts/pipeline/README.md) | [pipeline README](scripts/pipeline/README.md#office48-result) |

## Experiment records

For the complete static-object A/B process, start with the
[procedural A / SAM 3D B pipeline guide](docs/STATIC_AB_PIPELINE.md). It connects
shared input freezing, both asset routes, Blender import/alignment, scene review
and freeze, fixed-view evaluation, and the five-object handoff, with attributed
links to the upstream AHa-3D agent conventions and individual experiment guides.

Task 2's CPU silhouette verifier reuses existing AHa-3D scenes without running
reconstruction or GPU inference. See the [geometric verifier guide](scripts/geometric_verifier/README.md)
and [EXP-002 v6 development results](experiments/geometric-verifier/exp002-v6/README.md).
Its code, portable configuration and compact evidence are tracked; source archives
and generated outputs remain in ignored local storage.

For the SAM 3D Objects integration timeline, measured performance, limitations
and report/presentation material, see the
[SAM 3D Objects progress summary](docs/SAM3D_OBJECTS_PROGRESS.md).

The experimental SAM 3D Objects adapter is documented in the
[run guide](scripts/sam3d_objects/README.md). It supports one image/mask request,
native GLB export, provenance and phase timing, with a Great Lakes batch launcher.
See the [script map](scripts/README.md) for the existing Office48 entry points.
This route is separate from the pinned AHa-3D static baseline.

Unattended agent runs (`EXP-NNN` records, shared via the team Google Drive)
follow the protocol in [experiments/README.md](experiments/README.md): a frozen `exp-*`
worktree of the submodule, an auto-generated record, a Docker container with no
human approvals, and token/cost accounting. Build the image once with
`docker build --build-arg USERNAME=$(id -un) --build-arg USER_UID=$(id -u) -t aha3d-exp:latest docker/`.

For each run, record the project and AHa-3D commits, input video checksum and
frame/time mapping, agent model and prompt, environment and GPU, runtime and
available cost information, manual interventions, verification results, and
artifact locations. Retain failures and unresolved reconstruction errors.

Use RGB as the baseline reconstruction input. If RGB-D data is used, keep
ground-truth depth and poses separate for explicitly documented evaluation.

## Local data and generated artifacts

Keep source videos in `data/local/`, generated results in `outputs/`, and model
weights in ignored storage such as `checkpoints/` or the upstream runtime cache.
Document acquisition instructions and artifact locations rather than committing
large files. Store machine-specific paths in ignored `*.local.yaml` files; never
commit credentials.

## Upstream

- [AHa-3D repository](https://github.com/KevinXu02/aha-3d)
- [AHa-3D project page](https://kevinxu02.github.io/real2sim-indoor-site/)

The submodule retains upstream source and license files. Changes to its pinned
revision should be deliberate and recorded in experiment metadata.
