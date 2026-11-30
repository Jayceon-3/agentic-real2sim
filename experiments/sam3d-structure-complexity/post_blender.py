"""Export native A/B triangles, import selected placements and render alignment views."""
import argparse
import hashlib
import importlib.util
from pathlib import Path
import sys
import time
from types import SimpleNamespace

import bpy
import numpy as np
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from post_common import ROOT, CASES, digest, event, read, validate, write
sys.path.insert(0, str(ROOT / 'third_party/aha-3d/src'))


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


tool = module('shared_scene_renderer', ROOT / 'experiments/office48-sam3d-ab/scene.py')
sys.path.insert(0, str(ROOT / 'experiments/office48-sam3d-ab'))
mesh_tool = module('shared_a_geometry', ROOT / 'experiments/office48-sam3d-ab/a_blender.py')


def fingerprints(target):
    bpy.context.scene.frame_set(1)
    bpy.context.view_layer.update()
    result = {}
    for obj in bpy.context.scene.objects:
        if tool.owner(obj) == target:
            continue
        record = dict(type=obj.type, parent=obj.parent.name if obj.parent else None,
                      matrix=np.round(np.array(obj.matrix_world), 6).tolist(),
                      material_names=[s.material.name if s.material else None for s in obj.material_slots],
                      instance_id=obj.get('instance_id'), semantic_class=obj.get('semantic_class'),
                      hide_render=obj.hide_render)
        if obj.type == 'MESH':
            record['mesh'] = mesh_tool.digest_mesh(obj)
        result[obj.name] = record
    return result


def save_geometry(path, objects):
    vertices, faces = mesh_tool.triangles(objects)
    if not np.isfinite(vertices).all() or not len(faces):
        raise ValueError('Invalid or empty geometry')
    np.savez_compressed(path, vertices=vertices, faces=faces)
    return dict(vertices=len(vertices), triangles=len(faces), min=vertices.min(0).tolist(),
                max=vertices.max(0).tolist(), sha256=digest(path))


def inspection(run, name, stats):
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.render.resolution_x = scene.render.resolution_y = 384
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.display.shading.color_type = 'MATERIAL'
    scene.display.shading.light = 'STUDIO'
    scene.display.shading.show_shadows = True
    scene.display.shading.show_cavity = True
    scene.display.shading.background_type = 'WORLD'
    if scene.world is None:
        scene.world = bpy.data.worlds.new('Native inspection world')
    scene.world.color = (.08, .08, .08)
    center = (Vector(stats['min']) + Vector(stats['max'])) * .5
    extent = max(b - a for a, b in zip(stats['min'], stats['max']))
    bpy.ops.object.camera_add()
    cam = bpy.context.object
    scene.camera = cam
    cam.data.type = 'ORTHO'
    cam.data.ortho_scale = extent * 1.4
    for label, direction in [('plus-x', (1, 0, .45)), ('minus-x', (-1, 0, .45)),
                             ('plus-y', (0, 1, .45)), ('minus-y', (0, -1, .45))]:
        cam.location = center + Vector(direction) * (extent * 3)
        cam.rotation_euler = (center - cam.location).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = str(run / 'inspection' / f'{name}-{label}.png')
        bpy.ops.render.render(write_still=True)


