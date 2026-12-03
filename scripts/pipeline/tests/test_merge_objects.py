"""Tests of merge_objects.py; need Blender (BLENDER_BIN) and the EXP-002 archive
(GEOMETRIC_VERIFIER_BASELINE_ROOT)."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

PIPELINE = Path(__file__).resolve().parents[1]
REPAIR = PIPELINE.parent / "repair"
BLENDER = os.environ.get("BLENDER_BIN") or shutil.which("blender")
BASELINE = os.environ.get("GEOMETRIC_VERIFIER_BASELINE_ROOT")
SCENE = Path(BASELINE or ".") / "scenes/tum_office/blender/whitebox_v6.blend"


def blender(scene, script, *args):
    return subprocess.run([BLENDER, "-b", str(scene), "--python-exit-code", "1",
                           "--python", str(script), "--", *map(str, args)],
                          capture_output=True, text=True)


@unittest.skipUnless(BLENDER and BASELINE and SCENE.is_file(),
                     "needs Blender (BLENDER_BIN) and GEOMETRIC_VERIFIER_BASELINE_ROOT")
class MergeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name)
        # Two rooms that each differ from the clean one in a single object.
        for name, action in (("desk", {"object_id": "desk_front_1", "type": "scale", "applied": [1.08] * 3}),
                             ("chair", {"object_id": "chair_front_guest", "type": "translate",
                                        "applied": [0.05, 0.03, 0.0]})):
            (cls.root / f"{name}.json").write_text(json.dumps({"actions": [action]}))
            done = blender(SCENE, REPAIR / "apply_repair.py", "--plan", cls.root / f"{name}.json",
                           "--out", cls.root / name)
            assert done.returncode == 0, done.stderr
        cls.boxes = {"clean": cls.box_export(SCENE, "clean"),
                     "desk": cls.box_export(cls.root / "desk/room.blend", "desk-boxes"),
                     "chair": cls.box_export(cls.root / "chair/room.blend", "chair-boxes")}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def box_export(cls, scene, name):
        out = cls.root / f"{name}.json"
        done = blender(scene, REPAIR / "scene_boxes.py", "--out", out)
        assert done.returncode == 0, done.stderr
        return json.loads(out.read_text())["objects"]

    def assert_same_box(self, a, b, message):
        for key in ("bbox_min", "bbox_max", "local_size"):
            for x, y in zip(a[key], b[key]):
                self.assertAlmostEqual(x, y, places=5, msg=f"{message} {key}")

    def test_objects_from_two_rooms_land_in_one(self):
        out = self.root / "merged"
        done = blender(SCENE, PIPELINE / "merge_objects.py",
                       "--take", f"desk_front_1={self.root / 'desk/room.blend'}",
                       "--take", f"chair_front_guest={self.root / 'chair/room.blend'}", "--out", out)
        self.assertEqual(done.returncode, 0, done.stderr)
        merged = self.box_export(out / "room.blend", "merged-boxes")
        self.assertEqual(set(merged), set(self.boxes["clean"]))
        for object_id, box in merged.items():
            expected = {"desk_front_1": "desk", "chair_front_guest": "chair"}.get(object_id, "clean")
            self.assert_same_box(box, self.boxes[expected][object_id], f"{object_id} vs {expected}")
        # The taken objects really differ from the clean room, so the check above is not vacuous.
        self.assertGreater(merged["desk_front_1"]["local_size"][0],
                           self.boxes["clean"]["desk_front_1"]["local_size"][0] * 1.07)
        self.assertAlmostEqual(merged["chair_front_guest"]["foot"][0],
                               self.boxes["clean"]["chair_front_guest"]["foot"][0] + 0.05, places=5)

        log = json.loads((out / "merge_log.json").read_text())
        desk, chair = log["taken"]
        self.assertEqual((desk["object_id"], desk["replaced"], desk["mesh_parts"]), ("desk_front_1", True, 6))
        self.assertIn("desk_front_1 top", desk["parts"])  # part names survive the replacement
        self.assertTrue(chair["replaced"])
        self.assertEqual(desk["bbox_max"], merged["desk_front_1"]["bbox_max"])

        # Structure of the room is otherwise the same: object and mesh counts match the base.
        count = ("import bpy; print('COUNT', len(bpy.data.objects), len(bpy.data.meshes), "
                 "sorted(c.name for c in bpy.data.collections))")
        counts = [next(line for line in subprocess.run(
            [BLENDER, "-b", str(scene), "--python-expr", count], capture_output=True, text=True
        ).stdout.splitlines() if line.startswith("COUNT")) for scene in (SCENE, out / "room.blend")]
        self.assertEqual(counts[0], counts[1])

    def test_object_missing_from_the_base_is_added(self):
        removed = self.root / "no-chair.blend"
        expr = ("import bpy, sys\n"
                "root = [o for o in bpy.context.scene.objects if o.get('instance_id') == 'chair_front_guest'][0]\n"
                "for o in [root, *root.children_recursive]: bpy.data.objects.remove(o, do_unlink=True)\n"
                "bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])\n")
        subprocess.run([BLENDER, "-b", str(SCENE), "--python-expr", expr, "--", str(removed)],
                       check=True, capture_output=True)
        out = self.root / "added"
        done = blender(removed, PIPELINE / "merge_objects.py",
                       "--take", f"chair_front_guest={self.root / 'chair/room.blend'}", "--out", out)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(json.loads((out / "merge_log.json").read_text())["taken"][0]["replaced"])
        merged = self.box_export(out / "room.blend", "added-boxes")
        self.assert_same_box(merged["chair_front_guest"], self.boxes["chair"]["chair_front_guest"], "chair")

    def test_failures_write_nothing(self):
        source = self.root / "desk/room.blend"
        cases = {"unknown": ["--take", f"no_such_object={source}"],
                 "missing": ["--take", f"desk_front_1={self.root / 'none.blend'}"],
                 "twice": ["--take", f"desk_front_1={source}", "--take", f"desk_front_1={source}"],
                 "empty": []}
        for name, takes in cases.items():
            out = self.root / f"fail-{name}"
            done = blender(SCENE, PIPELINE / "merge_objects.py", *takes, "--out", out)
            self.assertEqual(done.returncode, 1, name)
            self.assertIn("merge_objects:", done.stderr, name)
            self.assertFalse(out.exists(), name)
        done = blender(SCENE, PIPELINE / "merge_objects.py", "--take", f"desk_front_1={source}",
                       "--out", self.root)
        self.assertEqual(done.returncode, 1)
        self.assertIn("already exists", done.stderr)


if __name__ == "__main__":
    unittest.main()
