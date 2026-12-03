#!/usr/bin/env bash
# Create a frozen experiment checkout of aha-3d at a given commit/tag.
# Usage: scripts/make_exp_worktree.sh NAME GIT_REF
#   e.g. scripts/make_exp_worktree.sh exp-baseline 82f4b11
#        scripts/make_exp_worktree.sh exp-a cond/select-repair
#
# The checkout is a standalone repository holding only that one commit: no other
# branches, tags, history or remote, and no link back to the dev checkout
# (third_party/aha-3d), so an agent working in it cannot see other conditions.
# Choose a NAME that does not describe the condition; the agent sees its path.
# Heavy model runtimes are shared through symlinks to their real locations; the
# reference videos are copied (not linked) so each experiment's inputs stay fixed.
set -euo pipefail
PROJ="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
DEV="$PROJ/third_party/aha-3d"
NAME="${1:?experiment checkout name, e.g. exp-baseline}"
REF="${2:?git ref (tag/commit) to freeze, e.g. 82f4b11}"
WT="$PROJ/$NAME"
[[ "$NAME" == exp-* ]] || { echo "NAME must start with exp-" >&2; exit 1; }
SHA="$(git -C "$DEV" rev-parse --verify "$REF^{commit}")"

if [[ -e "$WT" ]]; then
  [[ -d "$WT/.git" ]] || { echo "$WT exists but is not a standalone checkout (an old git worktree?); choose a new NAME" >&2; exit 1; }
  [[ "$(git -C "$WT" rev-parse HEAD)" == "$SHA" ]] || { echo "$WT exists at another commit" >&2; exit 1; }
else
  git init -q "$WT"
  git -C "$WT" fetch -q --depth 1 --no-tags "file://$DEV" "$SHA"
  git -C "$WT" checkout -q --detach FETCH_HEAD
  rm -f "$WT/.git/FETCH_HEAD"
fi

# A symlinked .runtime is not matched by the repo's `.runtime/` (directory-only) ignore rule.
grep -qxF '/.runtime' "$WT/.git/info/exclude" 2>/dev/null || echo '/.runtime' >> "$WT/.git/info/exclude"

# Link runtimes to their real locations, and rewrite the machine paths in
# env.local.sh the same way, so nothing inside the checkout points at the dev checkout.
cp "$DEV/kimodo_blender/env.local.sh" "$WT/kimodo_blender/env.local.sh"
link_real() {  # link_real RELATIVE_PATH
  local real
  real="$(readlink -f -- "$DEV/$1")"
  [[ -e "$real" ]] || return 0
  ln -sfn "$real" "$WT/$1"
  sed -i "s|$DEV/$1|$real|g" "$WT/kimodo_blender/env.local.sh"
}
link_real .runtime
mkdir -p "$WT/external"
for repo in Pi3 sam3; do
  link_real "external/$repo"
done
if grep -qF "$DEV" "$WT/kimodo_blender/env.local.sh"; then
  echo "env.local.sh still refers to $DEV:" >&2
  grep -nF "$DEV" "$WT/kimodo_blender/env.local.sh" >&2
  exit 1
fi
mkdir -p "$WT/references"
cp -n "$DEV"/references/tum_* "$WT/references/" 2>/dev/null || true

# Both runtimes have aha3d installed editable from elsewhere; env.sh puts this
# checkout's src first on PYTHONPATH. Verify that the frozen code wins.
got="$(cd "$WT" && source kimodo_blender/env.sh && python -c 'import aha3d, pathlib; print(pathlib.Path(aha3d.__file__).resolve().parents[2])')"
[[ "$got" == "$WT" ]] || { echo "aha3d resolves to $got, not $WT" >&2; exit 1; }
mesh="$(cd "$WT" && source kimodo_blender/env.sh && "$PI3X_MESH_PY" -c 'import aha3d, pathlib; print(pathlib.Path(aha3d.__file__).resolve().parents[2])')"
[[ "$mesh" == "$WT" ]] || { echo "mesh env aha3d resolves to $mesh, not $WT" >&2; exit 1; }

echo "Ready: $WT at ${SHA:0:7} ($REF; aha3d imports from this checkout)"
git -C "$WT" status --short
