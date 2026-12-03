"""Frozen three-object A/B evaluation: immutable preflight, native masks and paired metrics."""
import argparse
import csv
from datetime import datetime, timezone
from pathlib import Path

from post_common import ROOT, CASES, digest, event, read, validate, write

METRICS = ('mask_iou', 'boundary_iou', 'precision', 'recall')


def safe_path(folder, value):
    path = (folder / value.replace('\\', '/')).resolve()
    path.relative_to(folder.resolve())
    return path


def checked_candidates(folder, condition, shared_hash):
    frozen = read(folder / 'frozen-candidates.json')
    if (frozen['status'] != 'frozen' or frozen['condition'] != condition
            or frozen['source_freeze_sha256'] != shared_hash
            or [row['case'] for row in frozen['candidates']] != list(CASES)):
        raise ValueError('Incomplete, wrong-condition or unpaired candidate freeze')
    for name, field in [('visual-review.json', 'visual_review_sha256'), ('summary.json', 'summary_sha256')]:
        if digest(folder / name) != frozen[field]:
            raise ValueError('Frozen candidate evidence changed')
    for row in frozen['candidates']:
        if digest(safe_path(folder, row['scene'])) != row['scene_sha256']:
            raise ValueError('Frozen scene changed: ' + row['case'])
        if digest(folder / 'placements' / f'{row["case"]}.json') != row['placement_sha256']:
            raise ValueError('Frozen placement changed: ' + row['case'])
    return frozen


def evaluation_views(case):
    views = [v for v in case['views'] if v['role'] == 'evaluation']
    frames = [v['frame'] for v in views]
    earlier = {v['frame'] for v in case['views'] if v['role'] != 'evaluation'}
    if len(frames) != 3 or len(set(frames)) != 3 or set(frames) & earlier:
        raise ValueError('Require three distinct evaluation frames disjoint from generation/alignment')
    return views


def initialize(out):
    base = ROOT / 'outputs/sam3d-structure-complexity'
    runs = {c: base / f'{c}-alignment-001' for c in ('A', 'B')}
    a, freeze, _, lock = validate(runs['A'])
    b, other, _, _ = validate(runs['B'])
    if a['freeze_sha256'] != b['freeze_sha256'] or freeze != other:
        raise ValueError('A/B use different shared sources')
    for condition, folder in runs.items():
        checked_candidates(folder, condition, a['freeze_sha256'])
    out.mkdir(parents=True, exist_ok=False)
    for name in ('source', 'logs', 'renders', 'review'):
        (out / name).mkdir()
    contract = dict(schema_version=1, phase='fixed_preregistered_evaluation',
                    created_at=datetime.now(timezone.utc).isoformat(),
                    shared_freeze=str(freeze.relative_to(ROOT)), shared_freeze_sha256=a['freeze_sha256'],
                    candidates={c: dict(run=str(p.relative_to(ROOT)), freeze_sha256=digest(p / 'frozen-candidates.json'))
                                for c, p in runs.items()},
                    cases=[dict(id=c['id'], target_id=c['target_id'], views=evaluation_views(c)) for c in lock['cases']],
                    order=[dict(case=c, condition=condition) for c in CASES for condition in ('A', 'B')],
                    settings=dict(engine='CYCLES', device='CUDA', samples=32, seed=0, image_size=[1280,720],
                                  mask='Binary Object Index pass; no antialiasing; fixed full-room occlusion.'),
                    metrics=list(METRICS), boundary_diagonal_ratio=.005, boundary_band_pixels=7,
                    aggregation='Equal-weight mean over all three fixed evaluation views per object and condition; no view/seed selection or pixel-pooled headline.',
                    undefined_policy='Retain undefined values and defined-view counts; do not silently omit a view.',
                    renderer_sha256=digest(ROOT / 'experiments/office48-sam3d-ab/scene.py'),
                    scorer_sha256=digest(ROOT / 'experiments/office48-sam3d-ab/supplement.py'),
                    no_placement_changes=True, B_seed=42,
                    limitations=['One physical scene and one new B seed per object; no seed variance or independent-view significance test.',
                                 'A was authored by a parent agent previously exposed to B/development evidence; unblinded exploratory comparison.',
                                 'Fixed preregistered views, not a claim of strictly unseen source content.',
                                 'Hand-reviewed source masks, occlusion/calibration and thin/emissive edge uncertainty remain.',
                                 'Desk is borderline, monitor deferred; binary 3+3 H1 enrollment and complete H3 cost are unavailable.'])
    write(out / 'evaluation-inputs-freeze.json', contract)
    write(out / 'run.json', dict(input_contract_sha256=digest(out / 'evaluation-inputs-freeze.json'),
                                  scope='Render and score fixed frozen A/B scenes without geometry, transform or annotation edits.'))
    validate_evaluation(out)
    event(out, 'evaluation_inputs_frozen', contract_sha256=digest(out / 'evaluation-inputs-freeze.json'),planned_views=18)


