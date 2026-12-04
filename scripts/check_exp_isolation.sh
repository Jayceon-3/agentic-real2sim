#!/usr/bin/env bash
# Check, from inside the experiment container, that a run can see only what it
# should. Run it before each experiment with the same --input list as the run.
# Usage: scripts/check_exp_isolation.sh [--input PATH]... WORKTREE_NAME
#   e.g. scripts/check_exp_isolation.sh --input scripts/repair exp-a
# Exits non-zero and lists every finding if anything leaks. The probe writes one
# temporary file in the checkout and removes it; its Codex home goes to a new
# folder under outputs/exp-container/.
set -euo pipefail
PROJ="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
args=(); inputs=()
while [[ "${1:-}" == --input ]]; do
  p="${2:?--input needs a path}"; args+=(--input "$p"); shift 2
  [[ "$p" == /* ]] || p="$PROJ/$p"
  inputs+=("$(readlink -f -- "$p")")
done
NAME="${1:?worktree name, e.g. exp-a}"

read -r -d '' PROBE <<'EOF' || true
set -u
PROJ="$1"; WT="$2"; shift 2
fail=0
bad() { echo "LEAK: $*"; fail=1; }

# 1. Git: one commit, no refs, no remote.
n="$(git rev-list --all 2>/dev/null | wc -l)"
[[ "$n" == 1 ]] || bad "git history has $n commits"
refs="$(git for-each-ref --format='%(refname)')"
[[ -z "$refs" ]] || bad "git refs: $(echo $refs)"
[[ -z "$(git remote)" ]] || bad "git remotes: $(git remote)"

# 2. Codex home: fresh, no earlier sessions, history, memories or trust entries.
extra_codex="$(ls -A "$HOME/.codex" | grep -vxE 'auth.json|config.toml' || true)"
[[ -z "$extra_codex" ]] || bad "Codex home holds: $(echo $extra_codex)"
grep -q '^\[' "$HOME/.codex/config.toml" && bad "Codex config has tables (e.g. project trust entries)"

# 3. Files of this repository outside the checkout, the shim and declared inputs.
prune=(-path "$WT" -o -path "$PROJ/experiments/bin")
for p in "$@"; do prune+=(-o -path "$p"); done
leaked="$(find "$PROJ" \( "${prune[@]}" \) -prune -o -type f -print 2>/dev/null | head -20)"
[[ -z "$leaked" ]] || bad "files outside the checkout and inputs:"$'\n'"$leaked"
# Next to the repository, only the shared runtimes may appear.
leaked="$(find "$(dirname "$PROJ")" \( -path "$PROJ" -o -path '*/.runtime' -o -path '*/external' \) -prune -o -type f -print 2>/dev/null | head -20)"
[[ -z "$leaked" ]] || bad "files next to the repository:"$'\n'"$leaked"
[[ ! -e /mnt/c ]] || bad "/mnt/c is visible"

# 4. Only the checkout is writable among project paths.
probe="$WT/.isolation-probe"
touch "$probe" 2>/dev/null && rm -f "$probe" || bad "checkout is not writable"
for p in "$PROJ/experiments/bin" "$@"; do
  [[ -d "$p" ]] || p="$(dirname "$p")"
  if touch "$p/.isolation-probe" 2>/dev/null; then rm -f "$p/.isolation-probe"; bad "$p is writable"; fi
done

# 5. The hostname does not name the condition.
[[ "$(hostname)" == aha3d-exp ]] || bad "hostname is $(hostname)"

[[ $fail == 0 ]] && echo "ISOLATION OK"
exit $fail
EOF

exec "$PROJ/scripts/exp_container.sh" "${args[@]}" "$NAME" \
  bash -c "$PROBE" probe "$PROJ" "$PROJ/$NAME" "${inputs[@]}"
