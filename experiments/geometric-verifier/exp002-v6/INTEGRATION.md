# Repository integration verification

Verified on 2026-11-30 in a fresh clone of the team repository, starting from
`42e885328d534c865bc03c709b7366e5890d567b`. Existing team scripts and the pinned
AHa-3D submodule were not changed. Python dependencies and Blender 5.3.0 were
already installed; no dependencies, model weights or GPU runtimes were installed.

## Executed checks

The archive and baseline environment variables pointed to the existing external
EXP-002 archive. `GEOMETRIC_VERIFIER_RUN_ROOT` selected the fresh clone's ignored
`outputs/geometric-verifier/exp002-v6-smoke/` directory. Machine-specific absolute
paths and full generated logs remain local.

```bash
python -B scripts/geometric_verifier/prepare_views.py
# Copy the two independent manual masks unchanged from the original run bundle.
"$BLENDER_BIN" --background --factory-startup --disable-autoexec \
  --python-exit-code 1 --python scripts/geometric_verifier/render_masks_blender.py \
  -- --frames 0,193 --self-test
python -B scripts/geometric_verifier/diagnose_masks.py
python -B scripts/geometric_verifier/score_iou.py
python -B scripts/geometric_verifier/inject_errors.py
python -B scripts/geometric_verifier/analyze_failures.py
GEOMETRIC_VERIFIER_BROWSER_TEST=1 python -B -m unittest discover \
  -s scripts/geometric_verifier -p 'test_*.py' -v
```

- 55 verifier tests passed with actual experiment artifacts and the optional
  Chrome annotation test enabled. This includes six new path-resolution tests.
- A separate default run without external-data configuration ran 44 tests,
  passing with three explicit skips: two artifact-dependent classes and the
  optional browser test. A dataset-free checkout can therefore run CPU fixtures.
- Source extraction preserved exact original RGB bytes for both frames. Copied
  manual masks and freshly rendered baseline masks also match original bytes.
- The two real-source IoUs remain 0.7486889225693094 and 0.7659265708895661;
  mean IoU is 0.7573077467294378 and pooled IoU is 0.7548380973745287.
- All 15 configurations, both reference protocols, all per-view metrics and all
  aggregate metrics match the completed Stage 4 experiment exactly. The 60 CPU
  view renders include repeated renders. All repeats and identity cases match
  expected PNG bytes, and all six components move together with fixed cameras.
- Stage 5 again reports 13 unique geometries and 26 schema-valid feedback records.
  Real-source quality remains uncertain without independent acceptance labels.
- All 12 selected evidence files match their manifest hashes and their original
  files byte-for-byte. The original Stage 5 inventory's 134 prior files still
  match their recorded hashes; the original project Git worktree remains clean.

The independent team-script regression command was also executed:

```bash
python -B -m unittest discover -s scripts/tests -v
TMPDIR=/private/tmp python -B -m unittest discover -s scripts/tests -v
```

The first run had 10 failures from existing SAM3D fake-runtime CUDA-path assertions:
macOS's temporary-directory alias and its resolved physical path differed as
strings. With a canonical temporary root, all 39 tests passed. No team SAM3D code
was changed. These tests use fixtures, not model inference or GPU validation.

No original reconstruction, source annotations, camera parameters or historical
experiment records were edited. No original AHa-3D agent, Pi3X, SAM3 or SAM 3D
Objects pipeline was run. Full-inventory archive auditing was not repeated in the
new smoke bundle; preserved original hashes and the targeted regression checks
above are the scope of this integration verification.
