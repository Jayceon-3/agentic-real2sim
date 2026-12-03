"""Fit a whole native asset to its two frozen alignment views; never read evaluation images."""
import argparse
import ctypes
import math
from pathlib import Path
import time

import numpy as np
from PIL import Image
from scipy.ndimage import binary_erosion, distance_transform_edt
from scipy.optimize import differential_evolution, minimize
from scipy.spatial.transform import Rotation

from post_common import CASES, digest, event, read, validate, write


class Raster:
    def __init__(self, library):
        self.lib = ctypes.CDLL(str(library))
        f32 = np.ctypeslib.ndpointer(dtype=np.float32, flags='C_CONTIGUOUS')
        i32 = np.ctypeslib.ndpointer(dtype=np.int32, flags='C_CONTIGUOUS')
        f64 = np.ctypeslib.ndpointer(dtype=np.float64, flags='C_CONTIGUOUS')
        self.lib.raster.argtypes = [f32, ctypes.c_int, i32, ctypes.c_int, f64, f64, f64,
                                   ctypes.c_int, ctypes.c_int, f32]
        self.lib.raster.restype = None

    def draw(self, geometry, matrix, camera, width):
        height = width * 720 // 1280
        k = camera['K'].copy() * (width / 1280)
        k[2, 2] = 1
        depth = np.empty((height, width), dtype=np.float32)
        self.lib.raster(geometry['vertices'], len(geometry['vertices']), geometry['faces'],
                        len(geometry['faces']), np.ascontiguousarray(matrix, dtype=np.float64),
                        np.ascontiguousarray(camera['rt'], dtype=np.float64),
                        np.ascontiguousarray(k, dtype=np.float64), width, height, depth)
        return depth


def load_geometry(path):
    with np.load(path) as data:
        return {k: np.ascontiguousarray(data[k]) for k in ['vertices', 'faces']}


def placement_matrix(points, parameters, prior_scale, anchor_z, ceiling=False):
    x, y, yaw, logarithm = parameters
    scale = prior_scale * math.exp(logarithm)
    rotation = Rotation.from_euler('z', yaw, degrees=True).as_matrix()
    native_center = (points.min(0) + points.max(0)) * .5
    rotated = points @ rotation.T
    edge = rotated[:, 2].max() if ceiling else rotated[:, 2].min()
    translation = np.array([x, y, anchor_z - scale * edge])
    translation[:2] -= scale * (rotation @ native_center)[:2]
    matrix = np.eye(4)
    matrix[:3, :3] = rotation * scale
    matrix[:3, 3] = translation
    return matrix, scale, translation


def scores(visible, truth, valid):
    prediction = visible & valid
    target = truth & valid
    intersection = int((prediction & target).sum())
    union = int((prediction | target).sum())
    return intersection / max(1, union)


