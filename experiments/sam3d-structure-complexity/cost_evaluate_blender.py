"""Read-only scene recheck and fixed-view rendering for one frozen cost pair."""
import argparse
from pathlib import Path
import sys
from types import SimpleNamespace

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from cost_evaluate import preflight, frozen
from cost_place import ROOT, CASE, read, write, sha
from cost_place_blender import shared, native_objects
from aha3d.blender.ensemble import camera_check
from aha3d.blender.placement_check import check
from aha3d.placement.report import summarize


def recheck(out, condition):
    data = preflight(out)
    if (out / 'evaluation-inputs-freeze.json').exists():
        raise ValueError('Do not replace checks after evaluation freeze')
    dest = out / 'checks' / f'{condition}.json'
    if dest.exists(): raise FileExistsError(dest)
    pair = ROOT / data['pair']
    run = pair / condition
    case = data['case']
    freeze = ROOT / data['freeze']
    bpy.ops.wm.open_mainfile(filepath=str(freeze / case['template']))
    assert not any(shared.tool.owner(o) == case['target_id'] for o in bpy.context.scene.objects)
    before = shared.fingerprints(case['target_id'])
    scene = ROOT / data['candidates'][condition]['path']
    bpy.ops.wm.open_mainfile(filepath=str(scene))
    after = shared.fingerprints(case['target_id'])
    differences = [k for k in set(before) | set(after) if before.get(k) != after.get(k)]
    if differences: raise ValueError('Non-target objects changed: ' + str(differences))
    matrix = np.array(read(run / 'optimization' / f'{CASE}.json')['matrix'])
    metadata = read(run / 'geometry/export.json')['cases'][CASE]['asset']
    assert sha(run / 'geometry' / f'{CASE}.npz') == metadata['sha256']
    placement = read(run / 'placements' / f'{CASE}.json')
    assert placement == read(run / 'optimization' / f'{CASE}.json')['placement']
    assert len(set(placement['scale'])) == 1 and placement['rotation_euler_xyz_deg'][:2] == [0, 0]
    with np.load(run / 'geometry' / f'{CASE}.npz') as native:
        expected = native['vertices'].astype(float) @ matrix[:3, :3].T + matrix[:3, 3]
        actual, faces = shared.mesh_tool.triangles(native_objects())
        assert np.array_equal(faces, native['faces']) and actual.shape == expected.shape
        error = float(np.abs(actual-expected).max())
        assert error < 2e-6
    anchor = case['shared_priors']['world_bbox_min'][2]
    assert abs(float(actual[:, 2].min())-anchor) < 1e-5
    cameras = camera_check(bpy.context.scene, freeze / case['camera'],
                           dict(frames=303, fps='30', start=1, end=303), [1280, 720], {})
    diagnostics = check(read(ROOT / 'configs/office48_placement_v1.json'))
    assert sha(scene) == data['candidates'][condition]['sha256']
    write(dest, dict(condition=condition, scene_sha256=sha(scene), preflight_sha256=sha(out / 'preflight.json'),
          integrity=dict(status='passed', non_target_objects_checked=len(before), non_target_differences=differences,
          topology_unchanged=True, max_world_vertex_error_m=error, support_min_z=float(actual[:, 2].min()),
          camera_check=cameras, saved_scene_modified=False),
          static=dict(summary=summarize(diagnostics), target_issues=[i for i in diagnostics['issues'] if case['target_id'] in i.get('objects', [])],
          issues=diagnostics['issues'])))


def render(out, condition):
    data = frozen(out)
    freeze = ROOT / data['freeze']
    adapter = dict(protocol=dict(image_size=data['settings']['image_size']),
                   resources=dict(camera=dict(path=str(freeze / data['case']['camera']))))
    shared.tool.render(SimpleNamespace(out=out / 'renders' / condition,
          lock=out / 'evaluation-inputs-freeze.json', scene=ROOT / data['candidates'][condition]['path'],
          role='evaluation', label='A-procedural' if condition == 'A' else 'B-seed-42',
          samples=32, root=ROOT, device='CUDA'), adapter,
          dict(id=CASE, instance_id=data['case']['target_id'], views=data['views']))
    frozen(out)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run', type=Path, required=True)
    p.add_argument('--condition', choices=['A', 'B'], required=True)
    p.add_argument('--stage', choices=['check', 'render'], required=True)
    a = p.parse_args(sys.argv[sys.argv.index('--')+1:])
    if a.stage == 'check': recheck(a.run.resolve(), a.condition)
    else: render(a.run.resolve(), a.condition)
    print('COST_EVALUATION_STAGE_COMPLETED', a.condition, a.stage)
