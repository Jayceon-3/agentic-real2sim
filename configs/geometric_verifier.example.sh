# Copy to configs/geometric_verifier.local.sh and source from the repository root.
# Download/copy the existing team-shared EXP archives; do not rerun AHa-3D.
export GEOMETRIC_VERIFIER_ARCHIVE_ROOT="${GEOMETRIC_VERIFIER_ARCHIVE_ROOT:-$PWD/experiments}"
export GEOMETRIC_VERIFIER_BASELINE_ROOT="${GEOMETRIC_VERIFIER_BASELINE_ROOT:-$GEOMETRIC_VERIFIER_ARCHIVE_ROOT/EXP-002-baseline-tum-office-auto/worktree_outputs}"
export GEOMETRIC_VERIFIER_RUN_ROOT="${GEOMETRIC_VERIFIER_RUN_ROOT:-$PWD/outputs/geometric-verifier/exp002-v6-desk_front_1}"
export BLENDER_BIN="${BLENDER_BIN:-blender}"