def export(run, freeze, generation, lock):
    from aha3d.blender.body import camera_matrices
    report = dict(status='running', cases={})
    if (run / 'geometry/export.json').exists():
        raise FileExistsError('Geometry export already exists')
    for case in lock['cases']:
        name = case['id']
        bpy.ops.wm.open_mainfile(filepath=str(freeze / case['template']))
        scene = bpy.context.scene
        scene.frame_set(1)
        if any(tool.owner(o) == case['target_id'] for o in scene.objects):
            raise ValueError('Old target leaked into the shared template')
        stats = dict(occluders=save_geometry(run / 'geometry' / f'occluders-{name}.npz', list(scene.objects)))
        for view in case['views']:
            if view['role'] != 'alignment':
                continue
            scene.frame_set(view['frame'] + 1)
            scene.render.resolution_x, scene.render.resolution_y = case['image_size']
            scene.render.resolution_percentage = 100
            k, rt, *_ = camera_matrices(scene, bpy.context.evaluated_depsgraph_get())
            np.savez(run / 'geometry' / f'{name}-camera-{view["frame"]}.npz', K=k, rt=rt)
        condition = read(run / 'run.json')['condition']
        if condition == 'A':
            bpy.ops.wm.open_mainfile(filepath=str(generation / name / 'asset.blend'))
        else:
            bpy.ops.wm.read_factory_settings(use_empty=True)
            bpy.ops.import_scene.gltf(filepath=str(generation / name / 'object.glb'))
        bpy.context.view_layer.update()
        objects = list(bpy.context.scene.objects)
        if condition == 'A':
            if any(o.type not in ('MESH', 'CURVE', 'EMPTY') or o.animation_data or o.constraints for o in objects):
                raise ValueError('Expected a static native A asset')
            roots = [o for o in objects if o.get('instance_id')]
            if len(roots) != 1 or roots[0]['instance_id'] != case['target_id']:
                raise ValueError('Incorrect native A root')
            objects = sorted(objects, key=lambda o: o.name)
            stats['native_part_order'] = [o.name for o in objects]
        elif any(o.type not in ('MESH', 'EMPTY') or o.animation_data or o.constraints or o.modifiers for o in objects):
            raise ValueError('Expected a static native GLB')
        stats['asset'] = save_geometry(run / 'geometry' / f'{name}.npz', objects)
        stats['materials'] = sorted({s.material.name for o in objects for s in o.material_slots if s.material})
        stats['images'] = [dict(name=i.name, packed=bool(i.packed_file), size=list(i.size)) for i in bpy.data.images]
        stats['glb_sha256'] = digest(generation / name / 'object.glb')
        inspection(run, name, stats['asset'])
        report['cases'][name] = stats
        write(run / 'geometry/export.json', report)
        event(run, 'native_geometry_exported', case=name, **stats['asset'])
    report['status'] = 'completed'
    write(run / 'geometry/export.json', report)


def import_native_a(run, generation, case, source, placement_path, folder):
    """Append the exact frozen editable hierarchy; apply only its placement root."""
    import math
    from mathutils import Euler, Matrix
    from aha3d.blender.semantics import export_semantics
    importer = module('a_placement_contract', ROOT / 'scripts/sam3d_objects/import_blender.py')
    placement = importer.load_placement(placement_path)
    if any(abs(s - placement['scale'][0]) > 1e-8 for s in placement['scale']):
        raise ValueError('Only positive uniform scale is permitted')
    native_path = generation / case['id'] / 'asset.blend'
    folder.mkdir(exist_ok=False)
    started = time.perf_counter()
    with bpy.data.libraries.load(str(native_path), link=False) as (library, selected):
        source_object_names = list(library.objects)
        selected.objects = source_object_names.copy()
    imported = list(selected.objects)
    for obj in imported:
        if obj.name not in bpy.context.scene.objects:
            bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.update()
    target_roots = [o for o in imported if o.get('instance_id')]
    if (len(target_roots) != 1 or target_roots[0]['instance_id'] != case['target_id']
            or any(o.animation_data or o.constraints for o in imported)):
        raise ValueError('Unexpected native A hierarchy')
    root = target_roots[0]
    if root.get('semantic_class') != placement['semantic_class']:
        raise ValueError('A placement class differs from native semantic root')
    if not np.allclose(np.array(root.matrix_world), np.eye(4), atol=1e-7):
        raise ValueError('Native A root must be in its declared local coordinates')
    original_names = read(run / 'geometry/export.json')['cases'][case['id']]['native_part_order']
    # The destination list corresponds to the explicitly requested source names.
    if len(imported) != len(original_names):
        raise ValueError('Native part count changed')
    for obj, name in zip(imported, source_object_names):
        obj['a_native_part_name'] = name
    if sorted(o['a_native_part_name'] for o in imported) != original_names:
        raise ValueError('Native part identity changed during append')
    rotation = Euler([math.radians(v) for v in placement['rotation_euler_xyz_deg']], 'XYZ')
    root.matrix_world = (Matrix.Translation(Vector(placement['translation_m']))
                         @ rotation.to_matrix().to_4x4()
                         @ Matrix.Diagonal((*placement['scale'], 1.0)))
    if placement.get('support_id'):
        root['support_id'] = placement['support_id']
    root['a_native_asset_sha256'] = digest(native_path)
    root['a_placement_sha256'] = digest(placement_path)
    bpy.context.view_layer.update()
    matrix = np.array(root.matrix_world)
    bpy.ops.file.make_paths_absolute()
    target = folder / 'scene.blend'
    bpy.ops.wm.save_as_mainfile(filepath=str(target))
    bpy.ops.wm.open_mainfile(filepath=str(target))
    reopened = next(o for o in bpy.context.scene.objects if o.get('instance_id') == case['target_id'])
    if not np.allclose(np.array(reopened.matrix_world), matrix, atol=1e-6):
        raise ValueError('A placement changed after reopening')
    export_semantics(folder / 'semantics.json')
    write(folder / 'import_report.json', dict(status='completed', condition='A', stage='complete',
          object_id=case['target_id'], replace=False, route='append_frozen_native_editable_asset',
          inputs=dict(scene=dict(path=str(source), sha256=digest(source)),
                      asset=dict(path=str(native_path), sha256=digest(native_path)),
                      placement=dict(path=str(placement_path), sha256=digest(placement_path))),
          placement=placement, matrix_world=matrix.tolist(), reopen_verified=True,
          output=dict(path=str(target), sha256=digest(target)), script_sha256=digest(__file__),
          total_seconds=time.perf_counter()-started,
          scope='Frozen native geometry, modifiers and materials retained; only complete-root placement changed.'))


