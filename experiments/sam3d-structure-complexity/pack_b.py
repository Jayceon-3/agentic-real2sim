"""Build a portable generation-only bundle from selected frozen Office48 cases."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tarfile

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent


def read(path):return json.loads(path.read_text())
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def write(path,value):path.write_text(json.dumps(value,indent=2)+'\n')


def pack(preparation,out,cases=None):
    frozen=preparation/'frozen-v1';lock=read(frozen/'lock.json')
    if out.exists() or out.with_suffix('.tar.gz').exists():raise FileExistsError('Choose a new bundle name')
    if {c['id'] for c in lock['cases']}!={'desk','operator-chair','chandelier'}:raise ValueError('Wrong shared cases')
    selected=[c['id'] for c in lock['cases']] if cases is None else list(cases)
    if not selected or len(set(selected))!=len(selected) or set(selected)-{c['id'] for c in lock['cases']}:
        raise ValueError('Select distinct, nonempty frozen case IDs')
    for name,sha in lock['files'].items():
        path=(frozen/name).resolve();path.relative_to(frozen.resolve())
        if digest(path)!=sha:raise ValueError('Frozen source file changed: '+name)
    out.mkdir(parents=True);files={};requests=[]
    def copy(source,name):
        path=out/name;path.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,path);files[name]=digest(path)
        if files[name]!=digest(source):raise ValueError('Copy changed')
    by_id={c['id']:c for c in lock['cases']}
    for identity in selected:
        case=by_id[identity]
        generation=next(v for v in case['views'] if v['role']=='generation')
        name=case['id'];packet=preparation/'branch-inputs/B'/name
        for field,filename in [('image','rgb.png'),('mask','mask.png')]:
            if digest(packet/filename)!=digest(frozen/generation[field]):raise ValueError('Generation packet differs from frozen source')
            copy(packet/filename,f'{name}/{filename}')
        copy(packet/'input-metadata.json',f'{name}/input-metadata.json')
        copy(packet/'shared-priors.json',f'{name}/shared-priors.json')
        requests.append(dict(case=name,object_id=case['target_id'],seed=42,image=f'{name}/rgb.png',mask=f'{name}/mask.png',input_metadata=f'{name}/input-metadata.json',
             study_enrollment=case['group_status']))
    for source,name in [(HERE/'run_b.py','code/run_b.py'),(ROOT/'scripts/sam3d_objects/infer.py','code/infer.py'),
                        (ROOT/'scripts/sam3d_objects/costs.py','code/costs.py'),
                        (ROOT/'scripts/sam3d_objects/codex_usage.py','code/codex_usage.py'),
                        (ROOT/'prompts/operator_chair_cost_B_dispatch_v1.md','prompts/B-dispatch.md'),
                        (ROOT/'prompts/operator_chair_cost_B_dispatch.schema.json','prompts/B-dispatch.schema.json'),
                        (HERE/'run_b.sbatch','code/run_b.sbatch'),(frozen/'lock.json','source-freeze.json')]:copy(source,name)
    write(out/'manifest.json',dict(schema_version=1,mode='resident_reuse',requests=requests,files=files,
         source_freeze_sha256=digest(frozen/'lock.json'),planned_attempts=len(requests),
         scope='Generation-only portable inputs. No evaluation masks or new model outputs included.',
         limits='Desk remains rubric-borderline; monitor deferred. Existing annotation/view limits remain in source-freeze.json.'))
    (out/'README.md').write_text(f'''# Frozen SAM 3D B inputs

Run `code/run_b.py --bundle THIS_DIRECTORY --verify-only` for input verification.
The bundled runner uses one process/session/model for {len(requests)} seed-42
request(s). Selected cases: {', '.join(selected)}.
`code/run_b.sbatch` uses the repository's existing Great Lakes env.sh.
All paths in the generation manifest are relative to this bundle. The source
freeze is provenance; full frozen evaluator inputs are distributed separately.
Optional `--cost-ledger PATH` imports runtime receipts into an existing prospective
cost ledger after a terminal real generation batch. It does not start full agent
workflow clocks or infer missing token usage. See scripts/sam3d_objects/COST_COLLECTION.md.
No evaluation masks, weights or new model outputs are included here. Do not
extract over an existing bundle or overwrite a previous generation directory.
''')
    archive=out.with_suffix('.tar.gz')
    with tarfile.open(archive,'x:gz') as tar:tar.add(out,arcname=out.name)
    checksum=Path(str(archive)+'.sha256')
    checksum.write_text(digest(archive)+'  '+archive.name+'\n')
    print('B_BUNDLE',out);print('B_ARCHIVE',archive);print('SHA256',digest(archive))
    return archive


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--preparation',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--cases',nargs='+',choices=['desk','operator-chair','chandelier'],
                   help='Optional subset/order; default is all three frozen cases')
    a=p.parse_args();pack(a.preparation.resolve(),a.out.resolve(),a.cases)


if __name__=='__main__':main()