def validate_evaluation(out):
    contract_path = out / 'evaluation-inputs-freeze.json'
    contract = read(contract_path)
    if digest(contract_path) != read(out / 'run.json')['input_contract_sha256']:
        raise ValueError('Evaluation contract changed')
    freeze = ROOT / contract['shared_freeze']
    if digest(freeze / 'lock.json') != contract['shared_freeze_sha256']:
        raise ValueError('Shared input freeze changed')
    lock = read(freeze / 'lock.json')
    candidates = {}
    for condition, entry in contract['candidates'].items():
        folder = ROOT / entry['run']
        config, actual, _, _ = validate(folder)
        if config['condition'] != condition or actual != freeze:
            raise ValueError('Wrong paired run')
        if digest(folder / 'frozen-candidates.json') != entry['freeze_sha256']:
            raise ValueError('Candidate freeze changed after evaluation initialization')
        candidates[condition] = checked_candidates(folder, condition, contract['shared_freeze_sha256'])
    expected_cases = [dict(id=c['id'], target_id=c['target_id'], views=evaluation_views(c)) for c in lock['cases']]
    if contract['cases'] != expected_cases:
        raise ValueError('Evaluation frame selection differs from source preregistration')
    for name, field in [('scene.py', 'renderer_sha256'), ('supplement.py', 'scorer_sha256')]:
        if digest(ROOT / 'experiments/office48-sam3d-ab' / name) != contract[field]:
            raise ValueError('Shared renderer/scorer changed during evaluation')
    return contract, freeze, lock, candidates


def validate_render(report, contract, case, condition, candidate, contract_hash):
    expected = [v['frame'] for v in case['views']]
    if (report['status'] != 'completed' or report['role'] != 'evaluation'
            or report['object'] != case['id']
            or report['label'] != ('A-procedural' if condition == 'A' else 'B-seed-42')
            or report['scene_sha256'] != candidate['scene_sha256']
            or report['lock_sha256'] != contract_hash
            or report['script_sha256'] != contract['renderer_sha256']
            or report['engine'] != contract['settings']['engine']
            or report['device'] != contract['settings']['device']
            or report['samples'] != contract['settings']['samples']
            or [v['frame'] for v in report['views']] != expected):
        raise ValueError('Incomplete/stale/wrong-frame or mismatched evaluation render')


def complete_mean(values):
    return sum(values)/len(values) if values and all(v is not None for v in values) else None


def write_csv(path, rows):
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def score(out):
    import numpy as np
    from post_report import binary, scorer
    contract, freeze, lock, candidates = validate_evaluation(out)
    destination = out / 'metrics'
    destination.mkdir(exist_ok=False)
    metric_tool = scorer()
    rows, assets = [], []
    for case in contract['cases']:
        for condition in ('A', 'B'):
            folder = out / 'renders' / condition / case['id']
            report = read(folder / 'render.json')
            candidate = next(c for c in candidates[condition]['candidates'] if c['case'] == case['id'])
            validate_render(report, contract, case, condition, candidate,digest(out / 'evaluation-inputs-freeze.json'))
            local = []
            for view, rendered in zip(case['views'], report['views']):
                for key in ('rgb', 'mask'):
                    if digest(safe_path(folder, rendered[key])) != rendered[key+'_sha256']:
                        raise ValueError('Changed rendered artifact')
                truth = binary(freeze / view['mask'])
                pred = binary(folder / rendered['mask'])
                valid = ~binary(freeze / view['ignore']) if view.get('ignore') else np.ones_like(truth)
                data, _, _ = metric_tool.measure(truth, pred, valid, contract['boundary_band_pixels'])
                # Independent direct primary-IoU calculation guards metric wiring.
                direct = float(((truth & pred) & valid).sum()/((truth | pred) & valid).sum())
                if abs(direct-data['mask_iou']) > 1e-12:
                    raise ValueError('Primary IoU cross-check failed')
                row = dict(case=case['id'], condition=condition, seed=42 if condition=='B' else None,
                           frame=view['frame'], role='evaluation', **data)
                rows.append(row)
                local.append(row)
            asset = dict(case=case['id'], condition=condition, seed=42 if condition=='B' else None, views=len(local))
            for metric in METRICS:
                asset[metric] = complete_mean([row[metric] for row in local])
                asset[metric+'_defined_views'] = sum(row[metric] is not None for row in local)
            assets.append(asset)
    if len(rows) != 18:
        raise ValueError('Require all eighteen evaluation views')
    comparisons = []
    for identity in CASES:
        a = next(r for r in assets if r['case']==identity and r['condition']=='A')
        b = next(r for r in assets if r['case']==identity and r['condition']=='B')
        reference = next(c for c in lock['cases'] if c['id']==identity)
        record = dict(case=identity, structure_score=reference['complexity_review']['total'],
                      group_status=reference['group_status'], views_per_condition=3, B_seed=42)
        for metric in METRICS:
            record['A_'+metric], record['B_'+metric] = a[metric], b[metric]
            record['delta_'+metric+'_B_minus_A'] = b[metric]-a[metric] if a[metric] is not None and b[metric] is not None else None
        comparisons.append(record)
    write_csv(destination / 'per-view.csv', rows)
    write_csv(destination / 'per-asset.csv', assets)
    write_csv(destination / 'comparison.csv', comparisons)
    write(destination / 'scores.json', dict(status='completed', input_contract_sha256=digest(out / 'evaluation-inputs-freeze.json'),
                                           per_view=rows, per_asset=assets, comparison=comparisons,
                                           policy=contract['aggregation'], limitations=contract['limitations']))
    event(out,'evaluation_scored',views=len(rows),candidates=len(assets),metrics=list(METRICS))
    print('FROZEN_AB_SCORED',len(rows),'views',flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage', choices=['init','verify','score'])
    p.add_argument('--run',type=Path,required=True)
    args=p.parse_args()
    folder=args.run.resolve()
    if args.stage=='init':
        initialize(folder)
    elif args.stage=='verify':
        validate_evaluation(folder)
        print('EVALUATION_INPUTS_VERIFIED')
    else:
        score(folder)
