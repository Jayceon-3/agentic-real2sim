"""Shared primitive helpers and standalone A-asset export/inspection; no room loader."""
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys
import time

import bpy
import numpy as np
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'third_party/aha-3d/src'))
from aha3d.blender import roomkit
from aha3d.blender.orientation import tag_orientation
from aha3d.blender.semantics import adopt_group, descendants


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def event(run, action, **values):
    with (run / 'operations.jsonl').open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(dict(time=datetime.now(timezone.utc).isoformat(), action=action, **values)) + '\n')


def material(name, color, roughness=.5, metallic=0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Base Color'].default_value = (*color, 1)
    bsdf.inputs['Roughness'].default_value = roughness
    bsdf.inputs['Metallic'].default_value = metallic
    return mat


def finish(obj, name, mat, smooth=False):
    obj.name = name
    if mat:
        obj.data.materials.append(mat)
    if smooth and obj.type == 'MESH':
        for polygon in obj.data.polygons:
            polygon.use_smooth = True
    return obj


def box(name, location, dimensions, mat, edge=.008):
    return roomkit.box(name, location, dimensions, mat, edge=edge)


def ellipsoid(name, location, size, mat):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, location=location)
    obj = bpy.context.object
    obj.scale = tuple(v / 2 for v in size)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(obj, name, mat, True)


def cylinder(name, start, end, radius, mat, vertices=24, radius2=None):
    start, end = Vector(start), Vector(end)
    direction = end - start
    if direction.length < 1e-7:
        raise ValueError('Cylinder endpoints coincide')
    if radius2 is None:
        bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=direction.length,
                                           location=(start + end) / 2)
    else:
        bpy.ops.mesh.primitive_cone_add(vertices=vertices, radius1=radius, radius2=radius2,
                                       depth=direction.length, location=(start + end) / 2)
    obj = bpy.context.object
    obj.rotation_euler = direction.to_track_quat('Z', 'Y').to_euler()
    return finish(obj, name, mat, True)


def torus(name, location, major_radius, minor_radius, mat, rotation=(0, 0, 0)):
    bpy.ops.mesh.primitive_torus_add(major_segments=64, minor_segments=12,
                                   location=location, rotation=rotation,
                                   major_radius=major_radius, minor_radius=minor_radius)
    return finish(bpy.context.object, name, mat, True)


def tube(name, points, radius, mat):
    data = bpy.data.curves.new(name, 'CURVE')
    data.dimensions = '3D'
    data.resolution_u = 16
    data.bevel_depth = radius
    data.bevel_resolution = 4
    data.use_fill_caps = True
    spline = data.splines.new('BEZIER')
    spline.bezier_points.add(len(points) - 1)
    for point, xyz in zip(spline.bezier_points, points):
        point.co = xyz
        point.handle_left_type = point.handle_right_type = 'AUTO'
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    if mat:
        data.materials.append(mat)
    return obj


def scene_geometry(objects):
    vertices, faces, offset = [], [], 0
    graph = bpy.context.evaluated_depsgraph_get()
    for obj in objects:
        if obj.type not in ('MESH', 'CURVE'):
            continue
        evaluated = obj.evaluated_get(graph)
        mesh = evaluated.to_mesh()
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
        raise ValueError('Asset has no evaluated triangles')
    vertices, faces = np.concatenate(vertices), np.concatenate(faces)
    if not np.isfinite(vertices).all():
        raise ValueError('Asset contains nonfinite geometry')
    return vertices, faces


def geometry_signature(vertices, faces):
    """Canonical triangle soup identity independent of Blender object iteration."""
    triangles = np.asarray(vertices[faces], dtype=np.float32)
    order = np.lexsort((triangles[:, :, 2], triangles[:, :, 1], triangles[:, :, 0]), axis=1)
    triangles = np.take_along_axis(triangles, order[:, :, None], axis=1).reshape(-1, 9)
    order = np.lexsort(triangles[:, ::-1].T)
    return hashlib.sha256(np.ascontiguousarray(triangles[order]).tobytes()).hexdigest()


