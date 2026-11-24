"""Blender-side tests of apply_repair on synthetic scenes.

    blender -b --factory-startup --python scripts/repair/tests/blender_apply_repair.py

Exits non-zero if a test fails. test_apply_repair.py runs this when Blender is available.
"""
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import apply_repair  # noqa: E402
from apply_repair import RepairError, bottom_center, world_bbox  # noqa: E402


def add_object(instance_id, size, location=(0, 0, 0), rot_z=0.0, mesh_offset=(0, 0, 0),
               semantic_class=None):
    """An empty placement root with one box child whose bottom sits at the root's z."""
    scene = bpy.context.scene
    root = bpy.data.objects.new(instance_id, None)
    root["instance_id"] = instance_id
    if semantic_class:
        root["semantic_class"] = semantic_class
    root.location = location
    root.rotation_euler[2] = rot_z
    scene.collection.objects.link(root)
    mesh = bpy.data.meshes.new(instance_id + "-mesh")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * size[0], v.co.y * size[1], (v.co.z + 0.5) * size[2]))
    bm.to_mesh(mesh)
    bm.free()
    box = bpy.data.objects.new(instance_id + "-box", mesh)
    box.parent = root
    box.location = mesh_offset
    scene.collection.objects.link(box)
    bpy.context.view_layer.update()
    return root


def plan(*actions):
    return {"actions": [{"object_id": o, "type": t, "applied": list(a)} for o, t, a in actions]}


class SceneCase(unittest.TestCase):
    def setUp(self):
        bpy.ops.wm.read_factory_settings(use_empty=True)

    def assertVec(self, got, want, places=5):
        for g, w in zip(got, want, strict=True):
            self.assertAlmostEqual(g, w, places=places)

    def size(self, root):
        lo, hi = world_bbox(root)
        return hi - lo


class ScaleTest(SceneCase):
    def test_uniform_scale_keeps_bottom_center_with_distant_origin(self):
        root = add_object("desk", (1.0, 0.6, 0.7), location=(3, -2, 0), mesh_offset=(-1.5, 0.9, 0))
        pivot = bottom_center(world_bbox(root))
        [entry] = apply_repair.apply_plan(plan(("desk", "scale", (0.9, 0.9, 0.9))), bpy.context.scene)
        self.assertEqual(entry["role"], "target")
        self.assertVec(bottom_center(world_bbox(root)), pivot)
        self.assertVec(self.size(root), (0.9, 0.54, 0.63))
        self.assertVec(entry["pivot"], pivot)
        self.assertVec(entry["before"]["size"], (1.0, 0.6, 0.7))
        self.assertVec(entry["after"]["size"], (0.9, 0.54, 0.63))

    def test_factor_follows_the_objects_own_axes(self):
        root = add_object("chair", (0.4, 0.5, 0.8), location=(1, 1, 0), rot_z=math.pi / 2,
                          mesh_offset=(0.2, 0, 0))
        pivot = bottom_center(world_bbox(root))
        apply_repair.apply_plan(plan(("chair", "scale", (1.5, 1.0, 1.0))), bpy.context.scene)
        # Local x is world y after the 90 degree turn.
        self.assertVec(self.size(root), (0.5, 0.6, 0.8))
        self.assertVec(bottom_center(world_bbox(root)), pivot)

    def test_non_uniform_scale_of_a_turned_object_does_not_shear(self):
        root = add_object("chair", (0.4, 0.5, 0.8), rot_z=math.radians(40))
        apply_repair.apply_plan(plan(("chair", "scale", (1.3, 0.9, 1.1))), bpy.context.scene)
        axes = [root.children[0].matrix_world.to_3x3().col[i] for i in range(3)]
        for a, b in ((0, 1), (0, 2), (1, 2)):
            self.assertAlmostEqual(axes[a].dot(axes[b]), 0.0, places=6)
        self.assertVec(root.matrix_world.to_scale(), (1.3, 0.9, 1.1))
        self.assertAlmostEqual(world_bbox(root)[0].z, 0.0, places=6)

    def test_scale_accumulates(self):
        root = add_object("bin", (0.3, 0.3, 0.3))
        for _ in range(2):
            apply_repair.apply_plan(plan(("bin", "scale", (0.9, 0.9, 0.9))), bpy.context.scene)
        self.assertVec(self.size(root), (0.243,) * 3)


