"""Tests of compare_rooms.py; Blender is replaced by recorded answers."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

PIPELINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PIPELINE))
import compare_rooms as cr  # noqa: E402
import select_asset  # noqa: E402


def write_inputs(root):
    """Manifest with two objects (chair, lamp), one mask per role, and a base room."""
    objects = []
    for name in ("chair", "lamp"):
        for role, frame in (("dev", 2), ("eval", 7)):
            folder = root / "masks" / name / role
            folder.mkdir(parents=True)
            (folder / f"{frame:06d}.png").write_bytes(b"m")
        candidates = {}
        for kind in cr.CANDIDATES:
            (root / f"{name}-{kind}.blend").write_bytes(b"")
            candidates[kind] = f"{name}-{kind}.blend"
        objects.append({"name": name, "object_id": f"id/{name}", "candidates": candidates,
                        "dev_masks": f"masks/{name}/dev", "eval_masks": f"masks/{name}/eval"})
    (root / "views").mkdir()
    (root / "base.blend").write_bytes(b"")
    (root / "manifest.json").write_text(json.dumps({"views": "views", "objects": objects}))
    return root


class FakeOps:
    """Rooms are named by what they hold; repair appends '+OBJECT' when it helps."""

    def __init__(self, dev_iou, helped):
        self.dev_iou, self.helped, self.calls = dev_iou, helped, []

    def select(self, candidates, object_id, masks, out):
        scores = [(name, self.dev_iou[object_id][name]) for name, _ in candidates]
        selected, margin = select_asset.choose(scores)
        return {"selected": selected, "margin": margin,
                "candidates": [{"name": n, "score": s} for n, s in scores]}

    def merge(self, base, takes, out):
        self.calls.append(("merge", [(oid, Path(src).name) for oid, src in takes]))
        return f"/rooms/{Path(out).name}"

    def repair(self, scene, object_id, masks, out):
        self.calls.append(("repair", scene, object_id, Path(masks).name))
        improved = (Path(scene).name.split("+")[0], object_id) in self.helped
        return {"improved": improved, "repaired_scene": f"{scene}+{object_id[3:]}" if improved else None,
                "score_before": 0.5, "score_after": 0.6 if improved else 0.5, "verifications": 8,
                "corrections": [{"type": "scale"}] if improved else []}

    def evaluate(self, scene, object_id, masks, out):
        self.calls.append(("evaluate", scene, object_id, Path(masks).name))
        name = Path(scene).name
        iou = {"base.blend": 0.4, "sam3d": 0.6, "selected": 0.7}[name.split("+")[0]]
        iou += 0.05 if f"+{object_id[3:]}" in name else 0
        union = 1000 if object_id == "id/chair" else 3000  # the lamp covers more pixels
        return {"iou": iou, "view_iou": {}, "intersection_px": round(iou * union), "union_px": union}


class CompareRoomsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = write_inputs(Path(self.tmp.name))
        self.ops = FakeOps({"id/chair": {"procedural": 0.5, "sam3d": 0.8},
                            "id/lamp": {"procedural": 0.6, "sam3d": 0.3}},
                           helped={("base.blend", "id/chair"), ("base.blend", "id/lamp"),
                                   ("selected", "id/lamp")})

    def tearDown(self):
        self.tmp.cleanup()

    def test_rooms_scores_and_table(self):
        out = self.root / "out"
        results = cr.run(self.root / "manifest.json", self.root / "base.blend", out, ops=self.ops)
        self.assertEqual({k: v["selected"] for k, v in results["selections"].items()},
                         {"chair": "sam3d", "lamp": "procedural"})
        merges = [call[1] for call in self.ops.calls if call[0] == "merge"]
        self.assertEqual(merges, [
            [("id/chair", "chair-sam3d.blend"), ("id/lamp", "lamp-sam3d.blend")],
            [("id/chair", "chair-sam3d.blend"), ("id/lamp", "lamp-procedural.blend")]])

        rooms = results["rooms"]
        base = str(self.root / "base.blend")
        self.assertEqual(rooms["base"]["scene"], base)
        # Repairs chain: the lamp is repaired in the room the chair repair left.
        self.assertEqual(rooms["base_repair"]["scene"], base + "+chair+lamp")
        self.assertIn(("repair", base + "+chair", "id/lamp", "dev"), self.ops.calls)
        self.assertEqual((rooms["select"]["scene"], rooms["select_repair"]["scene"]),
                         ("/rooms/selected", "/rooms/selected+lamp"))
        self.assertEqual([r["improved"] for r in rooms["select_repair"]["repairs"]], [False, True])
        # Repair never sees evaluation masks.
        self.assertTrue(all(call[3] == "dev" for call in self.ops.calls if call[0] == "repair"))

        self.assertAlmostEqual(rooms["base"]["mean_eval_iou"], 0.4)
        self.assertAlmostEqual(rooms["base_repair"]["mean_eval_iou"], 0.45)
        self.assertAlmostEqual(rooms["sam3d"]["mean_eval_iou"], 0.6)
        self.assertAlmostEqual(rooms["select"]["mean_eval_iou"], 0.7)
        self.assertAlmostEqual(rooms["select_repair"]["objects"]["lamp"]["eval"]["iou"], 0.75)
        self.assertAlmostEqual(rooms["select_repair"]["mean_eval_iou"], 0.725)
        # Pooled over pixels: (0.70 * 1000 + 0.75 * 3000) / 4000.
        self.assertAlmostEqual(rooms["select_repair"]["room_eval_iou"], 0.7375)
        self.assertAlmostEqual(rooms["base"]["room_eval_iou"], 0.4)
        self.assertEqual(json.loads((out / "results.json").read_text()), results)

        rows = (out / "table_rows.tex").read_text().splitlines()
        self.assertEqual(len(rows), 1 + len(cr.TABLE))  # repaired rooms are not table rows
        self.assertEqual(rows[1], r"1 & AHa-3D room &  &  & 0.400 & 0.400 & 0.400 & 0.400 \\")
        self.assertEqual(rows[3], r"3 & + verifier selection (full) & \checkmark & \checkmark & "
                                  r"0.700 & 0.700 & 0.700 & 0.700 \\")

    def test_refusals(self):
        with self.assertRaisesRegex(ValueError, "no base room"):
            cr.run(self.root / "manifest.json", self.root / "none.blend", self.root / "out", ops=self.ops)
        with self.assertRaisesRegex(ValueError, "already exists"):
            cr.run(self.root / "manifest.json", self.root / "base.blend", self.root, ops=self.ops)
        self.assertFalse((self.root / "out").exists())
        self.assertEqual(cr.main(["--manifest", str(self.root / "manifest.json"),
                                  "--base", str(self.root / "none.blend"),
                                  "--out", str(self.root / "out")]), 1)


if __name__ == "__main__":
    unittest.main()
