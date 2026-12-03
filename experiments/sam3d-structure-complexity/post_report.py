"""Summarize native-resolution alignment evidence and freeze reviewed A/B candidates."""
import argparse
import csv
from datetime import datetime, timezone
import importlib.util
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import binary_erosion

from post_common import ROOT, CASES, digest, event, read, validate, write


def scorer():
    path = ROOT / 'experiments/office48-sam3d-ab/supplement.py'
    spec = importlib.util.spec_from_file_location('shared_secondary_metrics', path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def binary(path):
    with Image.open(path) as image:
        if image.size != (1280, 720) or image.mode != 'L':
            raise ValueError('Expected native single-channel binary mask: ' + str(path))
        value = np.asarray(image)
        if not set(np.unique(value)).issubset({0, 255}):
            raise ValueError('Nonbinary annotation/render mask')
        return value > 127


def mean_defined(rows, key):
    values = [row[key] for row in rows if row[key] is not None]
    return float(np.mean(values)) if values else None


def collect(run):
    config, freeze, generation, lock = validate(run)
    if (run / 'frozen-candidates.json').exists():
        raise ValueError('Do not overwrite a frozen evidence summary')
    metrics = scorer()
    all_rows, cases = [], []
    for case in lock['cases']:
        name = case['id']
        folder = run / 'review' / name
        render = read(folder / 'render.json')
        scene = run / 'scenes' / name / 'scene.blend'
        if render['status'] != 'completed' or render['scene_sha256'] != digest(scene):
            raise ValueError('Incomplete or stale alignment render')
        selected = [v for v in case['views'] if v['role'] == 'alignment']
        if [v['frame'] for v in render['views']] != [v['frame'] for v in selected]:
            raise ValueError('Render frames differ from frozen alignment frames')
        contact = Image.new('RGB', (1920, 780), 'white')
        labels = ImageDraw.Draw(contact)
        rows = []
        for index, (view, output) in enumerate(zip(selected, render['views'])):
            rgb, mask_path = folder / output['rgb'], folder / output['mask']
            if digest(rgb) != output['rgb_sha256'] or digest(mask_path) != output['mask_sha256']:
                raise ValueError('Changed render output')
            truth, predicted = binary(freeze / view['mask']), binary(mask_path)
            valid = ~binary(freeze / view['ignore']) if view.get('ignore') else np.ones_like(truth)
            data, _, _ = metrics.measure(truth, predicted, valid, metrics.band_width((1280, 720)))
            row = dict(case=name, frame=view['frame'], role='alignment', **{
                k: data[k] for k in ('mask_iou', 'boundary_iou', 'precision', 'recall')})
            all_rows.append(row)
            rows.append(row)
            with Image.open(freeze / view['image']) as image:
                source = image.convert('RGB').copy()
            with Image.open(rgb) as image:
                rendered = image.convert('RGB').copy()
            overlay = np.asarray(source).astype(float)
            overlay[predicted & valid] = overlay[predicted & valid] * .5 + np.array([255, 90, 30]) * .5
            edge = (truth ^ binary_erosion(truth)) & valid
            overlay[edge] = [20, 255, 100]
            overlay[~valid] = overlay[~valid] * .5 + np.array([150, 70, 200]) * .5
            overlay = Image.fromarray(overlay.astype('uint8'))
            overlay.save(folder / f'source-{view["frame"]:06d}-overlay.png')
            for col, (label, image) in enumerate([('Source', source), ('Blender', rendered),
                                                  ('Prediction orange / source edge green', overlay)]):
                contact.paste(image.resize((640, 360)), (col * 640, index * 390 + 30))
                labels.text((col * 640 + 8, index * 390 + 8), f'{name} frame {view["frame"]}: {label}', fill='black')
        contact.save(folder / 'contact.jpg', quality=92)
        cases.append(dict(case=name, frames=[v['frame'] for v in selected],
                          mean_alignment_metrics={k: mean_defined(rows, k)
                                                  for k in ('mask_iou', 'boundary_iou', 'precision', 'recall')},
                          support=read(run / 'scenes' / name / 'support.json'),
                          placement_diagnostics=read(run / 'scenes' / name / 'target-placement.json'),
                          scene_sha256=digest(scene)))
    with (run / 'alignment-metrics.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(all_rows[0]))
        writer.writeheader()
        writer.writerows(all_rows)
    summary = dict(status='alignment_evidence_collected', condition=config['condition'], seed=config.get('seed'), cases=cases,
                   quality_acceptance='pending_matched_evaluation',
                   scope='Development/alignment metrics only; optimized views are not final evaluation or evidence of an A/B gain.',
                   boundary_band_pixels=7, no_evaluation_images_or_masks_loaded=True,
                   generation_batch_seconds=(read(generation / 'batch.json')['total_wall_seconds']
                                             if config['condition'] == 'B' else None))
    if config['condition'] == 'A':
        summary['native_asset_freeze_sha256'] = config['native_freeze_sha256']
        summary['authoring_context_limit'] = config['authoring_context_limit']
    write(run / 'summary.json', summary)
    event(run, 'alignment_evidence_collected', cases=list(CASES))
    print(config['condition'] + '_ALIGNMENT_EVIDENCE_COLLECTED')


def freeze_candidates(run):
    config, freeze, generation, lock = validate(run)
    destination = run / 'frozen-candidates.json'
    if destination.exists():
        raise FileExistsError('Candidate freeze already exists')
    review = read(run / 'visual-review.json')
    summary = read(run / 'summary.json')
    if summary['condition'] != config['condition'] or [c['case'] for c in summary['cases']] != list(CASES):
        raise ValueError('Summary belongs to another condition or case set')
    if (not review['reviewed'] or [v['case'] for v in review['cases']] != list(CASES)
            or not all(v.get('reviewed') is True for v in review['cases'])):
        raise ValueError('All three cases need an explicit visual review')
    candidates = []
    for case, record in zip(lock['cases'], summary['cases']):
        folder = run / 'scenes' / case['id']
        if (read(folder / 'non_target_invariants.json')['status'] != 'passed'
                or read(folder / 'native_geometry_binding.json')['status'] != 'passed'
                or read(folder / 'import_report.json')['status'] != 'completed'
                or digest(folder / 'scene.blend') != record['scene_sha256']):
            raise ValueError('Scene acceptance controls failed')
        candidates.append(dict(case=case['id'], scene=str((folder / 'scene.blend').relative_to(run)),
                               scene_sha256=digest(folder / 'scene.blend'),
                               placement_sha256=digest(run / 'placements' / f'{case["id"]}.json'),
                               raw_glb_sha256=config['artifacts'][case['id']]['object.glb']))
    value = dict(schema_version=1, status='frozen', condition=config['condition'], seed=config.get('seed'),
                 frozen_at=datetime.now(timezone.utc).isoformat(),
                 source_freeze_sha256=config['freeze_sha256'], candidates=candidates,
                 visual_review_sha256=digest(run / 'visual-review.json'),
                 summary_sha256=digest(run / 'summary.json'),
                 scope='Freeze after alignment review and before future evaluation; known defects retained.')
    if config['condition'] == 'A':
        value['native_asset_freeze_sha256'] = config['native_freeze_sha256']
        value['paired_B_freeze_sha256'] = config['paired_B_freeze_sha256']
        value['policy_equivalence_audit_sha256'] = digest(run / 'policy-equivalence-audit.json')
        for row in value['candidates']:
            row['native_asset_sha256'] = config['artifacts'][row['case']]['asset.blend']
    write(destination, value)
    event(run, 'candidates_frozen', sha256=digest(destination))
    print(config['condition'] + '_CANDIDATES_FROZEN', len(candidates))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage', choices=['collect', 'freeze'])
    p.add_argument('--run', type=Path, required=True)
    a = p.parse_args()
    if a.stage == 'collect':
        collect(a.run.resolve())
    else:
        freeze_candidates(a.run.resolve())
