#!/usr/bin/env python3
"""Post-hoc secondary metrics on frozen Office48 A/B evaluation renders only."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import csv
import importlib.util
import math
from pathlib import Path
import statistics
import time
import traceback

import numpy as np
from PIL import Image, ImageDraw, ImageOps
from scipy.ndimage import binary_dilation, binary_erosion, label

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
spec = importlib.util.spec_from_file_location('office48_secondary_base', HERE / 'run.py')
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

# One policy for the entire batch, declared before inspecting secondary scores.
BOUNDARY_RATIO = 0.005
SMALL_VISIBLE_FRACTION = 0.005
METRICS = ('mask_iou', 'boundary_iou', 'precision', 'recall')
STRUCTURE = np.ones((3, 3), dtype=bool)


def relative(folder, value):
    """Read portable or historical Windows relative paths without rewriting inputs."""
    path = (folder / value.replace('\\', '/')).resolve()
    path.relative_to(folder.resolve())
    return path


def checked(folder, value, checksum):
    path = relative(folder, value)
    if base.digest(path) != checksum:
        raise ValueError('Input artifact changed: ' + str(path))
    return path


def band_width(size):
    return max(1, int(round(BOUNDARY_RATIO * math.hypot(*size))))


def boundary(mask, width):
    """Interior band: mask minus 3x3 erosion, including image-border truncation.

    Follows the Boundary IoU authors' mask-to-boundary construction using SciPy
    rather than OpenCV. Padding ensures the image border is a real boundary.
    """
    if width < 1:
        raise ValueError('Boundary width must be positive')
    padded = np.pad(mask, 1, constant_values=False)
    eroded = binary_erosion(padded, structure=STRUCTURE, iterations=width, border_value=0)[1:-1, 1:-1]
    return mask & ~eroded


def ratio(numerator, denominator):
    return float(numerator / denominator) if denominator else None


def measure(truth, prediction, valid, width):
    if truth.shape != prediction.shape or truth.shape != valid.shape or truth.ndim != 2:
        raise ValueError('Masks must share a 2D raster')
    gt, pred = truth & valid, prediction & valid
    gt_pixels, pred_pixels = int(gt.sum()), int(pred.sum())
    if not gt_pixels:
        raise ValueError('No visible reference pixels in valid region')
    tp = int((gt & pred).sum())
    fp, fn = pred_pixels - tp, gt_pixels - tp
    # Compute bands on the original full-raster masks, never on a clipped ROI.
    # Remove an ignore-neighborhood so unknown labels cannot create false edges.
    safe = valid & ~binary_dilation(~valid, structure=STRUCTURE, iterations=width)
    gb, pb = boundary(truth, width) & safe, boundary(prediction, width) & safe
    bi, bu = int((gb & pb).sum()), int((gb | pb).sum())
    ys, xs = np.where(gt)
    bbox = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
    inside = np.zeros_like(gt)
    inside[bbox[1]:bbox[3], bbox[0]:bbox[2]] = True
    data = dict(mask_iou=ratio(tp, tp+fp+fn), boundary_iou=ratio(bi, bu),
                precision=ratio(tp, pred_pixels), recall=ratio(tp, gt_pixels),
                tp=tp, fp=fp, fn=fn, gt_visible_pixels=gt_pixels, predicted_visible_pixels=pred_pixels,
                gt_visible_fraction_of_image=gt_pixels/truth.size,
                small_visible_region=gt_pixels/truth.size < SMALL_VISIBLE_FRACTION,
                predicted_empty=pred_pixels == 0, boundary_intersection=bi, boundary_union=bu,
                boundary_valid_pixels=int(safe.sum()), boundary_reference_pixels=int(gb.sum()),
                boundary_predicted_pixels=int(pb.sum()),
                fp_outside_reference_bbox=int((pred & ~gt & ~inside).sum()),
                reference_components_8connected=int(label(gt, structure=STRUCTURE)[1]),
                bbox_x0=bbox[0], bbox_y0=bbox[1], bbox_x1=bbox[2], bbox_y1=bbox[3],
                reference_bbox_fill=gt_pixels / ((bbox[2]-bbox[0])*(bbox[3]-bbox[1])))
    return data, gb, pb


def candidate_inputs(run, condition, lock_path, lock):
    frozen_path = run / 'frozen-candidates.json'
    frozen = base.read(frozen_path)
    lock_hash = base.digest(lock_path)
    if frozen['lock_sha256'] != lock_hash:
        raise ValueError('Candidate freeze belongs to a different input lock')
    if (condition == 'A' and frozen.get('condition') != 'A') or frozen.get('condition', condition) != condition:
        raise ValueError('Wrong frozen condition')
    expected = {(o['id'], 'A-run-1') for o in lock['objects']} if condition == 'A' else {
        (o['id'], f'B-seed-{seed}') for o in lock['objects'] for seed in [42, 43, 44]}
    records, seen = [], set()
    for record in frozen['candidates']:
        if condition == 'A':
            identity, name, tag = record['object'], record['object'], 'A-run-1'
        else:
            identity, seed = record['candidate'].rsplit('-seed-', 1)
            name, tag = record['candidate'], 'B-seed-' + seed
        key = (identity, tag)
        if key not in expected or key in seen:
            raise ValueError('Unexpected or duplicate frozen candidate: ' + repr(key))
        seen.add(key)
        scene = checked(run, record['scene'], record['scene_sha256'])
        checked(run, record['placement'], record['placement_sha256'])
        folder = run / 'renders/evaluation' / name
        render_path = folder / 'render.json'
        render = base.read(render_path)
        score_path = run / 'metrics/evaluation' / name / 'scores.json'
        score = base.read(score_path)
        if (render['status'] != 'completed' or render['role'] != 'evaluation'
                or render['object'] != identity or render['label'] != tag
                or render['lock_sha256'] != lock_hash or render['scene_sha256'] != base.digest(scene)
                or score['render_sha256'] != base.digest(render_path)
                or score['scene_sha256'] != render['scene_sha256'] or score['lock_sha256'] != lock_hash
                or score['object'] != identity or score['label'] != tag or score['role'] != 'evaluation'):
            raise ValueError('Stale or mismatched evaluation evidence: ' + name)
        views = {v['frame']: v for o in lock['objects'] if o['id'] == identity
                 for v in o['views'] if v['role'] == 'evaluation'}
        if (len(render['views']) != len(views) or {v['frame'] for v in render['views']} != set(views)
                or len(score['views']) != len(views) or {v['frame'] for v in score['views']} != set(views)):
            raise ValueError('Expected every evaluation frame exactly once')
        if not math.isclose(score['mean_iou'], statistics.mean(v['iou'] for v in score['views']), rel_tol=0, abs_tol=1e-12):
            raise ValueError('Primary mean does not match its per-view evidence')
        for view in render['views']:
            for field in ['mask', 'rgb']:
                checked(folder, view[field], view[field + '_sha256'])
        records.append(dict(object=identity, condition=condition, label=tag, name=name,
                            folder=folder, render=render, score=score, references=views,
                            provenance=dict(object=identity, condition=condition, label=tag, freeze=str(frozen_path), freeze_sha256=base.digest(frozen_path),
                            scene=str(scene), scene_sha256=record['scene_sha256'],
                            render=str(render_path), render_sha256=base.digest(render_path),
                            score=str(score_path), score_sha256=base.digest(score_path))))
    if seen != expected:
        raise ValueError('Incomplete frozen candidate set')
    return records


def csv_write(path, rows):
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def complete_mean(values):
    # Undefined values remain visible; do not silently drop difficult views.
    return statistics.mean(values) if values and all(v is not None for v in values) else None


def aggregate(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[(row['object'], row['condition'], row['label'])].append(row)
    assets = []
    for (obj, method, tag), views in sorted(groups.items()):
        row = dict(object=obj, condition=method, label=tag, views=len(views))
        for metric in METRICS:
            values = [v[metric] for v in views]
            row[metric] = complete_mean(values)
            row[metric + '_defined_views'] = sum(v is not None for v in values)
        assets.append(row)
    methods = defaultdict(list)
    for row in assets:
        methods[(row['object'], row['condition'])].append(row)
    summary = []
    for (obj, method), runs in sorted(methods.items()):
        row = dict(object=obj, condition=method, scored_assets=len(runs), planned_assets=1 if method=='A' else 3)
        for metric in METRICS:
            values = [r[metric] for r in runs]
            row[metric + '_mean'] = complete_mean(values)
            row[metric + '_sample_std'] = statistics.stdev(values) if len(values)>1 and all(v is not None for v in values) else None
            row[metric + '_defined_assets'] = sum(v is not None for v in values)
        summary.append(row)
    comparisons = []
    for obj in sorted({r['object'] for r in summary}):
        a = next(r for r in summary if r['object']==obj and r['condition']=='A')
        b = next(r for r in summary if r['object']==obj and r['condition']=='B')
        for metric in METRICS:
            av,bv = a[metric+'_mean'],b[metric+'_mean']
            comparisons.append(dict(object=obj, metric=metric, A=av, B=bv,
                                     B_sample_std=b[metric+'_sample_std'],
                                     delta_B_minus_A=bv-av if av is not None and bv is not None else None))
    return assets, summary, comparisons


def review_row(sheet, index, source, rendered, truth, prediction, valid, gb, pb, text):
    active = (truth | prediction) & valid
    ys,xs = np.where(active)
    pad = 40
    box = (max(0,int(xs.min())-pad),max(0,int(ys.min())-pad),
           min(truth.shape[1],int(xs.max())+pad+1),min(truth.shape[0],int(ys.max())+pad+1))
    def overlay(g,p):
        pixels = np.array(source).astype(float)
        for mask,color in [(g&p,[30,220,80]),(p&~g,[255,65,35]),(g&~p,[30,100,255])]:
            use = mask & valid
            pixels[use] = pixels[use]*.45 + np.array(color)*.55
        pixels[~valid] = [110,110,110]
        return Image.fromarray(pixels.astype('uint8'))
    pictures = [source, rendered, overlay(truth & valid,prediction & valid),overlay(gb,pb)]
    captions = ['Source','Rendered RGB','Mask: green TP / red FP / blue FN','Boundary: overlap / prediction / reference']
    draw = ImageDraw.Draw(sheet)
    draw.text((8,index*300+5),text,fill='white')
    for col,(picture,caption) in enumerate(zip(pictures,captions)):
        thumbnail = ImageOps.contain(picture.crop(box),(310,245))
        sheet.paste(thumbnail,(col*320+5,index*300+48))
        draw.text((col*320+5,index*300+28),caption,fill='white')


def evaluate(args):
    if args.out.exists():
        raise FileExistsError('Use a new secondary-output directory')
    lock = base.load_lock(args.lock, args.root)
    records = candidate_inputs(args.a_run, 'A', args.lock, lock) + candidate_inputs(args.b_run, 'B', args.lock, lock)
    settings = {(r['render']['engine'],r['render']['device'],r['render']['samples'],
                 r['render']['blender_version'],tuple(r['render'].get('cuda_devices', []))) for r in records}
    if len(settings) != 1:
        raise ValueError('A/B production render settings differ')
    for run in [args.a_run,args.b_run,args.lock.parent]:
        if args.out == run or run in args.out.parents:
            raise ValueError('Secondary output must be outside frozen input/run directories')
    args.out.mkdir(parents=True)
    (args.out/'review').mkdir()
    width = band_width(lock['protocol']['image_size'])
    protocol = dict(status='running', analysis='post_hoc_secondary_fixed_views_not_new_test',
         created_at=datetime.now(timezone.utc).isoformat(), script_sha256=base.digest(Path(__file__)), base_script_sha256=base.digest(HERE/'run.py'),
         lock=str(args.lock), lock_sha256=base.digest(args.lock), boundary_ratio=BOUNDARY_RATIO,
         boundary_band_pixels=width, boundary_policy='Interior mask minus square-3x3 erosion; zero exterior padding; full raster before ROI crop.',
         ignore_policy='Mask IoU/precision/recall exclude ignore pixels. Boundary IoU also excludes a band-width neighborhood of ignore pixels; physical image edges remain boundaries.',
         empty_policy='Empty valid GT rejects view; empty prediction gives precision=null and recall/IoU=0; empty boundary union gives null. Undefined metrics propagate to asset/group means with counts.',
         small_visible_fraction_threshold=SMALL_VISIBLE_FRACTION,
         aggregation='Equal view mean per asset, then mean/sample SD over B asset seeds. A has one asset. No pixel pooling; no independence/significance claim.',
         metric_reference='https://github.com/bowenc0221/boundary-iou-api/blob/master/boundary_iou/utils/boundary_utils.py',
         inputs=[r['provenance'] for r in records])
    base.write(args.out/'protocol.json',protocol)
    started = time.perf_counter()
    try:
        rows = []
        for record in records:
            sheet = Image.new('RGB',(1280,300*len(record['render']['views'])),(25,28,32))
            for index,view in enumerate(sorted(record['render']['views'],key=lambda v:v['frame'])):
                ref = record['references'][view['frame']]
                size = lock['protocol']['image_size']
                truth = base.binary(relative(args.lock.parent,ref['mask']), size)
                pred = base.binary(relative(record['folder'],view['mask']), size)
                valid = ~base.binary(relative(args.lock.parent,ref['ignore']),size) if ref.get('ignore') else np.ones_like(truth)
                metrics,gb,pb = measure(truth,pred,valid,width)
                original = next(v for v in record['score']['views'] if v['frame']==view['frame'])
                if not math.isclose(metrics['mask_iou'],original['iou'],abs_tol=1e-12,rel_tol=0):
                    raise ValueError('Recomputed Mask IoU differs from primary evidence')
                row = dict(object=record['object'],condition=record['condition'],label=record['label'],frame=view['frame'],**metrics)
                rows.append(row)
                with Image.open(relative(args.lock.parent,ref['image'])) as image:
                    source = image.convert('RGB')
                with Image.open(relative(record['folder'],view['rgb'])) as image:
                    rendered = image.convert('RGB')
                if list(source.size)!=size or list(rendered.size)!=size:
                    raise ValueError('RGB raster differs from frozen protocol')
                text = f"{record['object']} {record['label']} frame {view['frame']} | IoU {metrics['mask_iou']:.4f} | visible pixels {metrics['gt_visible_pixels']} | band {width}px"
                review_row(sheet,index,source,rendered,truth,pred,valid,gb,pb,text)
            sheet.save(args.out/'review'/f"{record['object']}-{record['label']}.jpg",quality=94)
        assets,summary,comparisons = aggregate(rows)
        csv_write(args.out/'per_view.csv',rows)
        csv_write(args.out/'per_asset.csv',assets)
        csv_write(args.out/'summary.csv',summary)
        csv_write(args.out/'comparison.csv',comparisons)
        cabinet = [r for r in rows if r['object']=='cabinet']
        csv_write(args.out/'cabinet_diagnostics.csv',cabinet)
        base.write(args.out/'results.json',dict(per_view=rows,per_asset=assets,summary=summary,comparison=comparisons))
        base.write(args.out/'cabinet_diagnostics.json',dict(views=cabinet,
             interpretation='Small visible area, disconnected visible components and bbox fill are observation/annotation diagnostics, not a measured occlusion percentage or a diagnosed cause.',
             limitations=['No amodal reference or target-alone source mask is available.',
                          'Mask/contour errors mix shape, placement, camera and common-room occluder effects.',
                          'Ignore pixels and a boundary guard are excluded consistently; flagged views are never dropped.',
                          'Isolated target renders cannot be fairly scored against visible-only source masks.',
                          'These diagnostic sheets require visual review; generated files are not acceptance.']))
        # Recheck receipts/scenes/render hashes after reading; raw evidence is read-only.
        candidate_inputs(args.a_run,'A',args.lock,lock)
        candidate_inputs(args.b_run,'B',args.lock,lock)
        base.load_lock(args.lock,args.root)
        protocol.update(status='completed',views=len(rows),assets=len(assets),wall_seconds=time.perf_counter()-started)
        base.write(args.out/'protocol.json',protocol)
        write_report(args.out,comparisons,width)
    except BaseException:
        protocol.update(status='failed_or_interrupted',wall_seconds=time.perf_counter()-started)
        base.write(args.out/'protocol.json',protocol)
        (args.out/'error.txt').write_text(traceback.format_exc(),encoding='utf-8')
        raise
    print('SECONDARY_COMPLETED',args.out)


def write_report(out, comparisons, width):
    lines=['# Frozen Office48 A/B: secondary metrics','',
           'Post-hoc secondary analysis. Original Mask IoU, scenes, placements, masks and primary reports are unchanged. These are fixed seen views, not new prospective evidence.','',
           f'One boundary band is used throughout: {BOUNDARY_RATIO} of the full-image diagonal, rounded to {width} pixels. Higher is better for all four metrics.','',
           '| Object | Metric | A | B mean | B seed SD | B minus A |',
           '| --- | --- | ---: | ---: | ---: | ---: |']
    def number(value):
        return f'{value:.4f}' if value is not None else 'undefined'
    for row in comparisons:
        lines.append('| '+' | '.join([row['object'],row['metric']]+[number(row[k]) for k in ['A','B','B_sample_std','delta_B_minus_A']])+' |')
    lines += ['', '## Evidence and limits','',
        '- `protocol.json`: frozen input/code identities, metric conventions, aggregation and execution status.',
        '- `per_view.csv`: all 24 evaluation views; TP/FP/FN, visible area, boundary counts and reference-mask diagnostics.',
        '- `per_asset.csv`, `summary.csv`, `comparison.csv`: equal-view means, seed variation and A/B differences.',
        '- `review/`: eight source/render/mask-error/boundary sheets for manual inspection.',
        '- `cabinet_diagnostics.csv` and `.json`: all cabinet views retained, including small visible masks.',
        '- Empty-prediction precision and undefined boundary comparisons remain null; defined-count columns expose them. Undefined values are never silently averaged away.',
        '- The small-visible-area flag is an audit hint, not an exclusion rule or a measured occlusion rate.',
        '- Source-mask fragments and bbox fill cannot identify whether missing pixels are caused by occlusion, shape or annotation.',
        '- This does not evaluate hidden geometry, physical validity, appearance or independent agent performance.',
        '- All three B seeds and original A objects remain in the analysis. Additional metrics do not create independent samples or establish significance.','']
    (out/'README.md').write_text('\n'.join(lines),encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=ROOT)
    parser.add_argument('--lock',type=Path,required=True)
    parser.add_argument('--a-run',type=Path,required=True)
    parser.add_argument('--b-run',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    for name in ['root','lock','a_run','b_run','out']:
        setattr(args,name,getattr(args,name).resolve())
    evaluate(args)


if __name__=='__main__':
    main()
