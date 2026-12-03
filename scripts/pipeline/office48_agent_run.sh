#!/usr/bin/env bash
# One unattended Codex layout review of one Office48 object, under condition
# cond/select-repair (see scripts/pipeline/README.md and experiments/README.md).
# Usage: scripts/pipeline/office48_agent_run.sh PREPARED_DIR OBJECT_NAME [GIT_REF]
#   e.g. scripts/pipeline/office48_agent_run.sh outputs/pipeline/office48 chair
#
# PREPARED_DIR comes from office48_views.py. The script makes a fresh checkout
# exp-NNN, gives it the run's inputs, opens record EXP-NNN, checks isolation and
# runs Codex in the experiment container. The agent is given, for the one object:
#   scenes/office48/blender/office48_OBJECT_v1.blend              procedural candidate room
#   references/object_candidates/office48/OBJECT_ID/sam3d.blend   SAM 3D candidate room
#   references/object_masks/office48/OBJECT_ID/                   development-view masks only
#   references/object_views/office48/                             cameras and source frames
# Evaluation masks never enter the checkout. The prompt does not name the tools.
# Afterwards the checkout's runs/ and scenes/ are copied to the record's
# worktree_outputs/. The checkout is kept; delete it once the record is complete.
set -euo pipefail
PROJ="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd -P)"
PREP="$(cd -- "${1:?prepared directory from office48_views.py}" && pwd -P)"
NAME="${2:?manifest object name, e.g. chair}"
REF="${3:-cond/select-repair}"
SCENE_ID=office48
cd "$PROJ"

read -r OID PROCEDURAL SAM3D < <(python3 - "$PREP/manifest.json" "$NAME" <<'PY'
import json, sys
objects = {o["name"]: o for o in json.load(open(sys.argv[1]))["objects"]}
o = objects.get(sys.argv[2]) or sys.exit(f"no object {sys.argv[2]!r} in the manifest")
print(o["object_id"], o["candidates"]["procedural"], o["candidates"]["sam3d"])
PY
)

n=$(find "$PROJ/experiments" -maxdepth 1 -type d -name 'EXP-*' | wc -l)
NUM=$(printf '%03d' $((n + 1)))
WT_NAME="exp-$NUM"
WT="$PROJ/$WT_NAME"
[[ ! -e "$WT" ]] || { echo "$WT already exists" >&2; exit 1; }
scripts/make_exp_worktree.sh "$WT_NAME" "$REF"

CANDIDATE="scenes/$SCENE_ID/blender/${SCENE_ID}_${NAME}_v1.blend"
mkdir -p "$WT/$(dirname "$CANDIDATE")" "$WT/references/object_candidates/$SCENE_ID/$OID" \
         "$WT/references/object_masks/$SCENE_ID/$OID" "$WT/references/object_views"
cp "$PROCEDURAL" "$WT/$CANDIDATE"
cp "$SAM3D" "$WT/references/object_candidates/$SCENE_ID/$OID/sam3d.blend"
cp -r "$PREP/masks/$NAME/dev/." "$WT/references/object_masks/$SCENE_ID/$OID/"
cp -r "$PREP/views" "$WT/references/object_views/$SCENE_ID"

scripts/new_experiment.sh "$WT_NAME" "office48-$NAME-select-repair"
E="experiments/EXP-$NUM-office48-$NAME-select-repair"
cat > "$E/prompt.txt" <<PROMPT
The scene \`$SCENE_ID\` already has a saved layout candidate at $CANDIDATE. Do the layout review step for the object \`$OID\` only, following the blender-roomkit skill. Do not rerun the reconstruction or other stages. Report which commands you ran, what they returned, and which scene file you would carry forward.
PROMPT

IN=(--input scripts/pipeline --input scripts/repair --input scripts/geometric_verifier)
scripts/check_exp_isolation.sh "${IN[@]}" "$WT_NAME" > "$E/isolation_check.txt" 2>&1 \
  || { cat "$E/isolation_check.txt" >&2; exit 1; }

date -u +%FT%TZ > "$E/launch_utc.txt"
status=0
scripts/exp_container.sh --record "$E" "${IN[@]}" "$WT_NAME" \
  codex exec --dangerously-bypass-approvals-and-sandbox --json \
  -o "$HOME/.codex/last_message.txt" "$(cat "$E/prompt.txt")" \
  < /dev/null > "$E/codex.jsonl" 2> "$E/codex.stderr" || status=$?
date -u +%FT%TZ > "$E/end_utc.txt"
echo "$status" > "$E/exit.txt"

mapfile -t sessions < <(find "$E/codex-home/sessions" -name 'rollout-*.jsonl' 2>/dev/null | sort)
if (( ${#sessions[@]} )); then
  python3 scripts/codex_session_stats.py "${sessions[@]}" > "$E/session_stats.txt" 2>&1 || true
fi
mkdir -p "$E/worktree_outputs"
for d in runs scenes; do
  [[ -d "$WT/$d" ]] && cp -r "$WT/$d" "$E/worktree_outputs/$d"
done
echo "EXP-$NUM ($NAME): exit $status; record $E; checkout $WT"
exit "$status"