class TranslateTest(SceneCase):
    def test_translate_is_a_world_offset(self):
        root = add_object("chair", (0.4, 0.5, 0.8), location=(1, 1, 0), rot_z=1.0)
        lo, hi = world_bbox(root)
        [entry] = apply_repair.apply_plan(plan(("chair", "translate", (0.05, -0.02, 0.0))),
                                          bpy.context.scene)
        new_lo, new_hi = world_bbox(root)
        self.assertVec(new_lo - lo, (0.05, -0.02, 0.0))
        self.assertVec(new_hi - hi, (0.05, -0.02, 0.0))
        self.assertVec(root.matrix_world.to_scale(), (1, 1, 1))
        self.assertNotIn("pivot", entry)


class CarryTest(SceneCase):
    def setUp(self):
        super().setUp()
        self.floor = add_object("floor", (6, 6, 0.07), location=(0, 0, -0.07),
                                semantic_class="structure/floor")
        self.desk = add_object("desk", (1.2, 0.6, 0.7), location=(2, 1, 0), mesh_offset=(-2, -1, 0))
        self.monitor = add_object("monitor", (0.4, 0.2, 0.4), location=(0.3, 0.1, 0.7), rot_z=0.3)
        self.cup = add_object("cup", (0.1, 0.1, 0.1), location=(0.35, 0.1, 1.1))
        self.chair = add_object("chair", (0.4, 0.4, 0.8), location=(0, -0.8, 0))

    def foot(self, obj):
        return bottom_center(world_bbox(obj))

    def apply(self, *actions, **kwargs):
        entries = apply_repair.apply_plan(plan(*actions), bpy.context.scene, **kwargs)
        return {e["object_id"]: e for e in entries}

    def test_translate_carries_everything_on_top(self):
        before = {o: self.foot(o) for o in (self.monitor, self.cup, self.chair, self.floor)}
        entries = self.apply(("desk", "translate", (0.05, -0.02, 0)))
        for obj in (self.monitor, self.cup):
            self.assertVec(self.foot(obj) - before[obj], (0.05, -0.02, 0))
        for obj in (self.chair, self.floor):
            self.assertVec(self.foot(obj) - before[obj], (0, 0, 0))
        self.assertEqual(list(entries), ["desk", "monitor", "cup"])
        self.assertEqual((entries["monitor"]["role"], entries["monitor"]["carried_by"]),
                         ("carried", "desk"))
        self.assertEqual(entries["cup"]["carried_by"], "monitor")
        self.assertVec(entries["cup"]["offset"], (0.05, -0.02, 0))

    def test_scale_keeps_carried_objects_on_top_at_the_same_relative_spot(self):
        monitor_size = world_bbox(self.monitor)[1] - world_bbox(self.monitor)[0]
        cup_on_monitor = self.foot(self.cup) - self.foot(self.monitor)
        self.apply(("desk", "scale", (0.9, 0.8, 0.9)))
        desk_top = world_bbox(self.desk)[1].z
        self.assertAlmostEqual(desk_top, 0.63, places=5)
        self.assertVec(self.foot(self.monitor), (0.27, 0.08, 0.63))
        self.assertVec(world_bbox(self.monitor)[1] - world_bbox(self.monitor)[0], monitor_size)
        self.assertVec(self.monitor.matrix_world.to_scale(), (1, 1, 1))
        self.assertVec(self.foot(self.cup) - self.foot(self.monitor), cup_on_monitor)

    def test_moving_the_carried_object_leaves_its_support(self):
        desk = self.foot(self.desk)
        entries = self.apply(("monitor", "translate", (0.05, 0, 0)))
        self.assertVec(self.foot(self.desk), desk)
        self.assertEqual(list(entries), ["monitor", "cup"])

    def test_hovering_or_off_footprint_objects_are_not_carried(self):
        add_object("lamp", (0.1, 0.1, 0.3), location=(-0.3, 0, 0.75))     # 5 cm above the top
        add_object("shelf", (0.3, 0.3, 0.3), location=(0.7, 0, 0.7))      # centre past the edge
        entries = self.apply(("desk", "translate", (0.05, 0, 0)))
        self.assertEqual(sorted(entries), ["cup", "desk", "monitor"])
        entries = self.apply(("desk", "translate", (0.05, 0, 0)), tolerance=0.06)
        self.assertIn("lamp", entries)

    def test_structure_carries_nothing(self):
        entries = self.apply(("floor", "translate", (0.1, 0, 0)))
        self.assertEqual(list(entries), ["floor"])


