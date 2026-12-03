"""Prepare target-removed common rooms and layout priors without generating assets."""
import hashlib,json,sys
from pathlib import Path
import bpy
import numpy as np

RUN=Path(__file__).resolve().parents[1]
ROOT=RUN.parents[2]
sys.path.insert(0,str(ROOT/'third_party/aha-3d/src'))
from aha3d.blender.ensemble import camera_check


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def write(path,value):path.write_text(json.dumps(value,indent=2)+'\n')
def owner(o):
    while o:
        if o.get('instance_id'):return o['instance_id']
        o=o.parent
    return None

def fingerprint(objects):
    result={}
    for o in objects:
        r=dict(matrix=np.round(np.array(o.matrix_world),5).tolist(),type=o.type,
               materials=[s.material.name if s.material else None for s in o.material_slots],
               semantic=o.get('instance_id'))
        if o.type=='MESH':
            r['mesh']=hashlib.sha256(np.array([v.co[:] for v in o.data.vertices],dtype=np.float32).tobytes()).hexdigest()
        result[o.name]=r
    return result

scene_path=ROOT/'outputs/office48-baseline-001/blender/furnished-v006/room.blend'
camera=ROOT/'outputs/office48-baseline-001/inputs/camera-v001/camera.npz'
for identity,target in [('desk','furniture/desk'),('operator-chair','furniture/chair-operator'),('chandelier','lighting/chandelier')]:
    bpy.ops.wm.open_mainfile(filepath=str(scene_path));scene=bpy.context.scene;scene.frame_set(1)
    bpy.context.view_layer.update()
    targets=[o for o in scene.objects if owner(o)==target]
    if not targets:raise ValueError('Missing target '+target)
    roots=[o for o in targets if o.get('instance_id')==target]
    if len(roots)!=1:raise ValueError('Ambiguous semantic root')
    low=[];high=[]
    for o in targets:
        if o.type!='MESH' or o.hide_render:continue
        evaluated=o.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh=evaluated.to_mesh();v=np.array([x.co[:] for x in mesh.vertices]);matrix=np.array(o.matrix_world)
        v=v@matrix[:3,:3].T+matrix[:3,3];low.append(v.min(0));high.append(v.max(0));evaluated.to_mesh_clear()
    minimum=np.array(low).min(0);maximum=np.array(high).max(0)
    priors=dict(source='Historical common-scene target bounds; shared layout prior, not measured geometry truth',
        world_bbox_min=minimum.tolist(),world_bbox_max=maximum.tolist(),world_bbox_center=((minimum+maximum)/2).tolist(),
        world_bbox_dimensions=(maximum-minimum).tolist(),root_matrix=np.array(roots[0].matrix_world).tolist(),
        support_id=roots[0].get('support_id'),front_contract=roots[0].get('orientation_json'))
    reference=bpy.data.collections.get('REFERENCE_ONLY - hide for authored-room delivery')
    references=list(reference.all_objects) if reference else []
    removed=set(targets)|set(references)
    retained=[o for o in scene.objects if o not in removed]
    before=fingerprint(retained)
    data=[]
    for o in retained:
        if o.parent in removed:
            matrix=o.matrix_world.copy();o.parent=None;o.matrix_world=matrix
    for o in removed:
        if o.data is not None:data.append(o.data)
        bpy.data.objects.remove(o,do_unlink=True)
    for d in data:
        if d.users==0:
            if isinstance(d,bpy.types.Mesh):bpy.data.meshes.remove(d)
            elif isinstance(d,bpy.types.Curve):bpy.data.curves.remove(d)
    bpy.context.view_layer.update()
    if fingerprint(list(scene.objects))!=before:raise ValueError('Non-target objects changed')
    folder=RUN/'templates'/identity;folder.mkdir(parents=True,exist_ok=False)
    path=folder/'common-room.blend';bpy.ops.wm.save_as_mainfile(filepath=str(path))
    bpy.ops.wm.open_mainfile(filepath=str(path));scene=bpy.context.scene;scene.frame_set(1);bpy.context.view_layer.update()
    if fingerprint(list(scene.objects))!=before:raise ValueError('Saved non-target invariants differ')
    camera_result=camera_check(scene,camera,dict(frames=303,fps='30',start=1,end=303),[1280,720],{})
    remaining=[o for o in scene.objects if owner(o)==target and o.type=='MESH']
    if remaining:raise ValueError('Old target leaked into common room')
    report=dict(status='passed',target_id=target,source_scene=str(scene_path),source_scene_sha256=sha(scene_path),
        template_sha256=sha(path),remaining_target_meshes=len(remaining),removed_target_objects=len(targets),
        removed_reference_objects=len(references),non_target_objects_unchanged=len(before),camera_check=camera_result,
        shared_priors=priors,scope='Input preparation only; no authored replacement, SAM asset or asset alignment exists.')
    write(folder/'report.json',report)
    print('COMMON_TEMPLATE_READY',identity,flush=True)