def fit(run, identity):
    config, freeze, generation, lock = validate(run)
    if (run / 'frozen-candidates.json').exists():
        raise ValueError('Placements are frozen')
    destination = run / 'placements' / f'{identity}.json'
    trace = run / 'optimization' / f'{identity}.jsonl'
    if destination.exists() or trace.exists():
        raise FileExistsError('Preserve earlier placement attempts; use a new run')
    case = next(c for c in lock['cases'] if c['id'] == identity)
    orientation = read(run / 'orientation-review.json')['cases'][identity]
    if 'orientation-review.json' not in config.get('placement_input_hashes', {}):
        raise ValueError('Seal the reviewed orientation before optimization')
    raster = Raster(run / 'raster.so')
    geometry = load_geometry(run / 'geometry' / f'{identity}.npz')
    metadata = read(run / 'geometry/export.json')['cases'][identity]['asset']
    if digest(run / 'geometry' / f'{identity}.npz') != metadata['sha256']:
        raise ValueError('Exported native geometry changed')
    occluders = load_geometry(run / 'geometry' / f'occluders-{identity}.npz')
    points = geometry['vertices'].astype(np.float64)
    prior = case['shared_priors']
    low, high = np.array(prior['world_bbox_min']), np.array(prior['world_bbox_max'])
    center = (low + high) * .5
    prior_scale = (high[2] - low[2]) / np.ptp(points[:, 2])
    ceiling = case['support_policy']['kind'] == 'fixed_ceiling_attachment'
    anchor_z = float(high[2] if ceiling else low[2])
    cameras = []
    for view in case['views']:
        if view['role'] != 'alignment':
            continue
        with np.load(run / 'geometry' / f'{identity}-camera-{view["frame"]}.npz') as data:
            camera = {k: data[k] for k in ['K', 'rt']}
        camera.update(frame=view['frame'], source=freeze / view['image'], buffers={})
        for width in config['policy']['proxy_widths']:
            size = (width, width * 720 // 1280)
            with Image.open(freeze / view['mask']) as image:
                truth = np.array(image.resize(size, Image.Resampling.NEAREST)) > 127
            valid = np.ones_like(truth)
            if view.get('ignore'):
                with Image.open(freeze / view['ignore']) as image:
                    valid &= np.array(image.resize(size, Image.Resampling.NEAREST)) < 128
            boundary = (truth ^ binary_erosion(truth)) & valid
            camera['buffers'][width] = dict(truth=truth, valid=valid,
                                            distance=distance_transform_edt(~boundary),
                                            depth=raster.draw(occluders, np.eye(4), camera, width))
        cameras.append(camera)
    if len(cameras) != 2:
        raise ValueError('Exactly two alignment views are required')
    radius = config['policy']['translation_xy_radius_m']
    scale_bounds = config['policy']['scale_multiplier']
    yaw = orientation['yaw_prior_degrees']
    yaw_radius = orientation['yaw_radius_degrees']
    bounds = [(center[0] - radius[0], center[0] + radius[0]),
              (center[1] - radius[1], center[1] + radius[1]),
              (yaw - yaw_radius, yaw + yaw_radius), tuple(map(math.log, scale_bounds))]
    started = time.perf_counter()
    best = {'loss': float('inf')}
    calls = 0

    def evaluate(parameters, width=320):
        nonlocal calls, best
        matrix, scale, translation = placement_matrix(points, parameters, prior_scale, anchor_z, ceiling)
        ious, contours = [], []
        for camera in cameras:
            buffer = camera['buffers'][width]
            depth = raster.draw(geometry, matrix, camera, width)
            visible = (depth < 1e9) & (depth <= buffer['depth'] + .002)
            ious.append(scores(visible, buffer['truth'], buffer['valid']))
            boundary = (visible ^ binary_erosion(visible)) & buffer['valid']
            contour = float(buffer['distance'][boundary].mean() / width) if boundary.any() else .25
            contours.append(contour)
        transformed = points @ matrix[:3, :3].T + translation
        minimum, maximum = transformed.min(0), transformed.max(0)
        violation = max(0., -2.255 - minimum[0]) + max(0., maximum[1] - 4.23)
        prior_loss = .01 * ((parameters[0] - center[0])**2 + (parameters[1] - center[1])**2) + .005 * parameters[3]**2
        loss = 1 - float(np.mean(ious)) + .1 * float(np.mean(contours)) + 2 * violation + prior_loss
        calls += 1
        record = dict(call=calls, width=width, parameters=list(parameters), loss=loss,
                      mean_iou=float(np.mean(ious)), per_view_iou=ious, wall_violation=violation,
                      elapsed_seconds=time.perf_counter() - started)
        with trace.open('a', encoding='utf-8') as stream:
            import json
            stream.write(json.dumps(record) + '\n')
        if loss < best['loss']:
            best = record
        return loss

    event(run, 'alignment_started', case=identity, frames=[c['frame'] for c in cameras],
          bounds=bounds, prior_scale=prior_scale, support_z=anchor_z, ceiling=ceiling)
    for initial_yaw in [yaw - min(20, yaw_radius), yaw, yaw + min(20, yaw_radius)]:
        evaluate([center[0], center[1], initial_yaw, 0])
    initial = best.copy()
    policy = config['policy']
    result = differential_evolution(evaluate, bounds, seed=policy['optimizer_seed'],
                                    popsize=policy['global_popsize'], maxiter=policy['global_iterations'],
                                    polish=False, x0=initial['parameters'], updating='immediate', workers=1)
    # Start a separate high-resolution objective; never compare its loss to 320 px.
    best = {'loss': float('inf')}
    evaluate(result.x, 640)
    minimize(lambda x: evaluate(x, 640), result.x, method='Powell', bounds=bounds,
             options=dict(maxfev=policy['local_maxfev'], xtol=.002, ftol=.0002))
    selected = best.copy()
    matrix, scale, translation = placement_matrix(points, selected['parameters'], prior_scale, anchor_z, ceiling)
    placement = dict(schema_version=1, coordinate_space='blender_imported_to_scene_world',
                     translation_m=translation.tolist(), rotation_euler_xyz_deg=[0, 0, selected['parameters'][2]],
                     scale=[float(scale)] * 3, semantic_class=orientation['semantic_class'],
                     note='Uniform whole-object alignment from exactly two frozen alignment views; native geometry/materials retained.')
    if prior.get('support_id'):
        placement['support_id'] = prior['support_id']
    write(destination, placement)
    summary = dict(case=identity, condition=config['condition'], seed=config.get('seed'), alignment_frames=[c['frame'] for c in cameras],
                   initial=initial, selected=selected, calls=calls, wall_seconds=time.perf_counter() - started,
                   support_policy=case['support_policy'], placement=placement, matrix=matrix.tolist(),
                   native_geometry_sha256=metadata['sha256'], orientation_sha256=digest(run / 'orientation-review.json'),
                   scope='CPU silhouette proxy alignment only. No evaluation inputs, mesh edits or final quality claim.')
    write(run / 'optimization' / f'{identity}.json', summary)
    for camera in cameras:
        width = 640
        buffer = camera['buffers'][width]
        depth = raster.draw(geometry, matrix, camera, width)
        visible = (depth < 1e9) & (depth <= buffer['depth'] + .002) & buffer['valid']
        with Image.open(camera['source']) as image:
            overlay = np.asarray(image.convert('RGB').resize((640, 360))).astype(float)
        overlay[visible] = overlay[visible] * .5 + np.array([255, 90, 30]) * .5
        edge = (buffer['truth'] ^ binary_erosion(buffer['truth'])) & buffer['valid']
        overlay[edge] = [20, 255, 100]
        Image.fromarray(overlay.astype('uint8')).save(run / 'review' / f'{identity}-proxy-{camera["frame"]}.png')
    event(run, 'alignment_selected', **summary)
    print(config['condition'] + '_ALIGNED', identity, 'proxy IoU', selected['mean_iou'], 'seconds', summary['wall_seconds'], flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--case', choices=CASES, required=True)
    args = parser.parse_args()
    fit(args.run.resolve(), args.case)