class ValidationTest(SceneCase):
    def assertRejected(self, bad_plan, *fragments):
        root = bpy.context.scene.objects.get("desk") or add_object("desk", (1.0, 0.6, 0.7))
        before = root.matrix_world.copy()
        with self.assertRaises(RepairError) as ctx:
            apply_repair.apply_plan(bad_plan, bpy.context.scene)
        for fragment in fragments:
            self.assertIn(fragment, str(ctx.exception))
        self.assertEqual(root.matrix_world, before)

    def test_bad_action_rejects_the_whole_plan(self):
        self.assertRejected(plan(("desk", "scale", (0.9, 0.9, 0.9)), ("ghost", "translate", (0.1, 0, 0))),
                            "actions[1]", "'ghost'")

    def test_all_problems_are_reported(self):
        self.assertRejected(plan(("desk", "rotate", (1, 1, 1)), ("desk", "scale", (1, 0, 1)),
                                 ("desk", "translate", (1, 2))),
                            "unknown type 'rotate'", "must be positive", "three numbers")

    def test_duplicate_instance_id(self):
        add_object("desk", (1.0, 0.6, 0.7))
        add_object("desk", (1.0, 0.6, 0.7), location=(2, 0, 0))
        self.assertRejected(plan(("desk", "translate", (0.1, 0, 0))), "2 objects have instance_id 'desk'")

    def test_plan_shape(self):
        self.assertRejected([], '"actions" list')


class RunTest(SceneCase):
    def setUp(self):
        super().setUp()
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        add_object("desk", (1.0, 0.6, 0.7), location=(1, 0, 0))
        self.source = self.dir / "source.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(self.source))
        self.plan = self.dir / "plan.json"
        self.plan.write_text(json.dumps(plan(("desk", "translate", (0.05, 0, 0)))))

    def tearDown(self):
        self.tmp.cleanup()

    def desk_x(self, path):
        bpy.ops.wm.open_mainfile(filepath=str(path))
        return bpy.context.scene.objects["desk"].matrix_world.translation.x

    def test_writes_new_candidate_and_log(self):
        source_hash = apply_repair.sha256(self.source)
        out = self.dir / "run" / "candidate-001"
        self.assertEqual(apply_repair.main(["--plan", str(self.plan), "--out", str(out)]), 0)
        log = json.loads((out / "repair_log.json").read_text())
        self.assertEqual(log["source"], {"path": str(self.source), "sha256": source_hash})
        self.assertEqual(log["output"]["sha256"], apply_repair.sha256(out / "room.blend"))
        self.assertEqual([o["object_id"] for o in log["objects"]], ["desk"])
        self.assertEqual(log["support_tolerance_m"], 0.02)
        self.assertEqual(apply_repair.sha256(self.source), source_hash)
        self.assertEqual(bpy.data.filepath, str(self.source))
        self.assertAlmostEqual(self.desk_x(out / "room.blend"), 1.05, places=6)
        self.assertAlmostEqual(self.desk_x(self.source), 1.0, places=6)

    def test_existing_output_is_not_replaced(self):
        out = self.dir / "taken"
        out.mkdir()
        self.assertEqual(apply_repair.main(["--plan", str(self.plan), "--out", str(out)]), 1)
        self.assertEqual(list(out.iterdir()), [])

    def test_invalid_plan_writes_nothing(self):
        self.plan.write_text(json.dumps(plan(("ghost", "translate", (0.05, 0, 0)))))
        out = self.dir / "candidate-001"
        self.assertEqual(apply_repair.main(["--plan", str(self.plan), "--out", str(out)]), 1)
        self.assertFalse(out.exists())


if __name__ == "__main__":
    result = unittest.main(argv=["blender_apply_repair"], exit=False).result
    sys.exit(0 if result.wasSuccessful() else 1)
