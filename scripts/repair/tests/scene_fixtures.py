"""Synthetic scene helpers shared by the Blender-side tests."""
import unittest

import bmesh
import bpy
from mathutils import Vector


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
