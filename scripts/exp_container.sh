#!/usr/bin/env bash
# Run a command inside the experiment container, with one exp-* checkout writable.
# Usage: scripts/exp_container.sh [--record DIR] [--input PATH]... WORKTREE_NAME [COMMAND...]
#   e.g. scripts/exp_container.sh exp-baseline bash
#        scripts/exp_container.sh --record experiments/EXP-007-x \
#            --input scripts/repair --input scripts/geometric_verifier exp-baseline \
#            codex exec --dangerously-bypass-approvals-and-sandbox "..."
#
# Build the image once: docker build --build-arg USERNAME=$(id -un) --build-arg USER_UID=$(id -u) -t aha3d-exp:latest docker/
# The checkout must come from scripts/make_exp_worktree.sh (a standalone clone of
# one commit); the dev checkout and its git history are not mounted.
# Writable inside the container: the chosen checkout, a fresh Codex home and the
# Hugging Face cache. Everything else that is mounted is
# read-only; the rest of the host filesystem is not visible at all.
#
# Inputs: nothing from this repository's outputs/, data/ or scripts/ is mounted
# unless named with --input (a file or folder, relative to the repository root or
# absolute). Each one is mounted read-only at its own path. Name tools the
# condition's skills call, such as scripts/repair, and the run's input data.
#
# Codex home: the run gets a new one at RECORD/codex-home (default: a new folder
# under outputs/exp-container/), holding only auth.json and the model settings of
# the host's ~/.codex/config.toml. Earlier sessions, history, memories, rules and
# project trust entries stay on the host. This run's sessions and the measurement
# shim's log are written there. A refreshed auth.json is copied back afterwards,
# and the run's copy is deleted.
# The measurement shim (experiments/bin) is first on PATH.
set -euo pipefail
PROJ="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
REC=""
inputs=()
while [[ "${1:-}" == --* ]]; do
  case "$1" in
    --record) REC="${2:?--record needs a directory}"; shift 2 ;;
    --input) inputs+=("${2:?--input needs a path}"); shift 2 ;;
    *) echo "Unknown option $1" >&2; exit 2 ;;
  esac
done
NAME="${1:?worktree name, e.g. exp-baseline}"; shift
WT="$PROJ/$NAME"
[[ -d "$WT" && "$NAME" == exp-* ]] || { echo "No exp-* checkout at $WT" >&2; exit 1; }
[[ -d "$WT/.git" ]] || { echo "$WT is a git worktree of the dev checkout, which would expose other conditions; recreate it with scripts/make_exp_worktree.sh" >&2; exit 1; }
H="$HOME"
NVM_BIN="$(dirname -- "$(command -v codex)")"
NVM_ROOT="$(cd -- "$NVM_BIN/../.." && pwd -P)"
BLENDER_DIR="$(dirname -- "$(source "$WT/kimodo_blender/env.local.sh" && echo "$BLENDER_BIN")")"
IMAGE="${EXP_IMAGE:-aha3d-exp:latest}"

# Run records and Codex state are never inputs: they describe other runs.
extra=()
for p in "${inputs[@]}"; do
  [[ "$p" == /* ]] || p="$PROJ/$p"
  [[ -e "$p" ]] || { echo "Input $p does not exist" >&2; exit 1; }
  p="$(readlink -f -- "$p")"
  case "$p/" in
    "$PROJ/"|"$PROJ/experiments/"|"$PROJ/experiments/EXP-"*|"$PROJ/outputs/exp-container/"*|"$H/.codex/"*)
      echo "Refusing input $p: it holds records of other runs" >&2; exit 1 ;;
  esac
  extra+=(-v "$p:$p:ro")
  echo "Input (read-only): $p" >&2
done

# Fresh Codex home for this run.
[[ -n "$REC" ]] || REC="$PROJ/outputs/exp-container/$(date -u +%Y%m%dT%H%M%SZ)-$NAME"
mkdir -p "$REC"
REC="$(cd -- "$REC" && pwd -P)"
CH="$REC/codex-home"
[[ ! -e "$CH" ]] || { echo "$CH exists; use a new --record directory" >&2; exit 1; }
mkdir -p "$CH"
finish() {
  # Keep the host login valid if Codex refreshed its token during the run.
  if [[ -f "$CH/auth.json" ]] && ! cmp -s "$CH/auth.json" "$H/.codex/auth.json"; then
    if [[ "$(sha256sum "$H/.codex/auth.json" | cut -d' ' -f1)" == "$auth_at_start" ]]; then
      cp "$CH/auth.json" "$H/.codex/auth.json"
    else
      echo "Warning: ~/.codex/auth.json changed on the host during the run; kept the host copy." >&2
    fi
  fi
  # The record is shared with the team; it must not carry the login token.
  rm -f "$CH/auth.json"
  echo "Codex home of this run: $CH" >&2
}
auth_at_start="$(sha256sum "$H/.codex/auth.json" | cut -d' ' -f1)"
trap finish EXIT  # also when the run is interrupted
cp "$H/.codex/auth.json" "$CH/auth.json"
# Top-level settings only (model, reasoning effort, ...); tables such as
# [projects."..."] and [tui] are left out.
awk '/^\[/{exit} /^[A-Za-z_][A-Za-z0-9_]* *=/' "$H/.codex/config.toml" > "$CH/config.toml"

tty=(); [[ -t 0 && -t 1 ]] && tty=(-it)
# The checkout's .runtime and external/* are symlinks to the shared install;
# mount their real targets read-only at the same paths.
for link in "$WT/.runtime" "$WT"/external/*; do
  if [[ -L "$link" ]]; then
    real="$(readlink -f -- "$link")"
    [[ -e "$real" ]] && extra+=(-v "$real:$real:ro")
  fi
done
# seccomp/apparmor unconfined: AHa-3D's image reviewer runs a nested
# `codex exec --sandbox read-only`, whose bubblewrap sandbox needs to create user
# namespaces, which Docker's default profiles block. Isolation still comes from the mounts.
status=0
docker run --rm "${tty[@]}" --gpus all --init \
  --security-opt seccomp=unconfined --security-opt apparmor=unconfined \
  --user "$(id -u):$(id -g)" --hostname aha3d-exp \
  -e HOME="$H" -e TERM="${TERM:-xterm}" \
  -e PATH="$PROJ/experiments/bin:$NVM_BIN:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin" \
  -e CODEX_SHIM_LOG="$H/.codex/shim.log" \
  -v "$WT:$WT" \
  -v "$PROJ/experiments/bin:$PROJ/experiments/bin:ro" \
  "${extra[@]}" \
  -v "$BLENDER_DIR:$BLENDER_DIR:ro" \
  -v "$H/.local/share/uv:$H/.local/share/uv:ro" \
  -v "$NVM_ROOT:$NVM_ROOT:ro" \
  -v "$CH:$H/.codex" \
  -v "$H/.cache/huggingface:$H/.cache/huggingface" \
  -w "$WT" "$IMAGE" "${@:-bash}" || status=$?
exit "$status"
