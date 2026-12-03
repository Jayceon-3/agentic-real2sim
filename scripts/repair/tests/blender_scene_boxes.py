"""Blender-side tests of scene_boxes on synthetic scenes.

    blender -b --factory-startup --python scripts/repair/tests/blender_scene_boxes.py

Exits non-zero if a test fails. test_blender_suites.py runs this when Blender is available.
"""
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import apply_repair  # noqa: E402
import scene_boxes  # noqa: E402
from scene_fixtures import SceneCase, add_object, plan  # noqa: E402


class ExportTest(SceneCase):
    def setUp(self):
        super().setUp()
        add_object("floor", (6, 6, 0.07), location=(0, 0, -0.07), semantic_class="structure/floor")
        add_object("desk", (1.2, 0.6, 0.7), location=(2, 1, 0), mesh_offset=(-2, -1, 0),
                   semantic_class="furniture/desk")
        add_object("monitor", (0.4, 0.2, 0.4), location=(0.3, 0.1, 0.7))
        add_object("chair", (0.4, 0.5, 0.8), location=(0, -0.8, 0), rot_z=math.radians(40))

    def boxes(self):
        return scene_boxes.export(bpy.context.scene)

    def test_world_box_and_foot(self):
        desk = self.boxes()["desk"]
        self.assertVec(desk["bbox_min"], (-0.6, -0.3, 0.0))
        self.assertVec(desk["bbox_max"], (0.6, 0.3, 0.7))
        self.assertVec(desk["foot"], (0.0, 0.0, 0.0))
        self.assertEqual(desk["semantic_class"], "furniture/desk")

    def test_local_size_follows_the_objects_own_axes(self):
        chair = self.boxes()["chair"]
        self.assertVec(chair["local_size"], (0.4, 0.5, 0.8))
        world = [hi - lo for lo, hi in zip(chair["bbox_min"], chair["bbox_max"])]
        self.assertGreater(world[0], 0.5)  # the turned box has a wider world footprint

    def test_local_size_tracks_a_repair_exactly(self):
        apply_repair.apply_plan(plan(("chair", "scale", (1.08, 0.9, 1.0))), bpy.context.scene)
        self.assertVec(self.boxes()["chair"]["local_size"], (0.432, 0.45, 0.8))

    def test_rests_on(self):
        boxes = self.boxes()
        self.assertEqual(boxes["monitor"]["rests_on"], "desk")
        # Structure is not recorded as a support: it is never repaired.
        self.assertIsNone(boxes["desk"]["rests_on"])
        self.assertIsNone(boxes["chair"]["rests_on"])
        self.assertIsNone(boxes["floor"]["rests_on"])

    def test_objects_are_sorted_and_roots_without_geometry_are_left_out(self):
        empty = bpy.data.objects.new("marker", None)
        empty["instance_id"] = "marker"
        bpy.context.scene.collection.objects.link(empty)
        self.assertEqual(list(self.boxes()), ["chair", "desk", "floor", "monitor"])

    def test_duplicate_instance_id_is_an_error(self):
        add_object("desk", (1, 1, 1), location=(4, 4, 0))
        with self.assertRaises(apply_repair.RepairError) as ctx:
            self.boxes()
        self.assertIn("duplicate instance_id: desk", str(ctx.exception))


class RunTest(SceneCase):
    def setUp(self):
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        add_object("desk", (1.0, 0.6, 0.7))
        self.source = self.dir / "source.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(self.source))

    def tearDown(self):
        self.tmp.cleanup()

    def test_writes_document_without_touching_the_scene(self):
        source_hash = apply_repair.sha256(self.source)
        out = self.dir / "verify" / "boxes.json"
        self.assertEqual(scene_boxes.main(["--out", str(out)]), 0)
        document = json.loads(out.read_text())
        self.assertEqual((document["scene"], document["sha256"]), (str(self.source), source_hash))
        self.assertEqual(list(document["objects"]), ["desk"])
        self.assertEqual(apply_repair.sha256(self.source), source_hash)

    def test_existing_output_is_not_replaced(self):
        out = self.dir / "boxes.json"
        out.write_text("keep")
        self.assertEqual(scene_boxes.main(["--out", str(out)]), 1)
        self.assertEqual(out.read_text(), "keep")


if __name__ == "__main__":
    result = unittest.main(argv=["blender_scene_boxes"], exit=False).result
    sys.exit(0 if result.wasSuccessful() else 1)
