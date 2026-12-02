# Operator-chair B asset-production dispatch

This is a measured B preparation task in a paired procedural-versus-SAM asset
production experiment. Use only the attached generation RGB/mask and the four
files in the current directory: rgb.png, mask.png, input-metadata.json and
shared-priors.json. Do not read parent directories, historical assets/builders,
earlier scores, alignment/evaluation views or other agent conversations. Do not
spawn subagents or make additional model/API calls. Do not modify any file.

The predefined route is SAM 3D Objects, seed 42, exactly one request for
furniture/chair-operator. The source frame is 225 and both images must be native
1280 x 720. Inspect the attached source/mask for target identity and use at most
one read-only tool call to read the two JSON files and check image dimensions
and binary mask values. Use the existing frozen numeric priors without inventing
measurements. The mask marks the visible target, not an amodal object.

Return a short JSON dispatch decision with keys ready, object_id, source_frame,
seed, identity_note and limitations. A ready decision confirms only the prepared
request, not the quality of a generated asset. If a supplied input is invalid,
set ready=false and explain; do not repair the mask or select another frame/seed.

Do not launch SAM locally, submit jobs, open a room, align, render evaluation
views or invent generation results. GPU execution is a separately recorded fixed
tool phase on Great Lakes. Later native-asset review is also a separate measured
phase and is not included in this dispatch receipt. Keep the response concise.
