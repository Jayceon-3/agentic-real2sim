"""Tests of select_asset.py.

The end-to-end test needs numpy, Pillow, Blender (BLENDER_BIN) and the EXP-002
archive (GEOMETRIC_VERIFIER_BASELINE_ROOT).
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

PIPELINE = Path(__file__).resolve().parents[1]
REPAIR = PIPELINE.parent / "repair"
sys.path.insert(0, str(PIPELINE))
import select_asset  # noqa: E402

try:
    import numpy  # noqa: F401
    import PIL  # noqa: F401
    HAVE_IMAGING = True
except ImportError:  # pragma: no cover
    HAVE_IMAGING = False

BLENDER = os.environ.get("BLENDER_BIN") or shutil.which("blender")
BASELINE = os.environ.get("GEOMETRIC_VERIFIER_BASELINE_ROOT")
SCENE = Path(BASELINE or ".") / "scenes/tum_office/blender/whitebox_v6.blend"


class ChooseTest(unittest.TestCase):
    def test_highest_score_wins_with_margin(self):
        name, margin = select_asset.choose([("procedural", 0.60), ("sam3d", 0.75)])
        self.assertEqual(name, "sam3d")
        self.assertAlmostEqual(margin, 0.15)

    def test_tie_goes_to_first_listed(self):
        self.assertEqual(select_asset.choose([("procedural", 0.7), ("sam3d", 0.7)]), ("procedural", 0.0))
        self.assertEqual(select_asset.choose([("sam3d", 0.7), ("procedural", 0.7)])[0], "sam3d")

    def test_unscored_candidates_are_never_selected(self):
        self.assertEqual(select_asset.choose([("procedural", None), ("sam3d", 0.1)]), ("sam3d", None))
        with self.assertRaises(ValueError):
            select_asset.choose([("procedural", None), ("sam3d", None)])

    def test_margin_is_against_the_best_other(self):
        name, margin = select_asset.choose([("a", 0.5), ("b", 0.9), ("c", 0.8)])
        self.assertEqual(name, "b")
        self.assertAlmostEqual(margin, 0.1)


class ParseTest(unittest.TestCase):
    def test_named_candidates_keep_their_order(self):
        self.assertEqual(select_asset.parse_candidates(["procedural=a.blend", "sam3d=dir/b=1.blend"]),
                         [("procedural", Path("a.blend")), ("sam3d", Path("dir/b=1.blend"))])

    def test_bad_candidates_are_rejected(self):
        for items in (["a=x.blend"], ["a=x.blend", "a=y.blend"], ["a=x.blend", "y.blend"],
                      ["a=x.blend", "../b=y.blend"], ["a=x.blend", "prepared=y.blend"], ["a=x.blend", "b="]):
            with self.assertRaises(ValueError, msg=items):
                select_asset.parse_candidates(items)


class InputTest(unittest.TestCase):
    def test_missing_masks_scene_and_existing_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "ref").mkdir()
            scene = tmp / "a.blend"
            scene.write_bytes(b"")
            candidates = [("a", scene), ("b", scene)]
            with self.assertRaisesRegex(ValueError, "no reference masks"):
                select_asset.select(candidates, "desk", tmp / "ref", tmp / "out")
            (tmp / "ref" / "000003.png").write_bytes(b"")
            with self.assertRaisesRegex(ValueError, "no scene"):
                select_asset.select([("a", scene), ("b", tmp / "none.blend")], "desk", tmp / "ref", tmp / "out")
            views = tmp / "views"
            views.mkdir()
            (views / "views.json").write_text(json.dumps({"views": [{"source_frame": 9}]}))
            with self.assertRaisesRegex(ValueError, "not among the prepared views"):
                select_asset.select(candidates, "desk", tmp / "ref", tmp / "out", views=views)
            (views / "views.json").write_text(json.dumps({"views": [{"source_frame": 3}]}))
            with self.assertRaisesRegex(ValueError, "already exists"):
                select_asset.select(candidates, "desk", tmp / "ref", tmp, views=views)
            self.assertEqual(select_asset.main(["--object-id", "desk", "--candidate", "a=x.blend",
                                                "--reference", str(tmp / "ref"), "--out", str(tmp / "o")]), 1)


@unittest.skipUnless(HAVE_IMAGING and BLENDER and BASELINE and SCENE.is_file(),
                     "needs numpy, Pillow, Blender (BLENDER_BIN) and GEOMETRIC_VERIFIER_BASELINE_ROOT")
class RealSceneTest(unittest.TestCase):
    def test_selects_the_scene_that_matches_the_masks(self):
        import silhouette_verifier as sv
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            reference = sv.SilhouetteVerifier(BLENDER, tmp / "prepared").render(SCENE, tmp / "reference")
            plan = tmp / "plan.json"
            plan.write_text(json.dumps({"actions": [
                {"object_id": "desk_front_1", "type": "scale", "applied": [1.08] * 3}]}))
            subprocess.run([BLENDER, "-b", str(SCENE), "--python", str(REPAIR / "apply_repair.py"),
                            "--", "--plan", str(plan), "--out", str(tmp / "big")],
                           check=True, capture_output=True)
            hidden = tmp / "hidden.blend"  # the desk exists but is not rendered: cannot be scored
            subprocess.run([BLENDER, "-b", str(SCENE), "--python-expr", (
                "import bpy, sys\n"
                "root = [o for o in bpy.context.scene.objects if o.get('instance_id') == 'desk_front_1'][0]\n"
                "for o in [root, *root.children_recursive]: o.hide_render = True\n"
                "bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])\n"), "--", str(hidden)],
                check=True, capture_output=True)

            # The worse candidate is listed first, so order does not decide.
            report = select_asset.select(
                [("big", tmp / "big" / "room.blend"), ("hidden", hidden), ("clean", SCENE)],
                "desk_front_1", reference, tmp / "out", views=tmp / "prepared", blender=BLENDER)
            self.assertEqual(report["selected"], "clean")
            self.assertEqual(report["selected_scene"], str(SCENE.resolve()))
            big, gone, clean = report["candidates"]
            self.assertEqual(clean["score"], 1.0)
            self.assertLess(big["score"], 0.8)
            self.assertAlmostEqual(report["margin"], 1.0 - big["score"])
            self.assertEqual(set(clean["view_iou"]), {"0", "193"})
            self.assertIsNone(gone["score"])
            self.assertIn("error", gone)
            self.assertEqual(json.loads((tmp / "out" / "selection.json").read_text()), report)


if __name__ == "__main__":
    unittest.main()