def inspect_asset(folder, bounds):
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.render.resolution_x = scene.render.resolution_y = 512
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.display.shading.color_type = 'MATERIAL'
    scene.display.shading.light = 'STUDIO'
    scene.display.shading.show_shadows = True
    scene.display.shading.show_cavity = True
    scene.display.shading.background_type = 'WORLD'
    if scene.world is None:
        scene.world = bpy.data.worlds.new('Standalone asset inspection')
    scene.world.color = (.08, .08, .08)
    center = (Vector(bounds['min']) + Vector(bounds['max'])) / 2
    extent = max(bounds['dimensions'])
    bpy.ops.object.camera_add()
    cam = bpy.context.object
    scene.camera = cam
    cam.data.type = 'ORTHO'
    cam.data.ortho_scale = extent * 1.35
    images = []
    for label, direction in [('plus-x', (1, 0, .4)), ('minus-x', (-1, 0, .4)),
                             ('front-minus-y', (0, -1, .4)), ('back-plus-y', (0, 1, .4)),
                             ('plan', (0, 0, 1)), ('three-quarter', (1, -1, .6))]:
        cam.location = center + Vector(direction) * extent * 3
        cam.rotation_euler = (center - cam.location).to_track_quat('-Z', 'Y').to_euler()
        path = folder / 'inspection' / f'{label}.png'
        scene.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        images.append(dict(view=label, image=str(path.relative_to(folder)), sha256=sha(path)))
    return images


def author(run, identity, semantic_class, builder):
    started = time.perf_counter()
    config = read(run / 'run.json')
    for path, expected in config['input_hashes'].items():
        if sha(run / path) != expected:
            raise ValueError('Changed source packet: ' + path)
    clock = read(run / 'clocks' / f'{identity}.json')
    elapsed = (datetime.now(timezone.utc) - datetime.fromisoformat(clock['started_at'])).total_seconds()
    if elapsed >= config['per_target_cap_seconds']:
        raise TimeoutError('Authoring budget expired before Blender execution')
    folder = run / identity
    folder.mkdir(exist_ok=False)
    (folder / 'inspection').mkdir()
    report = dict(status='running', case=identity, condition='A', route=config['route'],
                  object_id=read(run / 'inputs' / identity / 'input-metadata.json')['object_id'],
                  blender_version=bpy.app.version_string, source_freeze_sha256=config['source_freeze_sha256'],
                  room_imported=False, alignment_or_evaluation_used=False,
                  prior_conversation_exposure=config['contamination_limit'], started_at=datetime.now(timezone.utc).isoformat())
    write(folder / 'report.json', report)
    event(run, 'asset_execution_started', case=identity)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    priors = read(run / 'inputs' / identity / 'shared-priors.json')
    builder(priors)
    parts = [o for o in bpy.context.scene.objects if o.type in ('MESH', 'CURVE')]
    if not parts or any(o.animation_data for o in parts):
        raise ValueError('Expected fresh static geometry')
    root = adopt_group(parts, semantic_class, report['object_id'])
    orientation = dict(schema_version=1, front_axis='-Y', up_axis='Z', symmetry='none',
                       origin='source_root', semantic_front='seating' if identity == 'operator-chair' else 'generic',
                       status='authored', evidence='Fresh procedural authoring in Z-up local coordinates; chair seat opens toward -Y, desk long axis is X, chandelier canopy is above ring.')
    tag_orientation(root, orientation)
    root['asset_condition'] = 'A'
    root['source_freeze_sha256'] = config['source_freeze_sha256']
    root['authoring_route'] = config['route']
    bpy.context.view_layer.update()
    vertices, faces = scene_geometry(parts)
    bounds = dict(min=vertices.min(0).tolist(), max=vertices.max(0).tolist(),
                  dimensions=np.ptp(vertices, axis=0).tolist())
    np.savez_compressed(folder / 'geometry.npz', vertices=vertices, faces=faces)
    expected_names = sorted(o.name for o in parts)
    asset = folder / 'asset.blend'
    bpy.ops.wm.save_as_mainfile(filepath=str(asset))
    bpy.ops.wm.open_mainfile(filepath=str(asset))
    roots = [o for o in bpy.context.scene.objects if o.get('instance_id')]
    if len(roots) != 1 or roots[0]['instance_id'] != report['object_id']:
        raise ValueError('Reopened asset has an incorrect semantic root')
    children = descendants(roots[0])
    if sorted(o.name for o in children) != expected_names:
        raise ValueError('Saved editable asset hierarchy changed')
    actual_vertices, actual_faces = scene_geometry(children)
    if geometry_signature(actual_vertices, actual_faces) != geometry_signature(vertices, faces):
        raise ValueError('Saved asset geometry changed')
    bpy.ops.object.select_all(action='DESELECT')
    for obj in [roots[0]] + children:
        obj.select_set(True)
    glb = folder / 'object.glb'
    bpy.ops.export_scene.gltf(filepath=str(glb), export_format='GLB', use_selection=True,
                              export_apply=True, export_extras=True, export_cameras=False, export_lights=False)
    images = inspect_asset(folder, bounds)
    # Inspection cameras exist only in memory; asset.blend remains a clean asset.
    elapsed = (datetime.now(timezone.utc) - datetime.fromisoformat(clock['started_at'])).total_seconds()
    report.update(status='completed', stage='standalone_asset_exported', bounds=bounds,
                  parts=len(parts), evaluated_vertices=len(vertices), evaluated_triangles=len(faces),
                  reopened_verified=True, native_front='-Y', native_up='Z', long_axis='X' if identity == 'desk' else None,
                  inspection=images, blender_execution_seconds=time.perf_counter() - started,
                  measured_dispatch_to_execution_end_seconds=elapsed, within_cap=elapsed <= config['per_target_cap_seconds'],
                  orientation=orientation, finished_at=datetime.now(timezone.utc).isoformat(),
                  quality_acceptance='pending_source_visual_review_then_matched_evaluation')
    write(folder / 'report.json', report)
    write(folder / 'artifacts.json', {n: dict(bytes=(folder / n).stat().st_size, sha256=sha(folder / n))
                                    for n in ('asset.blend', 'object.glb', 'geometry.npz')})
    event(run, 'asset_exported', case=identity, execution_seconds=report['blender_execution_seconds'],
          dispatch_elapsed_seconds=elapsed, parts=len(parts))
    if not report['within_cap']:
        raise TimeoutError('Completed output exceeded the per-object asset budget; retain as budget failure')
    print('A_ASSET_EXPORTED', identity, 'parts', len(parts), flush=True)


