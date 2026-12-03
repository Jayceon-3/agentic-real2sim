# Historical shared preparation source snapshot

These scripts/annotations were copied byte-for-byte from
`outputs/sam3d-structure-complexity/preparation-001/source/` after the experiment.
They document source frame selection, manually specified/refined source masks,
target-removed templates, manifest/packet preparation and validation. The archive
manifest records original relative paths and source SHA256 identities.

These are historical scripts, not a portable CLI. Their `__file__`-relative roots
and hardcoded output names assume the original output layout. Do not execute
these archived copies in place or overwrite any existing frozen preparation.
Reproduction in a separate workspace needs the original source video, camera,
Office48 baseline room and expected output layout. Native source/binary assets,
RGB/masks and environments are distributed separately. The maintained reusable
validator is `../../prepare_common.py`; launch/procedure docs are in the study root.

Original generated data and research annotations are not rewritten by this
archive. A/B generation and alignment were not rerun while preparing commits.
