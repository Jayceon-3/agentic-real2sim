"""Save a small synthetic office scene: blender -b --factory-startup --python THIS -- OUT.blend"""
import math
from pathlib import Path
import sys

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scene_fixtures import add_object  # noqa: E402

bpy.ops.wm.read_factory_settings(use_empty=True)
add_object("floor", (6, 6, 0.07), location=(0, 0, -0.07), semantic_class="structure/floor")
add_object("desk", (1.2, 0.6, 0.7), location=(2, 1, 0), mesh_offset=(-2, -1, 0))
add_object("monitor", (0.4, 0.2, 0.4), location=(0.3, 0.1, 0.7))
add_object("chair", (0.4, 0.5, 0.8), location=(0, -0.9, 0), rot_z=math.radians(40))
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[sys.argv.index("--") + 1])
