"""Prepare an isolated source-only authoring packet and collect its new A export."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,d):p.write_text(json.dumps(d,indent=2,allow_nan=False)+'\n')


def prepare(root,blender):
    if not blender.is_file():raise FileNotFoundError(blender)
    packet=root/'b-inputs-001';manifest=read(packet/'manifest.json')
    for name,digest in manifest['files'].items():
        p=(packet/name).resolve();p.relative_to(packet.resolve());assert sha(p)==digest,name
    assert len(manifest['requests'])==1 and manifest['requests'][0]['case']=='operator-chair'
    assert read(root/'B-native-assets-freeze.json')['status']=='frozen_for_matched_evaluation'
    task=root/'A-task-001';task.mkdir(exist_ok=False)
    for name in ['rgb.png','mask.png','input-metadata.json','shared-priors.json']:
        shutil.copy2(packet/'operator-chair'/name,task/name)
    shutil.copy2(Path(__file__).with_name('cost_a_build.py'),task/'run_build.py')
    (task/'AGENTS.md').write_text('''# Source-only procedural authoring task

Read only this directory and the attached source images. Do not read parent
directories, old target code/assets, B results, prior sessions or evaluation data.
Keep writes here. Preserve all draft build directories. No subagents, catalog
retrieval, image-to-3D calls or external downloads. Use the supplied generic
launcher without modification. Repository-authored text must be English.
''')
    write(task/'task.json',dict(case='operator-chair',object_id='furniture/chair-operator',
          source_frame=225,blender=str(blender.resolve()),source_freeze_sha256=manifest['source_freeze_sha256'],
          asset_cap_seconds=1200,native_review='Separate matched six-view review after authoring',
          note='Fresh source-only agent task; known-object cost supplement, not an unseen generalization test'))
    inputs={name:sha(task/name) for name in ['rgb.png','mask.png','input-metadata.json','shared-priors.json','run_build.py','AGENTS.md','task.json']}
    config=dict(status='prepared',files=inputs,task='A-task-001',
                b_freeze_sha256=sha(root/'B-native-assets-freeze.json'),
                isolation='Fresh CLI context and source-only prompt/workdir; not an OS-enforced read whitelist')
    for source,destination in [('operator_chair_cost_A_author_v1.md','A-author-prompt.md'),
                               ('operator_chair_cost_A_author.schema.json','A-author-schema.json')]:
        p=root/destination
        if p.exists():raise FileExistsError(p)
        shutil.copy2(ROOT/'prompts'/source,p);config[destination+'_sha256']=sha(p)
    write(root/'A-task-contract.json',config)
    print('A_SOURCE_ONLY_TASK_READY',task)


def recover(root,author_run,recovery_run):
    author=(root/author_run).resolve();out=(root/recovery_run).resolve()
    assert author.parent==out.parent==root.resolve()
    task=root/'A-task-001';contract=read(root/'A-task-contract.json')
    for name,digest in contract['files'].items():assert sha(task/name)==digest,name
    decision=read(author/'decision.json');receipt=read(author/'usage-receipt.json')
    assert decision['status']=='failed' and receipt['status']=='completed' and receipt['usage'] is not None
    assert any('WSL' in s for s in decision.get('limitations',[])), 'This recovery is limited to the recorded WSL launch failure'
    previous=(task/decision['selected_attempt']).resolve();previous.relative_to((task/'builds').resolve())
    builder_hash=sha(task/'build.py')
    assert builder_hash==sha(previous/'build_snapshot.py'),'Do not change authored geometry during infrastructure recovery'
    out.mkdir(exist_ok=False)
    before=set((task/'builds').iterdir());started=time.perf_counter()
    record=dict(status='failed',author_run=author_run,author_usage_sha256=sha(author/'usage-receipt.json'),
                author_decision_sha256=sha(author/'decision.json'),builder_sha256=builder_hash,
                protocol_deviation='External terminal execution of unchanged authored code after WSL launch failure inside the CLI task',
                llm_invoked_by_recovery=False,original_authoring_failed=True)
    try:
        with (out/'launcher.log').open('w') as log:
            subprocess.run([sys.executable,str(task/'run_build.py')],cwd=task,
                           stdout=log,stderr=subprocess.STDOUT,check=True,timeout=210)
        attempts=set((task/'builds').iterdir())-before
        assert len(attempts)==1,'Expected one new tool attempt'
        selected=attempts.pop()
        assert read(selected/'build-receipt.json')['status']=='completed'
        assert sha(selected/'build_snapshot.py')==builder_hash==sha(task/'build.py')
        record.update(status='completed',selected_attempt=str(selected.relative_to(task)))
    finally:
        record['wall_seconds']=time.perf_counter()-started
        record['author_plus_recovery_seconds']=receipt['wall_seconds']+record['wall_seconds']
        record['within_original_active_time_cap']=record['author_plus_recovery_seconds']<=1200
        write(out/'recovery-receipt.json',record)
    print('A_EXTERNAL_BUILD_RECOVERED',out)


def collect(root,author_run='A-author-001',recovery_run=None):
    author=(root/author_run).resolve()
    assert author.parent==root.resolve(),'Author run must be a direct child of the cost root'
    task=root/'A-task-001';contract=read(root/'A-task-contract.json')
    for name,digest in contract['files'].items():assert sha(task/name)==digest,name
    for name in ['A-author-prompt.md','A-author-schema.json']:assert sha(root/name)==contract[name+'_sha256']
    receipt=author/'usage-receipt.json';r=read(receipt)
    assert r['status']=='completed' and r['usage'] is not None
    assert r['wall_seconds']<=1200,'Authoring exceeded the fixed 20-minute cap'
    bcommand=read(root/'B-dispatch-002/usage-receipt.json')['command']
    for key in ['--model','-c']:
        assert r['command'][r['command'].index(key)+1]==bcommand[bcommand.index(key)+1], 'A/B model or reasoning setting differs'
    assert sha(author/'prompt.md')==sha(root/'A-author-prompt.md')
    for name,digest in r['artifacts'].items():assert sha(author/name)==digest
    decision=read(author/'decision.json');recovery=None
    selected_name=decision['selected_attempt']
    if recovery_run is None:
        assert decision['status']=='completed'
    else:
        recovery_path=(root/recovery_run).resolve();assert recovery_path.parent==root.resolve()
        recovery=read(recovery_path/'recovery-receipt.json')
        assert decision['status']=='failed' and recovery['status']=='completed'
        assert recovery['author_run']==author_run and recovery['author_usage_sha256']==sha(receipt)
        assert recovery['author_decision_sha256']==sha(author/'decision.json')
        assert recovery['within_original_active_time_cap'] and recovery.get('accounted_active_seconds',r['wall_seconds']+recovery['wall_seconds'])<=1200
        selected_name=recovery['selected_attempt']
    selected=(task/selected_name).resolve();selected.relative_to((task/'builds').resolve())
    assert read(selected/'build-receipt.json')['status']=='completed'
    if recovery is not None:
        assert sha(selected/'build_snapshot.py')==recovery['builder_sha256']
        if recovery.get('support_normalization'):
            from cost_a_support import patched
            assert sha(task/'build.py')==recovery['original_builder_sha256']
            expected=patched((task/'build.py').read_text(),recovery['translation_z'])
            assert (selected/'build_snapshot.py').read_text()==expected
            assert sha(root/'A-support-review-001/usage-receipt.json')==recovery['repair_usage_sha256']
            assert sha(root/'A-recovery-001/recovery-receipt.json')==recovery['repair_contract']['previous_recovery_sha256']
        else:assert recovery['builder_sha256']==sha(task/'build.py')
    glb=selected/'object.glb'
    with glb.open('rb') as stream:magic,version,length=struct.unpack('<4sII',stream.read(12))
    assert magic==b'glTF' and version==2 and length==glb.stat().st_size
    assert (selected/'asset.blend').stat().st_size>0
    out=root/'A-generation-001';out.mkdir(exist_ok=False)
    for name in ['object.glb','asset.blend','build_snapshot.py','build-receipt.json','blender.log']:
        shutil.copy2(selected/name,out/name)
    write(out/'generation-receipt.json',dict(status='generated_pending_matched_native_review',condition='A',
          case='operator-chair',files={p.name:sha(p) for p in out.iterdir() if p.is_file()},
          task_contract_sha256=sha(root/'A-task-contract.json'),author_usage_sha256=sha(receipt),author_run=author_run,
          selected_attempt=selected_name,native_front=decision['native_front'],external_recovery=recovery,
          scope='Authoring CLI includes its Blender tool calls; do not add their durations again. Native final review, placement and evaluation are separate.',
          limits='Fresh task on a previously studied object. Source-only permissions are declared, not OS read isolation. All drafts and failed attempts remain in A-task-001.'))
    print('A_GENERATION_COLLECTED',out)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stage',choices=['prepare','recover','collect'])
    p.add_argument('--root',type=Path,required=True);p.add_argument('--blender',type=Path)
    p.add_argument('--author-run',default='A-author-001',help='Preserved CLI attempt directory to collect')
    p.add_argument('--recovery-run',help='Explicit external tool recovery directory; earlier failures are retained')
    a=p.parse_args()
    if a.stage=='prepare':
        if a.blender is None:raise ValueError('--blender is required')
        prepare(a.root.resolve(),a.blender)
    elif a.stage=='recover':
        if not a.recovery_run:raise ValueError('--recovery-run is required')
        recover(a.root.resolve(),a.author_run,a.recovery_run)
    else:collect(a.root.resolve(),a.author_run,a.recovery_run)


if __name__=='__main__':main()