def import_selected(run, freeze, generation, lock):
    importer = module('sam3d_importer', ROOT / 'scripts/sam3d_objects/import_blender.py')
    from aha3d.blender.ensemble import camera_check
    for case in lock['cases']:
        name, target = case['id'], case['target_id']
        folder = run / 'scenes' / name
        placement = run / 'placements' / f'{name}.json'
        if folder.exists():
            raise FileExistsError(str(folder))
        source = freeze / case['template']
        bpy.ops.wm.open_mainfile(filepath=str(source))
        before = fingerprints(target)
        condition = read(run / 'run.json')['condition']
        if condition == 'A':
            import_native_a(run, generation, case, source, placement, folder)
        else:
            importer.run(SimpleNamespace(scene=source, glb=generation / name / 'object.glb',
                                        placement=placement, object_id=target, replace=False, out=folder))
        after = fingerprints(target)
        differences = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
        report = dict(status='passed' if not differences else 'failed', differences=differences,
                      non_target_objects_checked=len(before), source_sha256=digest(source),
                      scene_sha256=digest(folder / 'scene.blend'),
                      camera_check=camera_check(bpy.context.scene, freeze / case['camera'],
                                               dict(frames=303, fps='30', start=1, end=303), [1280, 720], {}))
        write(folder / 'non_target_invariants.json', report)
        if differences:
            raise ValueError('Non-target changes: ' + repr(differences))
        geometry = np.load(run / 'geometry' / f'{name}.npz')
        local = np.asarray(geometry['vertices'], dtype=np.float64)
        root = next(o for o in bpy.context.scene.objects if o.get('instance_id') == target)
        matrix = np.array(root.matrix_world)
        world = local @ matrix[:3, :3].T + matrix[:3, 3]
        target_objects = [o for o in bpy.context.scene.objects if tool.owner(o) == target]
        if condition == 'A':
            target_objects.sort(key=lambda o: o['a_native_part_name'])
        actual_vertices, actual_faces = mesh_tool.triangles(target_objects)
        if actual_vertices.shape != world.shape or not np.array_equal(actual_faces, geometry['faces']):
            raise ValueError('Imported target topology differs from native geometry')
        maximum_error = float(np.abs(actual_vertices - world).max())
        write(folder / 'native_geometry_binding.json',
              dict(status='passed' if maximum_error < 2e-6 else 'failed',
                   maximum_world_vertex_error_m=maximum_error, topology_unchanged=True,
                   vertices=len(local), triangles=len(actual_faces),
                   glb_sha256=digest(generation / name / 'object.glb')))
        if maximum_error >= 2e-6:
            raise ValueError('Imported geometry differs from the whole-object transform')
        support = case['support_policy']['kind']
        fixed_top = support == 'fixed_ceiling_attachment'
        anchor = float(world[:, 2].max() if fixed_top else world[:, 2].min())
        expected = case['shared_priors']['world_bbox_max' if fixed_top else 'world_bbox_min'][2]
        write(folder / 'support.json', dict(policy=support, measured_z=anchor, expected_z=expected,
                                           error_m=abs(anchor - expected),
                                           floor_snap_applied=not fixed_top,
                                           bounds_min=world.min(0).tolist(), bounds_max=world.max(0).tolist(),
                                           scope='Shared bounding-anchor constraint, not a physical contact guarantee.'))
        if abs(anchor - expected) > 1e-5:
            raise ValueError('Saved support anchor changed')
        event(run, 'asset_imported_and_verified', case=name, **report)


