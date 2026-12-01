"""Run the fixed-original A experiment in explicit development/freeze/evaluation stages."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace

from a_common import HERE, ROOT, digest, event, read, validate_freeze, validate_run, write
import run as scoring


def execute(run, command, name):
    log = run / 'logs' / (name + '.log')
    if log.exists():
        raise FileExistsError('Preserve prior attempts; select a new run: ' + str(log))
    started = time.perf_counter()
    event(run, 'command_start', command=command, log=str(log.relative_to(run)))
    with log.open('w', encoding='utf-8') as stream:
        result = subprocess.run(command, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT)
    event(run, 'command_end', command=command, returncode=result.returncode,
          wall_seconds=time.perf_counter() - started)
    result.check_returncode()


def blender(run, executable, stage, identity=None):
    if not executable:
        raise ValueError('--blender is required')
    values = [str(HERE / 'a_blender.py'), str(run)]
    if str(executable).lower().endswith('.exe') and sys.platform == 'linux':
        values = [subprocess.check_output(['wslpath', '-w', p], text=True).strip() for p in values]
    command = [str(executable), '--background', '--factory-startup', '--threads', '4',
               '--python-exit-code', '1', '--python', values[0], '--', '--run', values[1], '--stage', stage]
    if identity:
        command += ['--object', identity]
    execute(run, command, stage + ('-' + identity if identity else ''))


def initialize(args):
    lock = args.lock.resolve()
    scoring.load_lock(lock, ROOT)
    args.run.mkdir(parents=True, exist_ok=False)
    for name in ['logs', 'optimization', 'placements', 'review']:
        (args.run / name).mkdir()
    sources = [HERE / name for name in ['a.py', 'a_common.py', 'a_align.py', 'a_blender.py', 'scene.py', 'run.py', 'reproduction/agent-run-001/raster.cpp']]
    write(args.run / 'run.json', dict(condition='A', assets='fixed original authored geometry',
          lock=lock.relative_to(ROOT).as_posix(), lock_sha256=digest(lock), device=args.device, samples=32, planned_runs=1,
          source_code_sha256={str(p.relative_to(HERE)): digest(p) for p in sources},
          placement_config_sha256=digest(ROOT / 'configs/office48_placement_v1.json'),
          evaluation_policy='Fixed views, not strictly unseen; no evaluation feedback for placement'))
    review = {name: dict(reviewed=False, reviewer='', scene_sha256='', evidence=[],
                        observations='', unresolved_static_issues='') for name in ['cabinet', 'chair']}
    write(args.run / 'review/review.json', review)
    event(args.run, 'initialize', condition='A', independent_asset_runs=1)


def freeze(run):
    config, lock_path, lock = validate_run(run)
    if (run / 'frozen-candidates.json').exists():
        raise FileExistsError('A is already frozen')
    review_path = run / 'review/review.json'
    reviews = read(review_path)
    rows = []
    for identity in ['cabinet', 'chair']:
        scene = run / 'scenes' / identity / 'scene.blend'
        build_path = scene.parent / 'build.json'
        build = read(build_path)
        render_path = run / 'renders/alignment' / identity / 'render.json'
        render = read(render_path)
        placement = run / 'placements' / (identity + '.json')
        review = reviews[identity]
        if (build['status'] != 'passed' or build['scene_sha256'] != digest(scene)
                or build['placement_sha256'] != digest(placement)
                or render['status'] != 'completed' or render['scene_sha256'] != digest(scene)
                or render['role'] != 'alignment' or render['lock_sha256'] != digest(lock_path)
                or len(render['views']) != 2):
            raise ValueError('Incomplete or stale A development evidence: ' + identity)
        if not (review['reviewed'] is True and review['reviewer'].strip()
                and review['scene_sha256'] == digest(scene) and review['observations'].strip()
                and review['unresolved_static_issues'].strip() and review['evidence']):
            raise ValueError('Review geometry, source-aligned renders and static issues before freeze: ' + identity)
        expected_frames = {v['frame'] for o in lock['objects'] if o['id'] == identity for v in o['views'] if v['role'] == 'alignment'}
        if ({v['frame'] for v in render['views']} != expected_frames or render['samples'] != 32
                or render['device'] != config['device'] or render['camera_check']['frames_checked'] != 303):
            raise ValueError('Development render settings differ from the protocol')
        for view in render['views']:
            for key in ('rgb', 'mask'):
                if digest(render_path.parent / view[key]) != view[key + '_sha256']:
                    raise ValueError('Development image changed')
        evidence = []
        for path in review['evidence']:
            file = (run / path).resolve()
            file.relative_to(run)
            evidence.append(dict(path=path, sha256=digest(file)))
        inspection = read(run / 'review' / identity / 'inspection.json')
        if inspection['scene_sha256'] != digest(scene):
            raise ValueError('Stale isolated geometry inspection')
        for image in inspection['images']:
            if digest(run / image['path']) != image['sha256']:
                raise ValueError('Isolated geometry image changed')
        diagnostics = scene.parent / 'target_placement_summary.json'
        if read(diagnostics)['scene_sha256'] != digest(scene):
            raise ValueError('Stale static diagnostics')
        row = dict(object=identity, evidence=evidence, static_diagnostics=read(diagnostics))
        for key, path in [('scene', scene), ('placement', placement), ('build_report', build_path), ('review', review_path)]:
            row[key] = str(path.relative_to(run))
            row[key + '_sha256'] = digest(path)
        rows.append(row)
    write(run / 'frozen-candidates.json', dict(condition='A', lock_sha256=digest(lock_path),
          frozen_at=datetime.now(timezone.utc).isoformat(), candidates=rows,
          evaluation_feedback_used_for_alignment=False))
    event(run, 'freeze', candidates=2)


def report(run, b_scores):
    config, lock, _, frozen = validate_freeze(run)
    paths = [run / 'metrics/evaluation' / obj / 'scores.json' for obj in ['cabinet', 'chair']]
    for obj, path in zip(['cabinet', 'chair'], paths):
        score = read(path)
        record = next(r for r in frozen['candidates'] if r['object'] == obj)
        if score['scene_sha256'] != record['scene_sha256'] or score['label'] != 'A-run-1':
            raise ValueError('A score does not match frozen scene')
    for path in b_scores:
        if not read(path)['label'].startswith('B-seed-'):
            raise ValueError('--b-scores accepts B candidates only')
    if b_scores and config['device'] != 'CUDA':
        raise ValueError('Existing B production used CUDA; matched A/B reporting requires CUDA')
    scoring.summarize(SimpleNamespace(scores=paths + b_scores, out=run / 'summary', a_runs=1))
    groups = read(run / 'summary/summary.json')['groups']
    differences = []
    for obj in ['cabinet', 'chair']:
        a = next(g for g in groups if g['object'] == obj and g['method'] == 'A')
        b = next((g for g in groups if g['object'] == obj and g['method'] == 'B'), None)
        differences.append(dict(object=obj, A=a, B=b, delta_B_minus_A=b['mean_iou']-a['mean_iou'] if b else None))
    write(run / 'summary/comparison.json', dict(objects=differences,
          scope='One fixed A asset per target versus SAM asset seeds; no independent agent-run or significance claim.'))
    event(run, 'report_complete', comparison=differences)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage', choices=['init', 'prepare', 'align', 'build', 'development', 'freeze', 'evaluate', 'report'])
    p.add_argument('--run', type=Path, required=True)
    p.add_argument('--lock', type=Path)
    p.add_argument('--device', choices=['CPU', 'CUDA'], default='CUDA')
    p.add_argument('--blender', type=Path)
    p.add_argument('--compiler', default='g++')
    p.add_argument('--b-scores', type=Path, nargs='*', default=[])
    args = p.parse_args()
    args.run = args.run.resolve()
    if args.stage == 'init':
        if args.lock is None:
            p.error('init requires --lock')
        initialize(args)
        return
    config, lock, value = validate_run(args.run)
    if args.stage in ['prepare', 'align', 'build', 'development'] and (args.run / 'frozen-candidates.json').exists():
        raise ValueError('Development cannot resume after freeze')
    if args.stage == 'prepare':
        execute(args.run, [args.compiler, '-O3', '-shared', '-fPIC', '-o', str(args.run / 'raster.so'),
                str(HERE / 'reproduction/agent-run-001/raster.cpp')], 'compile-raster')
        blender(args.run, args.blender, 'prepare')
    elif args.stage == 'align':
        for obj in ['cabinet', 'chair']:
            execute(args.run, [sys.executable, str(HERE / 'a_align.py'), '--run', str(args.run), '--object', obj], 'align-' + obj)
    elif args.stage == 'build':
        for obj in ['cabinet', 'chair']:
            blender(args.run, args.blender, 'build', obj)
    elif args.stage in ['development', 'evaluate']:
        role = 'alignment' if args.stage == 'development' else 'evaluation'
        if role == 'evaluation':
            validate_freeze(args.run)
        for obj in ['cabinet', 'chair']:
            if role == 'alignment':
                blender(args.run, args.blender, 'inspection', obj)
            blender(args.run, args.blender, role, obj)
            scoring.score(SimpleNamespace(root=ROOT, lock=lock, renders=args.run / 'renders' / role / obj,
                          out=args.run / 'metrics' / role / obj))
        event(args.run, 'score_complete', role=role)
    elif args.stage == 'freeze':
        freeze(args.run)
    else:
        report(args.run, args.b_scores)


if __name__ == '__main__':
    main()
