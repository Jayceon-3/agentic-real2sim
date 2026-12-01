"""Validate standalone A assets and round-trip GLBs in empty scenes, never a room."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from author_asset_common import bpy, event, geometry_signature, np, read, scene_geometry, sha, write


def signature_tests():
    vertices = np.array([[0,0,0], [1,0,0], [0,1,0], [0,0,1]], dtype=np.float32)
    faces = np.array([[0,1,2], [1,2,3]])
    expected = geometry_signature(vertices, faces)
    permutation = np.array([2,0,3,1])
    inverse = np.argsort(permutation)
    assert geometry_signature(vertices[permutation], inverse[faces[::-1, ::-1]]) == expected
    changed = vertices.copy()
    changed[1,0] += .01
    assert geometry_signature(changed, faces) != expected


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run', type=Path, required=True)
    args = p.parse_args(sys.argv[sys.argv.index('--')+1:])
    run = args.run.resolve()
    if (run / 'validation.json').exists():
        raise FileExistsError('Do not overwrite a previous validation')
    signature_tests()
    results = []
    for identity in read(run / 'run.json')['cases']:
        folder = run / identity
        report = read(folder / 'report.json')
        if report['status'] != 'completed' or not report['within_cap']:
            raise ValueError('Asset export not complete within the declared budget')
        artifacts = read(folder / 'artifacts.json')
        for name, entry in artifacts.items():
            if sha(folder / name) != entry['sha256'] or (folder / name).stat().st_size != entry['bytes']:
                raise ValueError('Asset artifact changed')
        bpy.ops.wm.open_mainfile(filepath=str(folder / 'asset.blend'))
        objects = list(bpy.context.scene.objects)
        if any(o.type not in ('MESH', 'CURVE', 'EMPTY') or o.animation_data or o.constraints for o in objects):
            raise ValueError('Asset has unexpected scene/animated objects')
        roots = [o for o in objects if o.get('instance_id')]
        if len(roots) != 1 or roots[0]['instance_id'] != report['object_id']:
            raise ValueError('Asset contains unrelated semantic roots')
        native_v, native_f = scene_geometry(objects)
        with np.load(folder / 'geometry.npz') as data:
            if geometry_signature(native_v, native_f) != geometry_signature(data['vertices'], data['faces']):
                raise ValueError('Saved .blend differs from its native export')
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(folder / 'object.glb'))
        bpy.context.view_layer.update()
        imported = list(bpy.context.scene.objects)
        if any(o.type not in ('MESH', 'EMPTY') for o in imported):
            raise ValueError('Unexpected GLB scene object')
        glb_v, glb_f = scene_geometry(imported)
        np.savez_compressed(folder / 'roundtrip-geometry.npz', vertices=glb_v, faces=glb_f)
        native_bounds = np.array([native_v.min(0),native_v.max(0)])
        exported_bounds = np.array([glb_v.min(0),glb_v.max(0)])
        maximum_bound_error = float(np.abs(native_bounds-exported_bounds).max())
        if maximum_bound_error > 2e-6:
            raise ValueError('GLB axis/scale round-trip bounds mismatch')
        result = dict(case=identity, status='passed', asset_scene_only=True,
                      native_vertices=len(native_v), native_triangles=len(native_f),
                      glb_vertices=len(glb_v), glb_triangles=len(glb_f),
                      native_signature=geometry_signature(native_v,native_f),
                      maximum_roundtrip_bounds_error_m=maximum_bound_error,
                      artifact_hashes={n:e['sha256'] for n,e in artifacts.items()},
                      roundtrip_geometry_sha256=sha(folder / 'roundtrip-geometry.npz'))
        write(folder / 'validation.json', result)
        results.append(result)
        event(run, 'standalone_asset_validated', **result)
    write(run / 'validation.json', dict(status='passed', cases=results,
                                       blender_version=bpy.app.version_string,
                                       canonical_geometry_tests='Permutation invariance and changed-geometry rejection passed.',
                                       room_opened=False))
    print('A_STANDALONE_ASSETS_VALIDATED', len(results), flush=True)


if __name__ == '__main__':
    main()
