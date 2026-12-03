# Measured fresh procedural operator-chair asset authoring

Create the target operator chair from the attached generation RGB/mask, the
input-metadata.json and shared-priors.json files in this task directory. The
physical target is furniture/chair-operator, Office48 frame 225. Use the supplied
numeric bounds as uncertain shared layout/size priors, not ground-truth shape.
The mask is visible-only. Infer necessary unseen parts conservatively and report
the inference. Do not build the desk, room or occluding objects.

This is fresh procedural A in a paired asset-production cost supplement. You
have one isolated task, with a 20-minute outer ceiling. Finish when the asset is
ready; do not use the entire budget unnecessarily or deliberately simplify the
baseline to favor another route. Use normal source-based code/inspection repair
within the budget. Preserve failed drafts via the supplied launcher.

Evidence and tool boundaries:

- Only read this task directory, attached images and generic Blender/Python
  documentation/help as needed. Do not read parent/project directories, other
  agent sessions, previous target builders/assets, B meshes, scores or any
  alignment/evaluation images. Do not search catalogs or use image-to-3D tools.
- Use standard bpy mesh primitives, curves, lofts, modifiers and materials.
  No external target assets, network downloads, package installation, subagents
  or extra model/API clients. A new conversation does not grant access to old work.
- Read task.json for the exact Blender executable. The generic run_build.py
  handles WSL/Windows path conversion. Do not modify task.json, run_build.py,
  source images or metadata. Keep all work under this directory.
- Avoid shell heredocs: use apply_patch/file editing or python3 -c instead.

Write build.py. It runs inside Blender in an empty scene and receives an absolute
output directory after '-- --out'. Parse that argument with argparse after the
Blender '--'. Build one complete semantic chair hierarchy, Z up, with an intended
front of local -Y and support at local min-Z=0. Record this convention; no scene
placement or room import is allowed. Give the root object_id='furniture/chair-operator'.

Use source-supported seat/back/arms/base details rather than a generic box if
they are observable. Retain editable primitives/modifiers in asset.blend and
export an evaluated object.glb using Blender's GLB exporter. Include materials;
colors are an initial approximation, not a texture benchmark. Save both files
inside the provided output directory. Remove default cameras/lights from the
asset export. Check nonempty finite geometry and report uncertain hidden parts.

Run `python3 run_build.py` to execute each draft. It creates a new builds/attempt-NNN
directory and saves the exact builder and tool log; never delete or overwrite
earlier attempts. Inspect native drafts if useful; you may render/view images
inside this directory, using source-only evidence. Account for every tool call
within this same task. No alignment or source-camera scoring is permitted.

When a usable draft has exported successfully, select that attempt and return
the structured final response. Set status='completed' only when asset.blend and
object.glb actually exist and normal generation-stage checks succeeded. Use
selected_attempt='builds/attempt-NNN'. Keep the response concise. If you cannot
finish within the cap, report failed with the actual limitation; do not invent
artifacts or claim physical acceptance. Final six-view technical inspection and
independent native review use the same separate procedure as B after this task.
