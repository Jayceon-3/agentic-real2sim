"""Extract or transform original A geometry and render with the shared B renderer."""
import argparse
import importlib.util
import math
from pathlib import Path
import sys
from types import SimpleNamespace

import bpy
import numpy as np
from mathutils import Matrix

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from a_common import ROOT, digest, event, read, validate_freeze, validate_run, world_delta, write
sys.path.insert(0, str(ROOT / 'third_party/aha-3d/src'))
spec = importlib.util.spec_from_file_location('shared_scene', HERE / 'scene.py')
scene_tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scene_tool)


def triangles(objects):
    vertices, faces, offset = [], [], 0
    graph = bpy.context.evaluated_depsgraph_get()
    for obj in objects:
        if obj.type not in {'MESH', 'CURVE', 'FONT'} or obj.hide_render:
            continue
        evaluated = obj.evaluated_get(graph)
        mesh = evaluated.to_mesh()
        if mesh is None:
            continue
        mesh.calc_loop_triangles()
        points = np.array([v.co[:] for v in mesh.vertices], dtype=np.float64).reshape(-1, 3)
        matrix = np.array(obj.matrix_world)
        indices = np.array([t.vertices[:] for t in mesh.loop_triangles], dtype=np.int32).reshape(-1, 3)
        if len(indices):
            vertices.append((points @ matrix[:3, :3].T + matrix[:3, 3]).astype(np.float32))
            faces.append(indices + offset)
            offset += len(points)
        evaluated.to_mesh_clear()
    if not faces:
        raise ValueError('No renderable triangles')
    return np.concatenate(vertices), np.concatenate(faces)


def fingerprints(target):
    """Include target local meshes/transforms and non-target world geometry identity."""
    result = {}
    for obj in bpy.context.scene.objects:
        is_target = scene_tool.owner(obj) == target
        is_root = obj.get('instance_id') == target
        record = dict(type=obj.type, parent=obj.parent.name if obj.parent else None,
                      semantic_id=obj.get('instance_id'), semantic_class=obj.get('semantic_class'),
                      hide_render=obj.hide_render, materials=[s.material.name if s.material else None for s in obj.material_slots])
        if not is_root:
            record['matrix'] = np.round(np.array(obj.matrix_local if is_target else obj.matrix_world), 5).tolist()
        if obj.type == 'MESH':
            record['mesh'] = digest_mesh(obj)
        result[obj.name] = record
    return result


def digest_mesh(obj):
    import hashlib
    data = np.array([v.co[:] for v in obj.data.vertices], dtype=np.float32).tobytes()
    data += repr([tuple(p.vertices) for p in obj.data.polygons]).encode()
    return dict(sha256=hashlib.sha256(data).hexdigest(), vertices=len(obj.data.vertices), polygons=len(obj.data.polygons))


def prepare(run, lock_path, lock):
    from aha3d.blender.body import camera_matrices
    folder = run / 'geometry'
    folder.mkdir(exist_ok=False)
    bpy.ops.wm.open_mainfile(filepath=str(ROOT / lock['resources']['scene']['path']))
    scene = bpy.context.scene
    scene.frame_set(1)
    scene.render.resolution_x, scene.render.resolution_y = lock['protocol']['image_size']
    scene.render.resolution_percentage = 100
    reference = bpy.data.collections.get('REFERENCE_ONLY - hide for authored-room delivery')
    excluded = set(reference.all_objects) if reference else set()
    objects = [o for o in scene.objects if o not in excluded and not o.hide_render]
    report = {'scene': {}, 'lock_sha256': digest(lock_path), 'condition': 'A'}
    for obj in lock['objects']:
        identity, target = obj['id'], obj['instance_id']
        scene.frame_set(1)
        target_objects = [o for o in objects if scene_tool.owner(o) == target]
        if any(o.animation_data for o in target_objects):
            raise ValueError('Animated A targets require a new protocol')
        vertices, faces = triangles(target_objects)
        low, high = vertices.min(0), vertices.max(0)
        center = (low + high) / 2
        # Original authoring uses -Y front; the guest chair is placed at -90 deg.
        # Undo the expected world facing to give A the same native front as B.
        angle = math.radians(0 if identity == 'cabinet' else 90)
        c, s = math.cos(angle), math.sin(angle)
        normal = np.eye(4)
        normal[:3, :3] = [[c,-s,0],[s,c,0],[0,0,1]]
        normal[:3, 3] = -normal[:3, :3] @ center
        native = vertices @ normal[:3, :3].T + normal[:3, 3]
        np.savez_compressed(folder / (identity + '.npz'), vertices=native.astype(np.float32), faces=faces)
        occluders = triangles([o for o in objects if scene_tool.owner(o) != target])
        np.savez_compressed(folder / ('occluders-' + identity + '.npz'), vertices=occluders[0], faces=occluders[1])
        report['scene'][identity] = dict(min=low.tolist(), max=high.tolist(), world_to_native=normal.tolist(),
                                         source_geometry='Original evaluated target mesh; no GLB import or mesh repair')
        for view in obj['views']:
            if view['role'] != 'alignment':
                continue
            scene.frame_set(view['frame'] + 1)
            k, rt, *_ = camera_matrices(scene, bpy.context.evaluated_depsgraph_get())
            np.savez(folder / f'camera-{view["frame"]}.npz', K=k, rt=rt)
    write(folder / 'export.json', report)


