"""Inspect an unmodified standalone GLB; no room, alignment or repair."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
import bmesh
from mathutils import Vector


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--glb',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
    original=sha(a.glb)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(a.glb))
    meshes=[o for o in bpy.context.scene.objects if o.type=='MESH']
    if not meshes:raise ValueError('No mesh in native GLB')
    points=[];triangles=0;boundary=0;nonmanifold=0
    for obj in meshes:
        points.extend(obj.matrix_world @ v.co for v in obj.data.vertices)
        obj.data.calc_loop_triangles();triangles+=len(obj.data.loop_triangles)
        bm=bmesh.new();bm.from_mesh(obj.data)
        boundary+=sum(e.is_boundary for e in bm.edges)
        nonmanifold+=sum(not e.is_manifold for e in bm.edges)
        bm.free()
    if not points or not triangles or not all(math.isfinite(c) for v in points for c in v):
        raise ValueError('Missing/nonfinite geometry')
    lower=Vector(tuple(min(v[i] for v in points) for i in range(3)))
    upper=Vector(tuple(max(v[i] for v in points) for i in range(3)))
    center=(lower+upper)/2;extent=max(upper-lower)
    if extent<=0:raise ValueError('Degenerate native bounds')
    scene=bpy.context.scene
    scene.render.engine='BLENDER_WORKBENCH'
    scene.render.resolution_x=scene.render.resolution_y=384
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format='PNG'
    scene.display.shading.color_type='MATERIAL'
    scene.display.shading.light='STUDIO'
    scene.display.shading.show_cavity=True
    scene.world=bpy.data.worlds.new('Native review world');scene.world.color=(.08,.08,.08)
    bpy.ops.object.camera_add()
    camera=bpy.context.object;scene.camera=camera
    camera.data.type='ORTHO';camera.data.ortho_scale=extent*1.4
    views=[]
    for name,direction in [('plus-x',(1,0,.3)),('minus-x',(-1,0,.3)),
                           ('minus-y',(0,-1,.3)),('plus-y',(0,1,.3)),
                           ('plus-z',(0,0,1)),('oblique',(1,-1,.6))]:
        camera.location=center+Vector(direction)*extent*3
        camera.rotation_euler=(center-camera.location).to_track_quat('-Z','Y').to_euler()
        image=a.out/(name+'.png');scene.render.filepath=str(image)
        bpy.ops.render.render(write_still=True)
        views.append(dict(view=name,file=image.name,sha256=sha(image)))
    saved=a.out/'native-inspection.blend'
    bpy.ops.wm.save_as_mainfile(filepath=str(saved))
    bpy.ops.wm.open_mainfile(filepath=str(saved))
    assert sum(len(o.data.vertices) for o in bpy.context.scene.objects if o.type=='MESH')==len(points)
    assert sha(a.glb)==original
    report=dict(status='technical_checks_passed',source_glb_sha256=original,
                blender_version=bpy.app.version_string,mesh_objects=len(meshes),vertices=len(points),
                triangles=triangles,bounds_min=list(lower),bounds_max=list(upper),
                boundary_edges=boundary,nonmanifold_edges=nonmanifold,
                images=views,blend=dict(file=saved.name,sha256=sha(saved)),
                geometry_modified=False,room_opened=False,
                limitations=['Native axis names are not semantic front-direction assertions.',
                            'Workbench inspection does not evaluate texture fidelity or physics.',
                            'Open/nonmanifold geometry is retained, not repaired or certified.'])
    (a.out/'technical-checks.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':main()
