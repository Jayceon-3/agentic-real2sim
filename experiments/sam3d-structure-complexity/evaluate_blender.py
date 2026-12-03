"""Render the eighteen preregistered A/B evaluation views sequentially on one GPU."""
import argparse
import importlib.util
import os
from pathlib import Path
import sys
import time
import traceback
from types import SimpleNamespace

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from post_common import ROOT, digest, event, read, write
from evaluate import validate_evaluation


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',type=Path,required=True)
    args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    out=args.run.resolve()
    contract,freeze,lock,candidates=validate_evaluation(out)
    spec=importlib.util.spec_from_file_location('fixed_ab_renderer',ROOT/'experiments/office48-sam3d-ab/scene.py')
    tool=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    batch=dict(status='running',pid=os.getpid(),tasks=[])
    started=time.perf_counter()
    try:
        for task in contract['order']:
            condition,identity=task['condition'],task['case']
            case=next(c for c in contract['cases'] if c['id']==identity)
            reference=next(c for c in lock['cases'] if c['id']==identity)
            candidate=next(c for c in candidates[condition]['candidates'] if c['case']==identity)
            scene=ROOT/contract['candidates'][condition]['run']/candidate['scene'].replace('\\','/')
            if digest(scene)!=candidate['scene_sha256']:
                raise ValueError('Candidate changed before evaluation render')
            row=dict(case=identity,condition=condition,status='running')
            batch['tasks'].append(row)
            write(out/'render-batch.json',batch)
            event(out,'evaluation_render_started',**row,frames=[v['frame'] for v in case['views']])
            adapter=dict(protocol=dict(image_size=contract['settings']['image_size']),
                         resources=dict(camera=dict(path=str(freeze/reference['camera']))))
            obj=dict(id=identity,instance_id=case['target_id'],views=case['views'])
            before=time.perf_counter()
            tool.render(SimpleNamespace(out=out/'renders'/condition/identity,
                                        lock=out/'evaluation-inputs-freeze.json',scene=scene,
                                        role='evaluation',label='A-procedural' if condition=='A' else 'B-seed-42',
                                        samples=contract['settings']['samples'],root=ROOT,device=contract['settings']['device']),adapter,obj)
            row.update(status='completed',wall_seconds=time.perf_counter()-before)
            event(out,'evaluation_render_completed',**row)
            write(out/'render-batch.json',batch)
        validate_evaluation(out)
        batch['status']='completed'
    except BaseException:
        batch['status']='failed'
        if batch['tasks']:batch['tasks'][-1]['status']='failed'
        (out/'logs/render-error.txt').write_text(traceback.format_exc(),encoding='utf-8')
        raise
    finally:
        batch['wall_seconds']=time.perf_counter()-started
        write(out/'render-batch.json',batch)
    print('FROZEN_AB_EVALUATION_RENDERED',len(batch['tasks']),'candidates',flush=True)


if __name__=='__main__':
    main()
