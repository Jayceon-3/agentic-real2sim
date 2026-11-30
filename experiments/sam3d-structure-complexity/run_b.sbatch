#!/bin/bash
#SBATCH --job-name=structure-sam3d-b
#SBATCH --account=eecs442f26_class
#SBATCH --partition=spgpu
#SBATCH --gres=gpu:a40:1
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=4
#SBATCH --mem=32G
#SBATCH --time=07:00:00
#SBATCH --output=slurm-structure-sam3d-b-%j.out
set -eo pipefail
: "${SAM3D_PROJECT_ROOT:?Export SAM3D_PROJECT_ROOT before submission}"
: "${STRUCT_B_BUNDLE:?Export STRUCT_B_BUNDLE before submission}"
cd "$SAM3D_PROJECT_ROOT"
source scripts/sam3d_objects/env.sh
exec srun "$SAM3D_ENV/bin/python" -u "$STRUCT_B_BUNDLE/code/run_b.py" \
  --bundle "$STRUCT_B_BUNDLE" --project-root "$SAM3D_PROJECT_ROOT" \
  --upstream "$SAM3D_SRC" --checkpoint "$MODEL_CONFIG" \
  --cuda-home "$SAM3D_CUDA_HOME" "$@"
