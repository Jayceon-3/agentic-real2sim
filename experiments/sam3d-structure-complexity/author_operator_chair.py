"""Fresh source-frame operator chair with a lofted back, seat and caster base."""
import argparse
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from author_asset_common import author, box, bpy, cylinder, ellipsoid, finish, material, np, tube


def back_shell(height_scale, width_scale, depth_scale, leather):
    # The source shows the rounded upper back; lower contours are occluded.
    z_keys = [.46, .51, .64, .82, .93, .972]
    widths = [.175, .215, .238, .240, .226, .205]
    center_y = [.135, .15, .18, .215, .225, .225]
    thickness = [.028, .047, .046, .042, .035, .012]
    levels = np.linspace(z_keys[0], z_keys[-1], 22)
    vertices = []
    count = 32
    for z in levels:
        width = np.interp(z, z_keys, widths) * width_scale
        cy = np.interp(z, z_keys, center_y) * depth_scale
        depth = np.interp(z, z_keys, thickness) * depth_scale
        for k in range(count):
            angle = k * 2 * math.pi / count
            cosine, sine = math.cos(angle), math.sin(angle)
            x = width * math.copysign(abs(cosine)**.45, cosine)
            y = cy + depth * math.copysign(abs(sine)**.65, sine)
            # Mild wrapping of the outer edges toward the front (-Y).
            y -= .025 * (abs(x) / max(width, 1e-6))**3 * depth_scale
            vertices.append((x, y, z * height_scale))
    faces = [tuple(reversed(range(count)))]
    for level in range(len(levels)-1):
        for k in range(count):
            a = level*count+k
            b = level*count+(k+1) % count
            faces.append((a, b, b+count, a+count))
    faces.append(tuple(range((len(levels)-1)*count, len(levels)*count)))
    mesh = bpy.data.meshes.new('A curved upholstered back')
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new('Rounded tapered back shell', mesh)
    bpy.context.scene.collection.objects.link(obj)
    finish(obj, obj.name, leather, True)


def build(prior):
    width, depth, height = prior['world_bbox_dimensions']
    ws, ds, hs = width/.635, depth/.552, height/.972
    black = material('A operator chair black upholstery', (.018, .020, .021), .66)
    metal = material('A operator chair dark swivel frame', (.026, .029, .032), .32, .55)
    rubber = material('A operator chair caster rubber', (.012, .013, .014), .8)
    back_shell(hs, ws, ds, black)
    box('Rounded upholstered seat', (0, -.035*ds, .463*hs), (.49*ws, .445*ds, .085*hs), black, edge=.04)
    box('Under-seat tilt housing', (0, .015*ds, .389*hs), (.22*ws, .235*ds, .075*hs), metal, edge=.025)
    cylinder('Central gas lift', (0, 0, .12*hs), (0, 0, .405*hs), .035*ws, metal)
    # Five radial supports are a standard completion of the partly visible base;
    # their exact unseen number and geometry are not established by this frame.
    for index in range(5):
        angle = 2*math.pi*index/5 + math.pi/2
        x, y = .274*ws*math.cos(angle), .244*ds*math.sin(angle)
        cylinder(f'Caster spoke {index}', (0, 0, .14*hs), (x, y, .073*hs), .022*min(ws,ds), metal, radius2=.016*min(ws,ds))
        cylinder(f'Caster stem {index}', (x, y, .07*hs), (x, y, .035*hs), .012*ws, metal)
        axle = (.026*ws*math.cos(angle+math.pi/2), .026*ds*math.sin(angle+math.pi/2), 0)
        for side in [-1, 1]:
            center = (x+side*axle[0]*.45, y+side*axle[1]*.45, .029*hs)
            start = tuple(center[k]-axle[k]*.2 for k in range(3))
            end = tuple(center[k]+axle[k]*.2 for k in range(3))
            cylinder(f'Caster {index} wheel {side}', start, end, .029*hs, rubber)
    for side in [-1, 1]:
        # Arm geometry is substantially hidden by the desk; log as inferred.
        x = side*.247*ws
        tube(f'Arm support {side}', [(x,.115*ds,.48*hs),(x,.12*ds,.57*hs),
                                     (x,.045*ds,.625*hs),(x,-.105*ds,.625*hs)], .018*ws, metal)
        box(f'Arm pad {side}', (x,-.025*ds,.64*hs), (.052*ws,.245*ds,.035*hs), black, edge=.016)
    cylinder('Seat adjustment lever', (.08*ws,.04*ds,.39*hs), (.255*ws,.015*ds,.395*hs), .009*ws, metal)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    author(args.run.resolve(), 'operator-chair', 'furniture/seating/chair', build)