def resume_saved_asset(run, identity):
    """Resume export after a technical validator failure without rerunning geometry."""
    folder = run / identity
    if (folder / 'object.glb').exists():
        raise FileExistsError('A completed export must not be overwritten')
    report = read(folder / 'report.json')
    write(folder / 'report-attempt-001.json', report)
    started = time.perf_counter()
    asset = folder / 'asset.blend'
    original_hash = sha(asset)
    with np.load(folder / 'geometry.npz') as data:
        expected_v, expected_f = data['vertices'], data['faces']
    bpy.ops.wm.open_mainfile(filepath=str(asset))
    roots = [o for o in bpy.context.scene.objects if o.get('instance_id')]
    if len(roots) != 1 or roots[0]['instance_id'] != report['object_id']:
        raise ValueError('Incorrect saved standalone asset root')
    children = descendants(roots[0])
    vertices, faces = scene_geometry(children)
    signature = geometry_signature(vertices, faces)
    if signature != geometry_signature(expected_v, expected_f):
        write(folder / 'geometry-mismatch.json', dict(expected=geometry_signature(expected_v, expected_f),
                                                     actual=signature, expected_vertices=len(expected_v),
                                                     actual_vertices=len(vertices)))
        raise ValueError('Reopened geometry differs beyond object enumeration')
    bpy.ops.object.select_all(action='DESELECT')
    for obj in [roots[0]] + children:
        obj.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(folder / 'object.glb'), export_format='GLB', use_selection=True,
                              export_apply=True, export_extras=True, export_cameras=False, export_lights=False)
    bounds = dict(min=vertices.min(0).tolist(), max=vertices.max(0).tolist(), dimensions=np.ptp(vertices, axis=0).tolist())
    images = inspect_asset(folder, bounds)
    if sha(asset) != original_hash:
        raise ValueError('Technical resume altered the saved asset')
    clock = read(run / 'clocks' / f'{identity}.json')
    elapsed = (datetime.now(timezone.utc) - datetime.fromisoformat(clock['started_at'])).total_seconds()
    report.update(status='completed', stage='standalone_asset_exported', bounds=bounds,
                  parts=len(children), evaluated_vertices=len(vertices), evaluated_triangles=len(faces),
                  reopened_verified=True, native_front='-Y', native_up='Z', long_axis='X',
                  inspection=images, measured_dispatch_to_execution_end_seconds=elapsed,
                  technical_resume_seconds=time.perf_counter() - started, within_cap=elapsed <= 1200,
                  geometry_signature=signature, geometry_unchanged_during_resume=True,
                  orientation=json.loads(roots[0]['asset_orientation_json']),
                  finished_at=datetime.now(timezone.utc).isoformat(),
                  quality_acceptance='pending_source_visual_review_then_matched_evaluation')
    write(folder / 'report.json', report)
    write(folder / 'artifacts.json', {n: dict(bytes=(folder / n).stat().st_size, sha256=sha(folder / n))
                                    for n in ('asset.blend', 'object.glb', 'geometry.npz')})
    event(run, 'technical_export_resumed', case=identity, native_geometry_unchanged=True,
          reason='Object enumeration changed after save/reopen; canonical triangle-soup identity passes.',
          dispatch_elapsed_seconds=elapsed)
    if not report['within_cap']:
        raise TimeoutError('Asset budget exceeded; preserve output as a budget failure')
    print('A_ASSET_EXPORT_RESUMED', identity, flush=True)
