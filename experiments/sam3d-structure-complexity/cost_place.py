"""Matched single-chair placement of frozen cost-supplement assets; no evaluation."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
CASE='operator-chair'

def read(p):return json.loads(Path(p).read_text())
def write(p,d):Path(p).write_text(json.dumps(d,indent=2,allow_nan=False)+'\n')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def relative(p):return str(Path(p).resolve().relative_to(ROOT))


def checked_views(case):
    views=[v for v in case['views'] if v['role']=='alignment']
    if [v['frame'] for v in views]!=[30,270]:raise ValueError('Exactly alignment frames 30 and 270 are required')
    return views


def validate(run):
    config=read(run/'run.json')
    for name,digest in config['inputs'].items():
        if sha(ROOT/name)!=digest:raise ValueError('Changed placement input: '+name)
    for name,digest in config.get('placement_input_hashes',{}).items():
        if sha(run/name)!=digest:raise ValueError('Changed placement artifact: '+name)
    case=config['case'];checked_views(case)
    if any(v['role']!='alignment' for v in case['views']):raise ValueError('Non-alignment views in placement contract')
    freeze=ROOT/config['freeze'];generation=ROOT/config['generation']
    return config,freeze,generation,dict(cases=[case])


def initialize(root,out):
    freeze=ROOT/'outputs/sam3d-structure-complexity/preparation-001/frozen-v1'
    lock=read(freeze/'lock.json');case=next(c for c in lock['cases'] if c['id']==CASE)
    views=checked_views(case)
    common={relative(freeze/'lock.json'):sha(freeze/'lock.json')}
    for name in [case['template'],case['camera']]+[v[k] for v in views for k in ['image','mask','ignore'] if k in v]:
        assert sha(freeze/name)==lock['files'][name],name
        common[relative(freeze/name)]=sha(freeze/name)
    for p in [HERE/'cost_place.py',HERE/'cost_place_blender.py',HERE/'post_align.py',HERE/'post_blender.py',
              HERE/'post_common.py',ROOT/'experiments/office48-sam3d-ab/a_blender.py',
              ROOT/'third_party/aha-3d/src/aha3d/blender/placement_check.py',
              ROOT/'third_party/aha-3d/src/aha3d/placement/report.py',
              ROOT/'third_party/aha-3d/src/aha3d/blender/semantics.py',
              ROOT/'experiments/office48-sam3d-ab/scene.py',ROOT/'experiments/office48-sam3d-ab/reproduction/agent-run-001/raster.cpp']:
        common[relative(p)]=sha(p)
    policy=read(ROOT/'outputs/sam3d-structure-complexity/B-alignment-001/run.json')['policy']
    source_case={k:case[k] for k in ['id','target_id','image_size','template','camera','shared_priors','support_policy']}
    source_case['views']=views
    out.mkdir(exist_ok=False)
    for condition in ['A','B']:
        frozen=root/f'{condition}-native-assets-freeze.json';native=read(frozen)
        assert native['condition']==condition and native['status']=='frozen_for_matched_evaluation'
        generation=root/f'{condition}-generation-001'
        glb=generation/'object.glb' if condition=='A' else generation/CASE/'object.glb'
        assert sha(glb)==native['glb_sha256']
        inputs=dict(common)
        for p in [frozen,glb,root/f'{condition}-native-001/technical-checks.json',root/f'{condition}-review-001/decision.json']:
            inputs[relative(p)]=sha(p)
        if condition=='A':
            assert sha(generation/'asset.blend')==native['original_native_blend_sha256']
            inputs[relative(generation/'asset.blend')]=sha(generation/'asset.blend')
        run=out/condition;run.mkdir()
        for name in ['geometry','placements','optimization','scenes','review','logs']: (run/name).mkdir()
        orientation=dict(status='reviewed_before_alignment',native_up_axis='Z',pose_json_applied=False,cases={CASE:dict(
            yaw_prior_degrees=90,yaw_radius_degrees=25,semantic_class='furniture/seating/chair',native_front='-Y',world_front=[1,0,0],
            evidence='Native six-view source-only inspection: -Y exposes seat/back interior; shared source prior sets world +X front. Same rule and bounds for both routes.')})
        write(run/'orientation-review.json',orientation)
        write(run/'run.json',dict(condition=condition,seed=42 if condition=='B' else None,case=source_case,
              freeze=relative(freeze),generation=relative(generation),glb=relative(glb),inputs=inputs,policy=policy,
              placement_input_hashes={'orientation-review.json':sha(run/'orientation-review.json')},
              scope='Frozen native geometry; two-view placement only. No evaluation images/masks are included or loaded.'))
        (run/'operations.jsonl').touch()
        validate(run)
    write(out/'contract.json',dict(status='paired_inputs_sealed',conditions=['A','B'],alignment_frames=[30,270],policy=policy,
         no_evaluation_image_access=True,template_sha256=sha(freeze/case['template']),camera_sha256=sha(freeze/case['camera'])))
    print('PAIRED_ALIGNMENT_INPUTS_SEALED',out)


def run_blender(blender,run,stage):
    def pp(p):
        return subprocess.check_output(['wslpath','-w',str(p.resolve())],text=True).strip() if str(blender).lower().endswith('.exe') else str(p.resolve())
    command=[str(blender),'--background','--python-exit-code','1','--python',pp(HERE/'cost_place_blender.py'),'--','--run',pp(run),'--stage',stage]
    log=run/'logs'/f'{stage}.log'
    if log.exists():raise FileExistsError(log)
    started=time.perf_counter()
    try:
        with log.open('w') as stream:subprocess.run(command,stdout=stream,stderr=subprocess.STDOUT,check=True)
    finally:
        write(run/'logs'/f'{stage}-timing.json',dict(command=command,wall_seconds=time.perf_counter()-started,log_sha256=sha(log)))


def execute(root,out,blender):
    initialize(root,out)
    for condition in ['A','B']:
        run=out/condition
        run_blender(blender,run,'export')
        config=read(run/'run.json');config['placement_input_hashes']['geometry/export.json']=sha(run/'geometry/export.json');write(run/'run.json',config)
        subprocess.run(['g++','-O3','-shared','-fPIC',str(ROOT/'experiments/office48-sam3d-ab/reproduction/agent-run-001/raster.cpp'),'-o',str(run/'raster.so')],check=True)
        import post_align
        post_align.validate=validate
        post_align.fit(run,CASE)
        run_blender(blender,run,'import')
        run_blender(blender,run,'render')
    # Compare shared proxy inputs across the paired exports, not just their paths.
    import numpy as np
    for name in [f'occluders-{CASE}.npz',f'{CASE}-camera-30.npz',f'{CASE}-camera-270.npz']:
        with np.load(out/'A/geometry'/name) as a,np.load(out/'B/geometry'/name) as b:
            assert set(a.files)==set(b.files)
            assert all(np.array_equal(a[k],b[k]) for k in a.files),name
    write(out/'completion.json',dict(status='imported_and_aligned',conditions=['A','B'],alignment_frames=[30,270],
          same_occluders_and_cameras=True,geometry_edits=False,evaluation_performed=False,
          scenes={c:dict(path=relative(out/c/'scenes'/CASE/'scene.blend'),sha256=sha(out/c/'scenes'/CASE/'scene.blend')) for c in ['A','B']}))
    print('PAIRED_IMPORT_ALIGNMENT_COMPLETED',out)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--blender',type=Path,required=True)
    a=p.parse_args();execute(a.root.resolve(),a.out.resolve(),a.blender.resolve())
