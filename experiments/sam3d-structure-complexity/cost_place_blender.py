"""Standalone native export and matched single-chair room import/alignment renders."""
import argparse
from pathlib import Path
import sys
from types import SimpleNamespace

import bpy
import numpy as np
from mathutils import Matrix

HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE))
from cost_place import ROOT,CASE,read,write,sha,validate
import post_blender as shared
from aha3d.blender.body import camera_matrices
from aha3d.blender.semantics import adopt_group
from aha3d.blender.ensemble import camera_check


def export(run,config,freeze,generation,case):
    bpy.ops.wm.open_mainfile(filepath=str(freeze/case['template']))
    scene=bpy.context.scene;scene.frame_set(1)
    assert not any(shared.tool.owner(o)==case['target_id'] for o in scene.objects)
    shared.save_geometry(run/'geometry'/f'occluders-{CASE}.npz',list(scene.objects))
    for view in case['views']:
        assert view['role']=='alignment'
        scene.frame_set(view['frame']+1)
        scene.render.resolution_x,scene.render.resolution_y=case['image_size'];scene.render.resolution_percentage=100
        k,rt,*_=camera_matrices(scene,bpy.context.evaluated_depsgraph_get())
        np.savez(run/'geometry'/f'{CASE}-camera-{view["frame"]}.npz',K=k,rt=rt)
    if config['condition']=='A':bpy.ops.wm.open_mainfile(filepath=str(generation/'asset.blend'))
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(ROOT/config['glb']))
    objects=sorted(list(bpy.context.scene.objects),key=lambda o:o.name)
    assert all(o.type in ('MESH','CURVE','EMPTY') and not o.animation_data and not o.constraints for o in objects)
    assert not any(o.get('instance_id') for o in objects)
    for obj in objects:obj['cost_native_part_name']=obj.name
    stats=shared.save_geometry(run/'geometry'/f'{CASE}.npz',objects)
    write(run/'geometry/export.json',dict(status='completed',cases={CASE:dict(asset=stats,glb_sha256=sha(ROOT/config['glb']))}))
    bpy.ops.wm.save_as_mainfile(filepath=str(run/'geometry/native-staging.blend'))


def native_objects():
    return sorted([o for o in bpy.context.scene.objects if o.get('cost_native_part_name')],key=lambda o:o['cost_native_part_name'])


def build(run,config,freeze,case):
    source=freeze/case['template'];bpy.ops.wm.open_mainfile(filepath=str(source));bpy.context.scene.frame_set(1)
    before=shared.fingerprints(case['target_id'])
    with bpy.data.libraries.load(str(run/'geometry/native-staging.blend'),link=False) as (library,selected):selected.objects=list(library.objects)
    imported=list(selected.objects)
    for obj in imported:
        if obj.name not in bpy.context.scene.objects:bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.update()
    root=adopt_group(imported,'furniture/seating/chair',case['target_id'])
    matrix=np.array(read(run/'optimization'/f'{CASE}.json')['matrix'])
    root.matrix_world=Matrix(matrix.tolist());root['cost_asset_condition']=config['condition'];root['cost_glb_sha256']=sha(ROOT/config['glb'])
    bpy.context.view_layer.update()
    folder=run/'scenes'/CASE;folder.mkdir()
    bpy.ops.file.make_paths_absolute()
    scene_path=folder/'scene.blend';bpy.ops.wm.save_as_mainfile(filepath=str(scene_path));bpy.ops.wm.open_mainfile(filepath=str(scene_path))
    after=shared.fingerprints(case['target_id'])
    differences=[k for k in set(before)|set(after) if before.get(k)!=after.get(k)]
    assert not differences,differences
    with np.load(run/'geometry'/f'{CASE}.npz') as geometry:
        local=geometry['vertices'].astype(float);expected=local@matrix[:3,:3].T+matrix[:3,3]
        actual,faces=shared.mesh_tool.triangles(native_objects())
        assert np.array_equal(faces,geometry['faces']) and actual.shape==expected.shape
        error=float(np.abs(actual-expected).max());assert error<2e-6,error
    anchor=case['shared_priors']['world_bbox_min'][2];assert abs(float(actual[:,2].min())-anchor)<1e-5
    camera=camera_check(bpy.context.scene,freeze/case['camera'],dict(frames=303,fps='30',start=1,end=303),[1280,720],{})
    write(folder/'integrity.json',dict(status='passed',non_target_objects_checked=len(before),non_target_differences=differences,
          source_template_sha256=sha(source),scene_sha256=sha(scene_path),camera_check=camera,
          topology_unchanged=True,max_world_vertex_error_m=error,support_min_z=float(actual[:,2].min()),expected_support_z=anchor,
          complete_root_transform_only=True,native_materials_retained=True))
    # Retain static diagnostics without treating warnings as permission to alter geometry.
    from aha3d.blender.placement_check import check
    from aha3d.placement.report import summarize
    report=check(read(ROOT/'configs/office48_placement_v1.json'))
    write(folder/'target-placement.json',dict(summary=summarize(report),target_issues=[i for i in report['issues'] if case['target_id'] in i.get('objects',[])],scene_sha256=sha(scene_path)))


def render(run,config,freeze,case):
    adapter=dict(protocol=dict(image_size=[1280,720]),resources=dict(camera=dict(path=str((freeze/case['camera']).relative_to(ROOT)))))
    lock=run/'alignment-render-contract.json';write(lock,adapter)
    shared.tool.render(SimpleNamespace(out=run/'review'/CASE,lock=lock,scene=run/'scenes'/CASE/'scene.blend',
             role='alignment',label='A-procedural' if config['condition']=='A' else 'B-seed-42',samples=32,root=ROOT,device='CUDA'),
             adapter,dict(id=CASE,instance_id=case['target_id'],views=case['views']))


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run',type=Path,required=True);p.add_argument('--stage',choices=['export','import','render'],required=True)
    a=p.parse_args(sys.argv[sys.argv.index('--')+1:]);run=a.run.resolve();config,freeze,generation,lock=validate(run);case=lock['cases'][0]
    if a.stage=='export':export(run,config,freeze,generation,case)
    elif a.stage=='import':build(run,config,freeze,case)
    else:render(run,config,freeze,case)
    print('COST_PLACEMENT_STAGE_COMPLETED',config['condition'],a.stage)


if __name__=='__main__':main()