def diagnostics(run, lock):
    from aha3d.blender.placement_check import check
    from aha3d.placement.report import write_report
    config = read(ROOT / 'configs/office48_placement_v1.json')
    for case in lock['cases']:
        folder = run / 'scenes' / case['id']
        bpy.ops.wm.open_mainfile(filepath=str(folder / 'scene.blend'))
        bpy.context.scene.frame_set(1)
        report = check(config)
        destination = folder / 'placement'
        destination.mkdir(exist_ok=False)
        write_report(destination, report)
        issues = [row for row in report['issues'] if case['target_id'] in row.get('objects', [])]
        write(folder / 'target-placement.json', dict(target_id=case['target_id'],
                                                    summary=report['summary'], target_issues=issues,
                                                    scene_sha256=digest(folder / 'scene.blend'),
                                                    scope='Static placement diagnostics; no dynamics or quality acceptance.'))
        event(run, 'static_placement_checked', case=case['id'], target_issues=issues)


def render(run, freeze, lock):
    # The adapter contains only alignment views. Evaluation files are not opened.
    adapter = dict(protocol=dict(image_size=[1280, 720]),
                   resources=dict(camera=dict(path=str(freeze / lock['cases'][0]['camera']))))
    adapter_path = run / 'alignment-render-contract.json'
    write(adapter_path, dict(shared_freeze_sha256=digest(freeze / 'lock.json'),
                             role='alignment', cases=[dict(id=c['id'], views=[v for v in c['views']
                                                  if v['role'] == 'alignment']) for c in lock['cases']]))
    for case in lock['cases']:
        obj = dict(id=case['id'], instance_id=case['target_id'],
                   views=[v for v in case['views'] if v['role'] == 'alignment'])
        condition = read(run / 'run.json')['condition']
        tool.render(SimpleNamespace(out=run / 'review' / case['id'], lock=adapter_path,
                                    scene=run / 'scenes' / case['id'] / 'scene.blend', role='alignment',
                                    label='B-seed-42' if condition == 'B' else 'A-procedural',
                                    samples=32, root=ROOT, device='CUDA'), adapter, obj)
        event(run, 'alignment_render_completed', case=case['id'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--stage', choices=['export', 'import', 'render', 'diagnostics'], required=True)
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    run = args.run.resolve()
    config, freeze, generation, lock = validate(run)
    started = time.perf_counter()
    event(run, 'blender_stage_started', stage=args.stage, blender_version=bpy.app.version_string)
    if args.stage == 'export':
        export(run, freeze, generation, lock)
    elif args.stage == 'import':
        import_selected(run, freeze, generation, lock)
    elif args.stage == 'render':
        render(run, freeze, lock)
    else:
        diagnostics(run, lock)
    event(run, 'blender_stage_completed', stage=args.stage, wall_seconds=time.perf_counter() - started)
    print(config['condition'] + '_POST_STAGE_COMPLETED', args.stage, flush=True)


if __name__ == '__main__':
    main()
