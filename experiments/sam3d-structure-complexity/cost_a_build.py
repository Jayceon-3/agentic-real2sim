"""Generic empty-scene Blender launcher; contains no target construction code."""
import hashlib
import json
from pathlib import Path
import subprocess
import time


def main():
    work=Path(__file__).resolve().parent
    config=json.loads((work/'task.json').read_text())
    builder=work/'build.py'
    if not builder.is_file():raise FileNotFoundError('Write build.py before invoking this launcher')
    builds=work/'builds';builds.mkdir(exist_ok=True)
    number=1
    while (builds/f'attempt-{number:03d}').exists():number+=1
    out=builds/f'attempt-{number:03d}';out.mkdir()
    snapshot=out/'build_snapshot.py';snapshot.write_bytes(builder.read_bytes())
    def platform_path(p):
        if config['blender'].lower().endswith('.exe'):
            return subprocess.check_output(['wslpath','-w',str(p.resolve())],text=True).strip()
        return str(p.resolve())
    command=[config['blender'],'--background','--factory-startup','--python-exit-code','1',
             '--python',platform_path(snapshot),'--','--out',platform_path(out)]
    record=dict(status='failed',command=command,builder_sha256=hashlib.sha256(snapshot.read_bytes()).hexdigest())
    started=time.perf_counter()
    try:
        with (out/'blender.log').open('w') as log:
            subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=180)
        for name in ['asset.blend','object.glb']:
            p=out/name
            if not p.is_file() or p.stat().st_size==0:raise ValueError('Missing asset output: '+name)
        record['status']='completed'
    finally:
        record['wall_seconds']=time.perf_counter()-started
        (out/'build-receipt.json').write_text(json.dumps(record,indent=2)+'\n')
    print('BUILD_COMPLETED',out.relative_to(work))


if __name__=='__main__':main()
