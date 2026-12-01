"""Freeze reviewed standalone A assets after actual Blender/GLB validation."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def freeze(run):
    destination = run / 'native-assets-freeze.json'
    if destination.exists():
        raise FileExistsError('Native asset freeze already exists')
    config = read(run / 'run.json')
    for path, checksum in config['input_hashes'].items():
        if sha(run / path) != checksum:
            raise ValueError('Source packet changed: ' + path)
    validation = read(run / 'validation.json')
    distances = read(run / 'roundtrip-vertex-check.json')
    if validation['status'] != 'passed' or validation['room_opened']:
        raise ValueError('Standalone validation failed or exceeded the asset scope')
    now = datetime.now(timezone.utc)
    records = []
    for case in config['cases']:
        folder = run / case
        report = read(folder / 'report.json')
        review = read(folder / 'visual-review.json')
        clock = read(run / 'clocks' / f'{case}.json')
        if (report['status'] != 'completed' or not report['reopened_verified']
                or not report['within_cap'] or report['room_imported']
                or review['reviewed'] is not True or distances[case]['status'] != 'passed'):
            raise ValueError('Unreviewed, failed, over-budget or room-imported candidate')
        if clock['dispatch_to_review_seconds'] > config['per_target_cap_seconds']:
            raise ValueError('Visual review exceeded the asset budget')
        artifacts = read(folder / 'artifacts.json')
        for name, entry in artifacts.items():
            path = folder / name
            if sha(path) != entry['sha256'] or path.stat().st_size != entry['bytes']:
                raise ValueError('Candidate changed before native freeze')
        records.append(dict(case=case, object_id=report['object_id'],
                            asset=f'{case}/asset.blend', asset_sha256=artifacts['asset.blend']['sha256'],
                            glb=f'{case}/object.glb', glb_sha256=artifacts['object.glb']['sha256'],
                            geometry=f'{case}/geometry.npz', geometry_sha256=artifacts['geometry.npz']['sha256'],
                            review_sha256=sha(folder / 'visual-review.json'),
                            validation_sha256=sha(folder / 'validation.json'),
                            bounds=report['bounds'], native_front='-Y', native_up='Z',
                            dispatch_to_first_review_seconds=clock['dispatch_to_review_seconds']))
    data = dict(schema_version=1, condition='A', status='frozen', phase='native_assets_before_room_import',
                frozen_at=now.isoformat(), source_freeze_sha256=config['source_freeze_sha256'],
                run_sha256=sha(run / 'run.json'), assets=records,
                validation_sha256=sha(run / 'validation.json'),
                roundtrip_check_sha256=sha(run / 'roundtrip-vertex-check.json'),
                source_inventory_sha256=sha(run / 'source/snapshot-manifest.json'),
                prior_conversation_exposure=config['contamination_limit'],
                quality_acceptance='pending_common_placement_and_matched_evaluation',
                room_imported=False)
    write(destination, data)
    with (run / 'operations.jsonl').open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(dict(time=now.isoformat(), action='native_assets_frozen',
                                     cases=config['cases'], sha256=sha(destination), room_imported=False))+'\n')
    print('A_NATIVE_ASSETS_FROZEN', len(records))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run', type=Path, required=True)
    a = p.parse_args()
    freeze(a.run.resolve())
