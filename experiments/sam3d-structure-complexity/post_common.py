"""Immutable inputs and operation receipts for matched three-object A/B placement."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CASES = ('desk', 'operator-chair', 'chandelier')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def event(run, action, **values):
    with (run / 'operations.jsonl').open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(dict(time=datetime.now(timezone.utc).isoformat(),
                                     action=action, **values)) + '\n')


def verify_native_assets(generation, config, lock):
    """Keep fresh A authoring, its freeze and generation evidence hash-bound."""
    native_path = generation / 'native-assets-freeze.json'
    if digest(native_path) != config['native_freeze_sha256']:
        raise ValueError('A native asset freeze changed')
    native = read(native_path)
    if (native['condition'] != 'A' or native['status'] != 'frozen'
            or native['source_freeze_sha256'] != config['freeze_sha256']
            or [a['case'] for a in native['assets']] != list(CASES)
            or native['room_imported'] is not False):
        raise ValueError('Incorrect A native freeze or source identity')
    if digest(generation / 'run.json') != native['run_sha256']:
        raise ValueError('A authoring contract changed')
    authored = read(generation / 'run.json')
    for path, checksum in authored['input_hashes'].items():
        if digest(generation / path) != checksum:
            raise ValueError('A generation input changed')
    for case, asset in zip(lock['cases'], native['assets']):
        if asset['object_id'] != case['target_id']:
            raise ValueError('A native target identity mismatch')
        for key, name in [('asset', 'asset.blend'), ('glb', 'object.glb'), ('geometry', 'geometry.npz')]:
            path = generation / case['id'] / name
            if digest(path) != asset[key + '_sha256'] or digest(path) != config['artifacts'][case['id']][name]:
                raise ValueError('A native asset changed: ' + name)
        for name, field in [('visual-review.json', 'review_sha256'), ('validation.json', 'validation_sha256')]:
            if digest(generation / case['id'] / name) != asset[field]:
                raise ValueError('A asset review/validation changed')
        view = next(v for v in case['views'] if v['role'] == 'generation')
        for key, name in [('image', 'rgb.png'), ('mask', 'mask.png')]:
            if digest(generation / 'inputs' / case['id'] / name) != lock['files'][view[key]]:
                raise ValueError('A generation source differs from shared freeze')
    for name, field in [('validation.json', 'validation_sha256'),
                        ('roundtrip-vertex-check.json', 'roundtrip_check_sha256')]:
        if digest(generation / name) != native[field]:
            raise ValueError('A native validation receipt changed')


def validate(run):
    config = read(run / 'run.json')
    for name, sha in config.get('placement_input_hashes', {}).items():
        if digest(run / name) != sha:
            raise ValueError('Placement input changed: ' + name)
    freeze = ROOT / config['freeze']
    generation = ROOT / config['generation']
    if digest(freeze / 'lock.json') != config['freeze_sha256']:
        raise ValueError('Shared source freeze changed')
    lock = read(freeze / 'lock.json')
    if [c['id'] for c in lock['cases']] != list(CASES):
        raise ValueError('Unexpected source cases')
    for path, sha in lock['files'].items():
        if digest(freeze / path) != sha:
            raise ValueError('Changed frozen file: ' + path)
    if config['condition'] == 'A':
        verify_native_assets(generation, config, lock)
        paired = ROOT / config['paired_B_run']
        if digest(paired / 'frozen-candidates.json') != config['paired_B_freeze_sha256']:
            raise ValueError('Paired B freeze changed')
        if config['policy'] != read(paired / 'run.json')['policy']:
            raise ValueError('A placement policy differs from paired B')
        if 'orientation-review.json' in config.get('placement_input_hashes', {}):
            own_orientation = read(run / 'orientation-review.json')['cases']
            paired_orientation = read(paired / 'orientation-review.json')['cases']
            for case in CASES:
                for field in ('yaw_prior_degrees', 'yaw_radius_degrees', 'semantic_class'):
                    if own_orientation[case][field] != paired_orientation[case][field]:
                        raise ValueError('A orientation bounds differ from paired B')
        return config, freeze, generation, lock
    if config['condition'] != 'B':
        raise ValueError('Unknown asset condition')
    if digest(generation / 'batch.json') != config['batch_sha256']:
        raise ValueError('Generation batch changed')
    batch = read(generation / 'batch.json')
    if (batch['status'] != 'completed'
            or [r['case'] for r in batch['requests']] != list(CASES)
            or [r['status'] for r in batch['requests']] != ['completed'] * 3
            or [r['seed'] for r in batch['requests']] != [42] * 3
            or [r['reused'] for r in batch['requests']] != [False, True, True]
            or len({r['model_instance_id'] for r in batch['requests']}) != 1
            or len({r['session_object_id'] for r in batch['requests']}) != 1
            or batch['source_freeze_sha256'] != config['freeze_sha256']):
        raise ValueError('Incomplete or mismatched resident generation')
    for case in lock['cases']:
        folder = generation / case['id']
        artifacts = read(folder / 'artifacts.json')
        for name in ('object.glb', 'pose.json'):
            entry = artifacts[name]
            path = folder / name
            if (digest(path) != entry['sha256'] or path.stat().st_size != entry['bytes']
                    or digest(path) != config['artifacts'][case['id']][name]):
                raise ValueError('Changed generation artifact: ' + str(path))
        request = read(folder / 'request.json')
        inputs = read(folder / 'inputs.json')
        metadata = inputs['source_metadata']
        generation_view = next(v for v in case['views'] if v['role'] == 'generation')
        if (request['object_id'] != case['target_id'] or request['seed'] != 42
                or metadata['frozen_lock_sha256'] != config['freeze_sha256']
                or metadata['frame'] != generation_view['frame']
                or read(folder / 'report.json')['status'] != 'completed'):
            raise ValueError('Generation provenance mismatch')
        for kind in ('image', 'mask'):
            record = inputs['files'][kind]
            copy = (folder / record['copy']).resolve()
            copy.relative_to(folder.resolve())
            if digest(copy) != record['sha256'] or digest(copy) != lock['files'][generation_view[kind]]:
                raise ValueError('Generation input differs from frozen source')
    return config, freeze, generation, lock


def initialize(run):
    base = ROOT / 'outputs/sam3d-structure-complexity'
    freeze = base / 'preparation-001/frozen-v1'
    generation = base / 'B-generation-001'
    run.mkdir(parents=True, exist_ok=False)
    for name in ('source', 'logs', 'geometry', 'inspection', 'placements', 'optimization', 'scenes', 'review'):
        (run / name).mkdir()
    config = dict(schema_version=1, condition='B', seed=42,
                  freeze=str(freeze.relative_to(ROOT)), freeze_sha256=digest(freeze / 'lock.json'),
                  generation=str(generation.relative_to(ROOT)), batch_sha256=digest(generation / 'batch.json'),
                  artifacts={c: {n: digest(generation / c / n) for n in ('object.glb', 'pose.json')}
                             for c in CASES},
                  scope='Asset inspection, whole-object uniform placement and alignment-view rendering only.',
                  evaluation_access='No evaluation RGB/mask is loaded by the alignment or rendering stages.',
                  policy=dict(translation_xy_radius_m=[0.5, 0.55], scale_multiplier=[0.65, 1.45],
                              pitch_roll_degrees=[0, 0], optimizer_seed=442,
                              global_popsize=7, global_iterations=24, local_maxfev=220,
                              proxy_widths=[320, 640],
                              support='Floor min-Z or chandelier max-Z fixed to the shared original target bound.',
                              yaw='Native direction inspection precedes a frozen case-specific yaw contract.',
                              renderer='Same Cycles object-index renderer as the original A/B experiment; 32 samples.'))
    write(run / 'run.json', config)
    validate(run)
    event(run, 'inputs_verified', cases=list(CASES), freeze_sha256=config['freeze_sha256'])


def initialize_a(run):
    base = ROOT / 'outputs/sam3d-structure-complexity'
    paired = base / 'B-alignment-001'
    prior, freeze, _, lock = validate(paired)
    native_dir = base / 'A-assets-001'
    native = read(native_dir / 'native-assets-freeze.json')
    run.mkdir(parents=True, exist_ok=False)
    for name in ('source', 'logs', 'geometry', 'inspection', 'placements', 'optimization', 'scenes', 'review'):
        (run / name).mkdir()
    config = dict(schema_version=1, condition='A', seed=None,
                  freeze=prior['freeze'], freeze_sha256=prior['freeze_sha256'],
                  generation=str(native_dir.relative_to(ROOT)),
                  native_freeze_sha256=digest(native_dir / 'native-assets-freeze.json'),
                  paired_B_run=str(paired.relative_to(ROOT)),
                  paired_B_freeze_sha256=digest(paired / 'frozen-candidates.json'),
                  artifacts={a['case']: {name: a[field + '_sha256'] for name, field in
                             [('asset.blend', 'asset'), ('object.glb', 'glb'), ('geometry.npz', 'geometry')]}
                             for a in native['assets']}, policy=prior['policy'],
                  scope='Matched native A import, alignment-only rendering, diagnostics and candidate freeze; no evaluation.',
                  evaluation_access=prior['evaluation_access'],
                  authoring_context_limit=native['prior_conversation_exposure'],
                  import_route='Append the frozen native editable A hierarchy; retain original geometry, modifiers and materials.')
    write(run / 'run.json', config)
    validate(run)
    event(run, 'inputs_verified', condition='A', cases=list(CASES),
          native_freeze_sha256=config['native_freeze_sha256'], paired_B_freeze_sha256=config['paired_B_freeze_sha256'])


if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage', choices=['init', 'init-a', 'verify'])
    p.add_argument('--run', type=Path, required=True)
    args = p.parse_args()
    if args.stage == 'init':
        initialize(args.run.resolve())
    elif args.stage == 'init-a':
        initialize_a(args.run.resolve())
    else:
        validate(args.run.resolve())
    print('POST_INPUTS_VERIFIED')
