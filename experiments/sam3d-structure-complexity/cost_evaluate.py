"""Check, freeze and evaluate the matched operator-chair cost-supplement scenes."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess
import time

from cost_place import ROOT, HERE, CASE, read, write, sha, relative, validate
from evaluate import evaluation_views, validate_render, complete_mean, write_csv

FRAMES = [45, 240, 302]
METRICS = ('mask_iou', 'boundary_iou', 'precision', 'recall')


def checked_hashes(base, files):
    for name, checksum in files.items():
        path = (base / name).resolve()
        path.relative_to(base.resolve())
        if sha(path) != checksum:
            raise ValueError('Frozen evaluation input changed: ' + name)


def selected_views(case):
    views = evaluation_views(case)
    if [v['frame'] for v in views] != FRAMES or not all(v['reviewed'] for v in views):
        raise ValueError('Require reviewed evaluation frames 45, 240 and 302')
    return views


def initialize(pair, out):
    delivery = read(pair / 'delivery.json')
    checked_hashes(pair, delivery['files'])
    frozen = read(pair / 'frozen-alignment-scenes.json')
    checked_hashes(pair, frozen['files'])
    configs = {c: validate(pair / c)[0] for c in 'AB'}
    if configs['A']['freeze'] != configs['B']['freeze'] or configs['A']['policy'] != configs['B']['policy']:
        raise ValueError('Unpaired source or alignment policy')
    freeze = ROOT / configs['A']['freeze']
    lock = read(freeze / 'lock.json')
    case = next(c for c in lock['cases'] if c['id'] == CASE)
    views = selected_views(case)
    inputs = {relative(pair / name): sha(pair / name) for name in ['delivery.json', 'frozen-alignment-scenes.json']}
    source = [case['template'], case['camera']] + [v[k] for v in views for k in ['image', 'mask', 'ignore'] if k in v]
    for name in source:
        if sha(freeze / name) != lock['files'][name]:
            raise ValueError('Changed source: ' + name)
        inputs[relative(freeze / name)] = lock['files'][name]
    code = [HERE / 'cost_evaluate.py', HERE / 'cost_evaluate_blender.py', HERE / 'evaluate.py',
            HERE / 'evaluation_report.py', HERE / 'post_report.py',
            ROOT / 'experiments/office48-sam3d-ab/scene.py',
            ROOT / 'experiments/office48-sam3d-ab/supplement.py',
            ROOT / 'experiments/office48-sam3d-ab/run.py', ROOT / 'configs/office48_placement_v1.json']
    inputs.update({relative(p): sha(p) for p in code})
    out.mkdir(parents=True, exist_ok=False)
    for name in ['logs', 'checks', 'renders', 'source']:
        (out / name).mkdir()
    write(out / 'preflight.json', dict(status='candidate_hashes_verified', pair=relative(pair),
          freeze=relative(freeze), case=case, views=views, inputs=inputs,
          candidates=frozen['scene_paths'], settings=dict(engine='CYCLES', device='CUDA', samples=32,
          seed=0, image_size=[1280, 720]), boundary_band_pixels=7,
          renderer_sha256=sha(ROOT / 'experiments/office48-sam3d-ab/scene.py'), quality_margin=.02,
          geometry_and_placement_changes=False, evaluation_frames=FRAMES))
    for p in code:
        dest = out / 'source' / relative(p)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dest)
    print('COST_EVALUATION_PREFLIGHT_INITIALIZED', out, flush=True)


def preflight(out):
    data = read(out / 'preflight.json')
    checked_hashes(ROOT, data['inputs'])
    pair = ROOT / data['pair']
    checked_hashes(pair, read(pair / 'delivery.json')['files'])
    checked_hashes(pair, read(pair / 'frozen-alignment-scenes.json')['files'])
    for c in 'AB':
        config, freeze, _, _ = validate(pair / c)
        if config['condition'] != c or freeze.resolve() != (ROOT / data['freeze']).resolve():
            raise ValueError('Wrong paired source')
        scene = ROOT / data['candidates'][c]['path']
        if sha(scene) != data['candidates'][c]['sha256']:
            raise ValueError('Frozen scene changed')
    if data['views'] != selected_views(data['case']):
        raise ValueError('Evaluation views changed')
    source_case = next(c for c in read(ROOT / data['freeze'] / 'lock.json')['cases'] if c['id'] == CASE)
    if data['case'] != source_case:
        raise ValueError('Evaluation source metadata differs from the shared freeze')
    return data


def seal(out):
    data = preflight(out)
    checks = {}
    for c in 'AB':
        path = out / 'checks' / f'{c}.json'
        check = read(path)
        if check['integrity']['status'] != 'passed' or check['scene_sha256'] != data['candidates'][c]['sha256']:
            raise ValueError('Missing or stale pre-evaluation scene check')
        checks[str(path.relative_to(out))] = sha(path)
    if (out / 'evaluation-inputs-freeze.json').exists():
        raise FileExistsError('Evaluation is already frozen')
    write(out / 'evaluation-inputs-freeze.json', dict(status='frozen_before_evaluation_render',
          created_at_utc=datetime.now(timezone.utc).isoformat(), preflight_sha256=sha(out / 'preflight.json'),
          checks=checks, scene_paths=data['candidates'], evaluation_frames=FRAMES,
          static_diagnostics_fully_accepted=all(read(out / p)['static']['summary']['accepted'] for p in checks),
          geometry_changes=False, placement_changes=False))
    print('COST_EVALUATION_SCENES_FROZEN', flush=True)


def frozen(out):
    data = preflight(out)
    record = read(out / 'evaluation-inputs-freeze.json')
    if sha(out / 'preflight.json') != record['preflight_sha256'] or record['scene_paths'] != data['candidates']:
        raise ValueError('Evaluation contract changed')
    checked_hashes(out, record['checks'])
    return data


def blender_stage(out, condition, stage, blender):
    preflight(out) if stage == 'check' else frozen(out)
    def path(p):
        return subprocess.check_output(['wslpath', '-w', str(p.resolve())], text=True).strip() if str(blender).lower().endswith('.exe') else str(p.resolve())
    command = [str(blender), '--background', '--python-exit-code', '1', '--python',
               path(HERE / 'cost_evaluate_blender.py'), '--', '--run', path(out), '--condition', condition, '--stage', stage]
    log = out / 'logs' / f'{condition}-{stage}.log'
    started = time.perf_counter()
    with log.open('x') as stream:
        try:
            subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT, check=True)
        finally:
            write(out / 'logs' / f'{condition}-{stage}-timing.json', dict(command=command,
                  wall_seconds=time.perf_counter()-started, log_sha256=sha(log)))


def score(out):
    import numpy as np
    from PIL import Image, ImageDraw, ImageOps
    from post_report import binary, scorer
    from evaluation_report import colored_overlay
    data = frozen(out)
    freeze = ROOT / data['freeze']
    tool = scorer()
    rows, assets, pictures = [], [], {}
    for c in 'AB':
        folder = out / 'renders' / c
        report = read(folder / 'render.json')
        validate_render(report, data, dict(id=CASE, views=data['views']), c,
                        dict(scene_sha256=data['candidates'][c]['sha256']), sha(out / 'evaluation-inputs-freeze.json'))
        for view, rendered in zip(data['views'], report['views']):
            for key in ['mask', 'rgb']:
                checked_hashes(folder, {rendered[key]: rendered[key+'_sha256']})
            truth, pred = binary(freeze / view['mask']), binary(folder / rendered['mask'])
            valid = ~binary(freeze / view['ignore']) if view.get('ignore') else np.ones_like(truth)
            values, _, _ = tool.measure(truth, pred, valid, data['boundary_band_pixels'])
            direct = float(((truth & pred) & valid).sum()/((truth | pred) & valid).sum())
            if abs(direct-values['mask_iou']) > 1e-12:
                raise ValueError('Independent primary-IoU cross-check failed')
            rows.append(dict(condition=c, frame=view['frame'], role='evaluation', **values))
            with Image.open(freeze / view['image']) as image:
                source = image.convert('RGB').copy()
            with Image.open(folder / rendered['rgb']) as image:
                rgb = image.convert('RGB').copy()
            pictures[c, view['frame']] = (source, rgb, colored_overlay(source, truth, pred, valid),
                                         Image.fromarray((truth*255).astype('uint8')).getbbox())
        own = [r for r in rows if r['condition'] == c]
        asset = dict(condition=c, views=len(own))
        for key in METRICS:
            asset[key] = complete_mean([r[key] for r in own])
            asset[key+'_defined_views'] = sum(r[key] is not None for r in own)
        assets.append(asset)
    destination = out / 'metrics'
    destination.mkdir(exist_ok=False)
    write_csv(destination / 'per-view.csv', rows)
    write_csv(destination / 'per-asset.csv', assets)
    a, b = assets
    comparison = {key: dict(A=a[key], B=b[key], B_minus_A=b[key]-a[key] if a[key] is not None and b[key] is not None else None) for key in METRICS}
    static = {c: read(out / 'checks' / f'{c}.json')['static'] for c in 'AB'}
    margin_pass = {k: comparison[k]['B_minus_A'] is not None and comparison[k]['B_minus_A'] >= -data['quality_margin'] for k in ['mask_iou', 'boundary_iou']}
    static_pass = all(v['summary']['counts']['error'] == 0 and v['summary']['counts']['warning'] == 0 for v in static.values())
    write(destination / 'scores.json', dict(status='completed', case=CASE, evaluation_frames=FRAMES,
          input_freeze_sha256=sha(out / 'evaluation-inputs-freeze.json'), per_view=rows, per_asset=assets,
          comparison=comparison, static=static, aggregation='Equal-weight mean over all three fixed views; undefined metrics propagate.',
          quality_gate=dict(margin=data['quality_margin'], metric_pass=margin_pass,
          static_no_errors_or_warnings=static_pass, engineering_quality_eligible=all(margin_pass.values()) and static_pass,
          full_static_acceptance=all(v['summary']['accepted'] for v in static.values()),
          quality_qualified_cost_win=None), limits='One object, one seed and three correlated fixed views; no strict unseen-view or general cost-win claim. Native authoring/recovery disclosures remain in original cost receipts.'))
    contact = Image.new('RGB', (2400, 900), 'white')
    focus = Image.new('RGB', (1536, 1050), 'white')
    draw, fd = ImageDraw.Draw(contact), ImageDraw.Draw(focus)
    for row, frame in enumerate(FRAMES):
        source, ar, ao, box = pictures['A', frame]
        _, br, bo, _ = pictures['B', frame]
        for col, (title, im) in enumerate([('Source', source), ('A procedural', ar), ('B SAM seed 42', br), ('A overlay', ao), ('B overlay', bo)]):
            contact.paste(im.resize((480, 270)), (col*480, row*300+30))
            draw.text((col*480+6, row*300+8), f'{frame}: {title}', fill='black')
        x0, y0, x1, y1 = box
        crop = max(0, x0-40), max(0, y0-40), min(1280, x1+40), min(720, y1+40)
        for col, (title, im) in enumerate([('Source crop', source), ('A overlay', ao), ('B overlay', bo)]):
            focus.paste(ImageOps.pad(im.crop(crop), (512, 320), color='white'), (col*512, row*350+30))
            fd.text((col*512+8, row*350+8), f'{frame}: {title}', fill='black')
    contact.save(out / 'evaluation-contact.png')
    focus.save(out / 'evaluation-focus.png')
    frozen(out)
    print('COST_EVALUATION_SCORED', len(rows), 'views', flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage', choices=['init', 'check', 'seal', 'verify', 'render', 'score'])
    p.add_argument('--run', type=Path, required=True)
    p.add_argument('--pair', type=Path)
    p.add_argument('--condition', choices=['A', 'B'])
    p.add_argument('--blender', type=Path)
    a = p.parse_args()
    if a.stage == 'init':
        if not a.pair: p.error('init requires --pair')
        initialize(a.pair.resolve(), a.run.resolve())
    elif a.stage in ['check', 'render']:
        if not a.condition or not a.blender: p.error('check/render require --condition and --blender')
        blender_stage(a.run.resolve(), a.condition, a.stage, a.blender.resolve())
    elif a.stage == 'seal': seal(a.run.resolve())
    elif a.stage == 'score': score(a.run.resolve())
    else:
        frozen(a.run.resolve())
        print('COST_EVALUATION_INPUTS_VERIFIED')