def build(run, lock, identity):
    obj = next(o for o in lock['objects'] if o['id'] == identity)
    target = obj['instance_id']
    bpy.ops.wm.open_mainfile(filepath=str(ROOT / lock['resources']['scene']['path']))
    bpy.context.scene.frame_set(1)
    bpy.context.view_layer.update()
    before = fingerprints(target)
    roots = [o for o in bpy.context.scene.objects if o.get('instance_id') == target]
    if len(roots) != 1:
        raise ValueError('Expected one semantic target root')
    root = roots[0]
    placement = read(run / 'placements' / (identity + '.json'))
    normal = read(run / 'geometry/export.json')['scene'][identity]['world_to_native']
    delta = world_delta(placement, normal)
    root_name = root.name
    original_world = root.matrix_world.copy()
    root.matrix_world = Matrix(delta.tolist()) @ original_world
    bpy.context.view_layer.update()
    folder = run / 'scenes' / identity
    folder.mkdir(parents=True, exist_ok=False)
    path = folder / 'scene.blend'
    bpy.ops.wm.save_as_mainfile(filepath=str(path))
    bpy.ops.wm.open_mainfile(filepath=str(path))
    bpy.context.scene.frame_set(1)
    bpy.context.view_layer.update()
    after = fingerprints(target)
    changed = [name for name in set(before) | set(after) if before.get(name) != after.get(name)]
    if changed:
        write(folder / 'build-failure.json', {'changed_objects': changed})
        raise ValueError('Geometry/material/part or non-target invariants changed: ' + repr(changed))
    actual = np.array(bpy.data.objects[root_name].matrix_world)
    if not np.allclose(actual, delta @ np.array(original_world), atol=1e-5):
        raise ValueError('Saved transform differs from selected whole-object similarity')
    write(folder / 'build.json', dict(condition='A', object=identity, status='passed',
          source_scene_sha256=lock['resources']['scene']['sha256'], scene_sha256=digest(path),
          placement_sha256=digest(run / 'placements' / (identity + '.json')),
          world_delta=delta.tolist(), non_target_and_target_part_invariants='passed',
          objects_checked=len(before)))
    from aha3d.blender.placement_check import check
    from aha3d.placement.report import write_report
    reference = bpy.data.collections.get('REFERENCE_ONLY - hide for authored-room delivery')
    if reference:
        reference.hide_render = True
    report = check(read(ROOT / 'configs/office48_placement_v1.json'))
    diagnostics = folder / 'placement'
    diagnostics.mkdir()
    write_report(diagnostics, report)
    write(folder / 'target_placement_summary.json', dict(summary=report.get('summary'), target=target,
          target_issues=[v for v in report.get('issues', []) if target in v.get('objects', [])],
          scene_sha256=digest(path), scope='Static diagnostics only; unresolved issues require recorded review.'))


def inspection(run, identity):
    from mathutils import Vector
    path = run / 'scenes' / identity / 'scene.blend'
    bpy.ops.wm.open_mainfile(filepath=str(path))
    scene = bpy.context.scene
    target = 'furniture/cabinet' if identity == 'cabinet' else 'furniture/chair-guest-1'
    objects = [o for o in scene.objects if scene_tool.owner(o) == target]
    points, _ = triangles(objects)
    center = Vector(((points.min(0) + points.max(0)) / 2).tolist())
    extent = float(np.ptp(points, axis=0).max())
    for obj in scene.objects:
        if obj not in objects:
            obj.hide_render = True
    bpy.ops.object.camera_add()
    camera = bpy.context.object
    scene.camera = camera
    camera.data.type = 'ORTHO'
    camera.data.ortho_scale = extent * 1.4
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.render.resolution_x = scene.render.resolution_y = 480
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.display.shading.color_type = 'MATERIAL'
    scene.display.shading.light = 'STUDIO'
    folder = run / 'review' / identity
    folder.mkdir(exist_ok=False)
    front = (-1, 0, 0) if identity == 'chair' else (0, -1, 0)
    views = {'plan': (0, 0, 1), 'front': front, 'side': (0, 1, 0) if identity == 'chair' else (1, 0, 0)}
    evidence = []
    for name, direction in views.items():
        camera.location = center + Vector(direction) * extent * 3
        camera.rotation_euler = (center - camera.location).to_track_quat('-Z', 'Y').to_euler()
        image = folder / (name + '.png')
        scene.render.filepath = str(image)
        bpy.ops.render.render(write_still=True)
        evidence.append(dict(path=str(image.relative_to(run)), sha256=digest(image)))
    write(folder / 'inspection.json', dict(scene_sha256=digest(path), images=evidence,
          status='generated_for_review_not_automatically_accepted'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--stage', choices=['prepare', 'build', 'alignment', 'evaluation', 'inspection'], required=True)
    parser.add_argument('--object', choices=['cabinet', 'chair'])
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    run = args.run.resolve()
    config, lock_path, lock = validate_run(run)
    if args.stage in ['prepare', 'build'] and (run / 'frozen-candidates.json').exists():
        raise ValueError('A selection is already frozen')
    event(run, 'blender_start', stage=args.stage, object=args.object)
    if args.stage == 'prepare':
        prepare(run, lock_path, lock)
    elif args.object is None:
        parser.error('--object is required for this stage')
    elif args.stage == 'build':
        build(run, lock, args.object)
    elif args.stage == 'inspection':
        inspection(run, args.object)
    else:
        if args.stage == 'evaluation':
            validate_freeze(run)
        obj = next(o for o in lock['objects'] if o['id'] == args.object)
        path = run / 'scenes' / args.object / 'scene.blend'
        if digest(path) != read(path.parent / 'build.json')['scene_sha256']:
            raise ValueError('Scene changed after build')
        scene_tool.render(SimpleNamespace(root=ROOT, lock=lock_path, scene=path,
                          out=run / 'renders' / args.stage / args.object,
                          role=args.stage, label='A-run-1', samples=32, device=config['device']), lock, obj)
    event(run, 'blender_complete', stage=args.stage, object=args.object)


if __name__ == '__main__':
    main()
