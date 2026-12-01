"""Shared identity, transform and freeze checks for the single fixed A condition."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def event(run, action, **detail):
    with (run / 'operations.jsonl').open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(dict(time=datetime.now(timezone.utc).isoformat(), action=action, **detail)) + '\n')


def world_delta(placement, world_to_native):
    """Convert the native-space fit into one similarity acting on original world points."""
    scale = np.asarray(placement['scale'], dtype=float)
    if scale.shape != (3,) or not np.isfinite(scale).all() or scale[0] <= 0 or not np.allclose(scale, scale[0]):
        raise ValueError('Expected finite positive uniform scale')
    matrix = np.eye(4)
    x, y, z = np.deg2rad(placement['rotation_euler_xyz_deg'])
    cx, cy, cz = np.cos([x, y, z])
    sx, sy, sz = np.sin([x, y, z])
    rotation = np.array([[cz*cy, cz*sy*sx-sz*cx, cz*sy*cx+sz*sx],
                         [sz*cy, sz*sy*sx+cz*cx, sz*sy*cx-cz*sx],
                         [-sy, cy*sx, cy*cx]])
    matrix[:3, :3] = rotation * scale[0]
    matrix[:3, 3] = placement['translation_m']
    delta = matrix @ np.asarray(world_to_native)
    if not np.isfinite(delta).all():
        raise ValueError('Nonfinite placement')
    return delta


def validate_run(run):
    config = read(run / 'run.json')
    for name, checksum in config.get('source_code_sha256', {}).items():
        if digest(HERE / name) != checksum:
            raise ValueError('Experiment code changed after initialization: ' + name)
    if 'placement_config_sha256' in config and digest(ROOT / 'configs/office48_placement_v1.json') != config['placement_config_sha256']:
        raise ValueError('Placement configuration changed')
    lock = ROOT / config['lock']
    if digest(lock) != config['lock_sha256']:
        raise ValueError('Input lock changed')
    value = read(lock)
    for name, checksum in value['files'].items():
        if digest(lock.parent / name) != checksum:
            raise ValueError('Frozen input changed: ' + name)
    for resource in value['resources'].values():
        if digest(ROOT / resource['path']) != resource['sha256']:
            raise ValueError('Source resource changed: ' + resource['path'])
    return config, lock, value


def validate_freeze(run):
    config, lock, value = validate_run(run)
    frozen = read(run / 'frozen-candidates.json')
    if frozen['lock_sha256'] != digest(lock) or frozen['condition'] != 'A':
        raise ValueError('Wrong freeze identity')
    if {r['object'] for r in frozen['candidates']} != {'cabinet', 'chair'} or len(frozen['candidates']) != 2:
        raise ValueError('Freeze must contain both A targets once')
    for record in frozen['candidates']:
        for key in ('scene', 'placement', 'build_report', 'review'):
            path = (run / record[key]).resolve()
            path.relative_to(run.resolve())
            if digest(path) != record[key + '_sha256']:
                raise ValueError('Frozen artifact changed: ' + record[key])
        for evidence in record.get('evidence', []):
            path = (run / evidence['path']).resolve()
            path.relative_to(run.resolve())
            if digest(path) != evidence['sha256']:
                raise ValueError('Frozen review evidence changed: ' + evidence['path'])
    return config, lock, value, frozen
