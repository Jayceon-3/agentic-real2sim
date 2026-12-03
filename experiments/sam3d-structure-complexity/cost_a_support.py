"""Meter a support-normalization decision and execute the unchanged A shape construction."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import time

def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,d):p.write_text(json.dumps(d,indent=2,allow_nan=False)+'\n')
START='# Check the evaluated asset before export, including all curves and modifiers.'
ASSERT='if abs(minimum.z) > .0001:'


def patched(source,dz):
    assert source.count(START)==source.count(ASSERT)==1
    begin=source.index(START);end=source.index(ASSERT)
    checks=source[begin:end]
    # Preserve all original construction/export code and the original tolerance.
    # The second evaluation measures actual transformed geometry, not edited bounds.
    block='\n# Generic whole-root support normalization; retain original shape construction.\n'
    block+=f'root.location.z += {dz!r}\n'+checks+'\n'
    result=source[:end]+block+source[end:]
    compile(result,'support-normalized-builder','exec')
    return result


def prepare(root):
    task=root/'A-task-001';source=task/'build.py'
    prior=root/'A-recovery-001/recovery-receipt.json'
    assert read(prior)['status']=='failed'
    log=(task/'builds/attempt-003/blender.log').read_text(errors='replace')
    marker='Caster support must lie at native Z=0: '
    import re
    values=re.findall(re.escape(marker)+r'([-+0-9.eE]+)',log)
    assert values,'Expected the recorded native support failure'
    minimum=float(values[-1]);assert abs(minimum)<.1
    assert sha(source)==sha(task/'builds/attempt-003/build_snapshot.py')
    out=root/'A-support-task-001';out.mkdir(exist_ok=False)
    contract=dict(original_builder_sha256=sha(source),minimum_z=minimum,
                  author_usage_sha256=sha(root/'A-author-002/usage-receipt.json'),
                  previous_recovery_sha256=sha(prior),blender_log_sha256=sha(task/'builds/attempt-003/blender.log'))
    write(out/'contract.json',contract)
    prompt='''# Metered A support-normalization decision

Use only this technical record. No tools, shell commands, subagents or other
files. The procedural author built a standalone chair, but its original export
guard requires evaluated min-Z=0 and instead measured the minimum below.
The construction has one parentless root with ordinary local/world Z alignment.
All target geometry is under that root. No room or B asset has been used.

Decide whether a single rigid translation of the entire root can satisfy the
support convention without changing shape, topology or materials. Return
approved, translation_z and rationale. translation_z must be the negative of
the measured minimum. If uncertain, set approved=false. Do not redesign parts,
relax the guard, set reported bounds to zero, or claim visual/physical validity.

A generic executor will insert the whole-root translation and rerun the original
evaluated-geometry bounds checks before the original unchanged tolerance guard.
This is a separately metered continuation after technical failures, not a clean
first-pass result. The original code, decisions, costs and logs stay preserved.

Technical record:
'''+json.dumps(contract,indent=2)
    (out/'prompt.md').write_text(prompt+'\n')
    write(out/'schema.json',dict(type='object',properties=dict(approved=dict(type='boolean'),
          translation_z=dict(type='number'),rationale=dict(type='string')),
          required=['approved','translation_z','rationale'],additionalProperties=False))
    print('A_SUPPORT_REPAIR_TASK_READY',out)


def build(root):
    task=root/'A-task-001';packet=root/'A-support-task-001';review=root/'A-support-review-001'
    contract=read(packet/'contract.json');decision=read(review/'decision.json');usage=read(review/'usage-receipt.json')
    assert sha(task/'build.py')==contract['original_builder_sha256']
    assert sha(root/'A-recovery-001/recovery-receipt.json')==contract['previous_recovery_sha256']
    assert sha(root/'A-author-002/usage-receipt.json')==contract['author_usage_sha256']
    assert usage['status']=='completed' and usage['usage'] is not None
    assert sha(review/'prompt.md')==sha(packet/'prompt.md')
    for name,digest in usage['artifacts'].items():assert sha(review/name)==digest
    old=read(root/'A-author-002/usage-receipt.json')
    for key in ['--model','-c']:
        assert usage['command'][usage['command'].index(key)+1]==old['command'][old['command'].index(key)+1]
    assert decision['approved'] is True
    dz=decision['translation_z'];assert isinstance(dz,(int,float)) and not isinstance(dz,bool)
    assert abs(dz+contract['minimum_z'])<1e-8,'Translation must cancel the measured minimum'
    text=patched((task/'build.py').read_text(),dz)
    out=root/'A-support-recovery-001';out.mkdir(exist_ok=False)
    (out/'adapter_snapshot.py').write_bytes(Path(__file__).read_bytes())
    builds=task/'builds';number=1
    while (builds/f'attempt-{number:03d}').exists():number+=1
    selected=builds/f'attempt-{number:03d}';selected.mkdir()
    script=selected/'build_snapshot.py';script.write_text(text)
    config=read(task/'task.json')
    def pp(p):
        return subprocess.check_output(['wslpath','-w',str(p.resolve())],text=True).strip() if config['blender'].lower().endswith('.exe') else str(p.resolve())
    command=[config['blender'],'--background','--factory-startup','--python-exit-code','1','--python',pp(script),'--','--out',pp(selected)]
    record=dict(status='failed',author_run='A-author-002',author_usage_sha256=sha(root/'A-author-002/usage-receipt.json'),
       author_decision_sha256=sha(root/'A-author-002/decision.json'),builder_sha256=sha(script),
       original_builder_sha256=sha(task/'build.py'),support_normalization=True,translation_z=dz,
       repair_usage_sha256=sha(review/'usage-receipt.json'),repair_contract=contract,
       adapter_sha256=sha(out/'adapter_snapshot.py'),
       original_authoring_failed=True,selected_attempt=str(selected.relative_to(task)),
       protocol_deviation='Metered support-normalization decision, generic rigid-root adapter and external execution after two recorded technical failure stages',
       scope='Original shape construction/export and guard remain unchanged; only root translation and repeated actual bounds evaluation are inserted. No new geometry or manual target redesign.')
    started=time.perf_counter()
    try:
        with (selected/'blender.log').open('w') as log:subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=180)
        for name in ['asset.blend','object.glb']:
            assert (selected/name).stat().st_size>0
        checks=read(selected/'generation-checks.json');assert abs(checks['support_min_z'])<=.0001
        record['status']='completed'
    finally:
        record['wall_seconds']=time.perf_counter()-started
        record['accounted_active_seconds']=old['wall_seconds']+read(root/'A-recovery-001/recovery-receipt.json')['wall_seconds']+usage['wall_seconds']+record['wall_seconds']
        record['within_original_active_time_cap']=record['accounted_active_seconds']<=1200
        write(selected/'build-receipt.json',dict(status=record['status'],wall_seconds=record['wall_seconds'],command=command,builder_sha256=sha(script)))
        write(out/'recovery-receipt.json',record)
    print('A_SUPPORT_BUILD_COMPLETED',selected)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stage',choices=['prepare','build']);p.add_argument('--root',type=Path,required=True)
    a=p.parse_args();root=a.root.resolve()
    (prepare if a.stage=='prepare' else build)(root)


if __name__=='__main__':main()
