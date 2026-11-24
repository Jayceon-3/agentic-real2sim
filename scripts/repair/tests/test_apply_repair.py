"""Run the Blender-side tests when Blender is available (BLENDER_BIN or `blender` on PATH)."""
import os
from pathlib import Path
import shutil
import subprocess
import unittest

BLENDER = os.environ.get("BLENDER_BIN") or shutil.which("blender")
SCRIPT = Path(__file__).with_name("blender_apply_repair.py")


@unittest.skipUnless(BLENDER, "Blender not found; set BLENDER_BIN")
class BlenderApplyRepairTest(unittest.TestCase):
    def test_blender_suite(self):
        done = subprocess.run([BLENDER, "-b", "--factory-startup", "--python", str(SCRIPT)],
                              capture_output=True, text=True, timeout=300)
        self.assertEqual(done.returncode, 0, done.stdout[-4000:] + done.stderr[-4000:])
        self.assertIn("OK", done.stderr)


if __name__ == "__main__":
    unittest.main()
