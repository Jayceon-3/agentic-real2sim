"""Run the Blender-side suites when Blender is available (BLENDER_BIN or `blender` on PATH)."""
import os
from pathlib import Path
import shutil
import subprocess
import unittest

BLENDER = os.environ.get("BLENDER_BIN") or shutil.which("blender")
SUITES = sorted(Path(__file__).parent.glob("blender_*.py"))


@unittest.skipUnless(BLENDER, "Blender not found; set BLENDER_BIN")
class BlenderSuitesTest(unittest.TestCase):
    def test_suites(self):
        self.assertTrue(SUITES)
        for suite in SUITES:
            with self.subTest(suite=suite.name):
                done = subprocess.run([BLENDER, "-b", "--factory-startup", "--python", str(suite)],
                                      capture_output=True, text=True, timeout=300)
                self.assertEqual(done.returncode, 0, done.stdout[-4000:] + done.stderr[-4000:])
                self.assertIn("OK", done.stderr)


if __name__ == "__main__":
    unittest.main()
