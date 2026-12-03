#!/usr/bin/env python3
"""Run selected frozen generation packets serially in one SAM 3D Objects session."""
import argparse
from datetime import datetime, timezone
import gc
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import time
import traceback

CASES={'desk':'furniture/desk','operator-chair':'furniture/chair-operator','chandelier':'lighting/chandelier'}


def read(path):return json.loads(path.read_text(encoding='utf-8'))
def digest(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def write(path,value):
    temp=path.with_suffix(path.suffix+'.tmp')
    temp.write_text(json.dumps(value,indent=2,allow_nan=False)+'\n',encoding='utf-8');temp.replace(path)


def local(bundle,name):
    path=(bundle/name).resolve();path.relative_to(bundle.resolve());return path


def verify(bundle):
    from PIL import Image
    import numpy as np
    manifest=read(bundle/'manifest.json')
    if manifest['schema_version']!=1 or manifest['mode']!='resident_reuse':
        raise ValueError('Unsupported generation bundle')
    for name,sha in manifest['files'].items():
        if digest(local(bundle,name))!=sha:raise ValueError('Bundle file changed: '+name)
    if 'source-freeze.json' not in manifest['files'] or digest(local(bundle,'source-freeze.json'))!=manifest['source_freeze_sha256']:
        raise ValueError('Source freeze identity differs')
    frozen=read(local(bundle,'source-freeze.json'))
    frozen_cases={c['id']:c for c in frozen['cases']}
    if set(frozen_cases)!=set(CASES):raise ValueError('Wrong source-freeze cases')
    requests=manifest['requests']
    identities=[r['case'] for r in requests]
    if not identities or len(set(identities))!=len(identities) or set(identities)-set(CASES):
        raise ValueError('Expected a nonempty, distinct subset of the frozen Office48 cases')
    if manifest.get('planned_attempts',len(requests))!=len(requests):
        raise ValueError('Planned attempt count differs from bound requests')
    for row in requests:
        if row['seed']!=42 or row['object_id']!=CASES[row['case']]:raise ValueError('Wrong object/seed')
        for key in ['image','mask','input_metadata']:
            if row[key] not in manifest['files']:raise ValueError('Unbound request file')
        with Image.open(local(bundle,row['image'])) as image:
            if image.mode!='RGB' or image.size!=(1280,720):raise ValueError('Expected native RGB image')
        with Image.open(local(bundle,row['mask'])) as mask:
            values=np.array(mask)
            if mask.mode!='L' or mask.size!=(1280,720) or not np.isin(values,[0,255]).all() or not (values>0).any():
                raise ValueError('Expected nonempty native binary mask')
        original=frozen_cases[row['case']]
        generations=[v for v in original['views'] if v['role']=='generation']
        if len(generations)!=1 or original['target_id']!=row['object_id']:
            raise ValueError('Wrong frozen generation target')
        generation=generations[0]
        for key in ['image','mask']:
            if digest(local(bundle,row[key]))!=frozen['files'][generation[key]]:
                raise ValueError('Packet differs from frozen generation evidence')
        metadata=read(local(bundle,row['input_metadata']))
        if (metadata['object_id']!=row['object_id'] or metadata['frozen_lock_sha256']!=manifest['source_freeze_sha256']
                or metadata['frame']!=generation['frame']):
            raise ValueError('Input metadata differs from the frozen source')
    for name in ['code/run_b.py','code/infer.py']:
        if name not in manifest['files']:raise ValueError('Missing bound code snapshot')
    return manifest


def wrapper_module(path,project_root):
    spec=importlib.util.spec_from_file_location('structure_b_infer',path)
    wrapper=importlib.util.module_from_spec(spec);spec.loader.exec_module(wrapper)
    # Relocated snapshot: explicit root only controls parent-project Git provenance.
    wrapper.PROJECT=project_root
    return wrapper


def generate(args):
    manifest=verify(args.bundle)
    if args.verify_only:
        print(f'B_BUNDLE_VERIFIED {len(manifest["requests"])} request(s); seed 42; no model or CUDA loaded');return
    if args.upstream is None or args.checkpoint is None or args.out is None:
        raise ValueError('Generation/validate-only requires --upstream, --checkpoint and --out')
    if args.out.exists():raise FileExistsError('Use a new output directory; failed attempts are preserved')
    if args.bundle==args.out or args.bundle in args.out.parents:
        raise ValueError('Generation output must be outside the immutable input bundle')
    costs=None
    if getattr(args,'cost_ledger',None) is not None:
        if args.validate_only:raise ValueError('Cost collection requires a real generation batch, not validate-only')
        if 'code/costs.py' not in manifest['files']:
            raise ValueError('Repack inputs to bind code/costs.py before using --cost-ledger')
        spec=importlib.util.spec_from_file_location('structure_b_costs',local(args.bundle,'code/costs.py'))
        costs=importlib.util.module_from_spec(spec);spec.loader.exec_module(costs)
        events=costs.Ledger(args.cost_ledger).events()  # Check before any model use.
        if not {r['case'] for r in manifest['requests']}<=set(events[0]['cases']) or any(e['event']=='sam_batch' for e in events):
            raise ValueError('Cost ledger has incompatible cases or already contains a SAM batch')
    wrapper=wrapper_module(local(args.bundle,'code/infer.py'),args.project_root)
    args.out.mkdir(parents=True)
    shutil.copy2(args.bundle/'manifest.json',args.out/'input-manifest.snapshot.json')
    shutil.copy2(Path(__file__),args.out/'runner_snapshot.py')
    session=wrapper.InferenceSession()  # Exactly one session, before the request loop.
    report=dict(status='running',mode='validate_only' if args.validate_only else 'resident_reuse',
        started_at=datetime.now(timezone.utc).isoformat(),pid=os.getpid(),session_object_id=id(session),
        bundle_manifest_sha256=digest(args.bundle/'manifest.json'),
        source_freeze_sha256=manifest['source_freeze_sha256'],
        slurm_job_id=os.environ.get('SLURM_JOB_ID'),planned_attempts=len(manifest['requests']),quality_acceptance='not_assessed',
        requests=[dict(case=r['case'],object_id=r['object_id'],seed=42,status='not_started') for r in manifest['requests']])
    write(args.out/'batch.json',report);start=time.perf_counter();model_id=None
    try:
        for index,request in enumerate(manifest['requests']):
            if digest(args.bundle/'manifest.json')!=report['bundle_manifest_sha256']:
                raise ValueError('Bundle manifest changed')
            verify(args.bundle)
            row=report['requests'][index];row.update(status='running',session_object_id=id(session))
            write(args.out/'batch.json',report)
            output=args.out/request['case']
            argv=['--image',str(local(args.bundle,request['image'])),
                '--mask',str(local(args.bundle,request['mask'])),
                '--input-metadata',str(local(args.bundle,request['input_metadata'])),
                '--object-id',request['object_id'],'--seed','42','--upstream',str(args.upstream),
                '--checkpoint',str(args.checkpoint),'--out',str(output),'--events']
            if args.cuda_home:argv+=['--cuda-home',str(args.cuda_home)]
            if args.validate_only:argv+=['--validate-only']
            before=time.perf_counter()
            if wrapper.run(wrapper.arguments(argv),session=session)!=0:raise RuntimeError('Wrapper failed')
            request_report=read(output/'report.json')
            if args.validate_only:
                if request_report['status']!='validated_only':raise RuntimeError('Validation did not complete')
            else:
                import torch
                gc.collect();torch.cuda.synchronize()
                if request_report['status']!='completed' or request_report['session']['reused']!=(index>0):
                    raise RuntimeError('Unexpected model-reuse status')
                if index==0:model_id=id(session.model)
                if session.model is None or id(session.model)!=model_id:raise RuntimeError('Model instance changed')
                artifacts=read(output/'artifacts.json')
                for name in ['object.glb','pose.json']:
                    if not (output/name).is_file() or (output/name).stat().st_size==0 or digest(output/name)!=artifacts[name]['sha256']:
                        raise RuntimeError('Missing or changed asset artifact: '+name)
                row.update(reused=index>0,model_instance_id=model_id,
                    torch_allocated_after_cleanup_bytes=torch.cuda.memory_allocated(),
                    torch_reserved_after_cleanup_bytes=torch.cuda.memory_reserved())
            row.update(status='validated_only' if args.validate_only else 'completed',
                wall_with_cleanup_seconds=time.perf_counter()-before,timings_seconds=request_report['timings_seconds'])
            write(args.out/'batch.json',report)
        report['status']='validated_only' if args.validate_only else 'completed'
    except BaseException:
        report['status']='failed_or_interrupted'
        for row in report['requests']:
            if row['status']=='running':row['status']='failed_or_interrupted'
        (args.out/'error.txt').write_text(traceback.format_exc(),encoding='utf-8')
        raise
    finally:
        report.update(finished_at=datetime.now(timezone.utc).isoformat(),total_wall_seconds=time.perf_counter()-start,
            timing_scope='Batch after immutable-bundle preflight through request cleanup; includes first runtime import/model load, excludes queue/interpreter startup. Do not sum nested phases.',
            startup_accounting='Charge startup to the actual attempted requests, including failures; do not divide by historical or not-started targets.')
        write(args.out/'batch.json',report)
        if costs is not None:
            try:
                costs.import_sam_batch(costs.Ledger(args.cost_ledger),args.out/'batch.json')
            except Exception:
                (args.out/'cost-import-error.txt').write_text(traceback.format_exc(),encoding='utf-8')
                # Preserve the original model failure when collection also failed.
                if report['status']=='completed':raise


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--bundle',type=Path,required=True)
    p.add_argument('--project-root',type=Path,default=Path.cwd())
    p.add_argument('--out',type=Path)
    p.add_argument('--upstream',type=Path)
    p.add_argument('--checkpoint',type=Path)
    p.add_argument('--cuda-home',type=Path)
    p.add_argument('--cost-ledger',type=Path,help='Existing prospective ledger; import terminal runtime evidence only')
    mode=p.add_mutually_exclusive_group();mode.add_argument('--verify-only',action='store_true');mode.add_argument('--validate-only',action='store_true')
    args=p.parse_args()
    for key in ['bundle','project_root','out','upstream','checkpoint','cuda_home','cost_ledger']:
        if getattr(args,key) is not None:setattr(args,key,getattr(args,key).expanduser().resolve())
    generate(args)


if __name__=='__main__':
    def terminate(signum,frame):
        raise KeyboardInterrupt('Received SIGTERM')
    signal.signal(signal.SIGTERM,terminate)
    main()
