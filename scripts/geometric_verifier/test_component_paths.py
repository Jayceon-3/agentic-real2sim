"""Checkout portability and immutable historical metadata resolution."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import component_paths as paths


class ComponentPathTests(unittest.TestCase):
    def test_repository_root_follows_scripts_layout(self):
        self.assertEqual(paths.WORKSPACE, Path(__file__).resolve().parents[2])
        self.assertTrue((paths.WORKSPACE / "AGENTS.md").is_file())

    def test_outputs_are_scoped_to_configured_workspace(self):
        self.assertEqual(paths.ensure_output_path(paths.DEFAULT_OUTPUT), paths.DEFAULT_OUTPUT)
        with self.assertRaises(ValueError):
            paths.ensure_output_path(paths.WORKSPACE / "data/local/not-an-output")

    def test_historical_output_paths_resolve_without_rewriting_metadata(self):
        with tempfile.TemporaryDirectory(prefix=".test-path-", dir=paths.COMPONENT_DIR) as temporary:
            run = Path(temporary)
            file = run / "source_masks/000000.png"
            file.parent.mkdir()
            file.write_bytes(b"test-only fixture")
            metadata = run / "historical.json"
            original = b'{"path":"/old/workstation/verifier_outputs/exp002-v6-desk_front_1/source_masks/000000.png"}'
            metadata.write_bytes(original)
            resolved = paths.resolve_input_path(
                "/old/workstation/verifier_outputs/exp002-v6-desk_front_1/source_masks/000000.png",
                run_root=run,
            )
            self.assertEqual(resolved, file)
            self.assertEqual(metadata.read_bytes(), original)

    def test_historical_baseline_paths_use_configured_read_only_assets(self):
        with tempfile.TemporaryDirectory(prefix=".test-path-", dir=paths.COMPONENT_DIR) as temporary:
            baseline = Path(temporary)
            file = baseline / "alignment/cameras.json"
            file.parent.mkdir()
            file.write_text("{}")
            with patch.object(paths, "BASELINE", baseline):
                self.assertEqual(paths.resolve_input_path(
                    "/old/EXP-002-baseline-tum-office-auto/worktree_outputs/alignment/cameras.json"), file)

    def test_missing_input_is_not_fabricated(self):
        missing = paths.WORKSPACE / "data/local/missing-geometric-verifier.json"
        self.assertEqual(paths.resolve_input_path(missing), missing)
        self.assertFalse(missing.exists())

    def test_legacy_inventory_has_explicit_archive_and_run_roots(self):
        self.assertEqual(paths.inventory_path("EXP-003-baseline-tum-office-auto-r2/worktree_outputs/file.json"),
                         paths.ARCHIVE_ROOT / "EXP-003-baseline-tum-office-auto-r2/worktree_outputs/file.json")
        self.assertEqual(paths.inventory_path("verifier_outputs/exp002-v6-desk_front_1/source_masks/000000.png"),
                         paths.DEFAULT_OUTPUT / "source_masks/000000.png")


if __name__ == "__main__":
    unittest.main()
