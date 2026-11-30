"""Fresh generation-frame desk: beveled slab, mirrored scroll trestles and stretcher."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from author_asset_common import author, box, bpy, finish, material


def scroll_panel(name, x, side, wood, length_scale, width_scale, height_scale):
    # A concave closed ribbon models the visible curled trestle wing. It is
    # authored from the generation image, not traced from a projected baseline.
    profile = [(.012, .655), (.065, .648), (.098, .575), (.137, .48),
               (.177, .365), (.214, .245), (.207, .161), (.178, .106),
               (.123, .089), (.079, .108), (.066, .149), (.078, .187),
               (.106, .203), (.133, .19), (.139, .161), (.122, .141),
               (.104, .145), (.10, .161), (.115, .169), (.113, .18),
               (.095, .177), (.09, .153), (.105, .128), (.137, .125),
               (.162, .148), (.17, .19), (.155, .243), (.118, .321),
               (.078, .42), (.044, .535), (.008, .611)]
    vertices = []
    for offset in [-.035, .035]:
        vertices.extend([(x + offset * length_scale, side * y * width_scale, z * height_scale)
                         for y, z in profile])
    n = len(profile)
    faces = [tuple(reversed(range(n))), tuple(range(n, 2*n))]
    faces += [(i, (i+1) % n, (i+1) % n+n, i+n) for i in range(n)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    finish(obj, name, wood)
    bevel = obj.modifiers.new('Soft carved edges', 'BEVEL')
    bevel.width = .005 * min(length_scale, width_scale, height_scale)
    bevel.segments = 3


def build(prior):
    # The world prior has its long dimension along Y; native desk long axis is X.
    width, length, height = prior['world_bbox_dimensions']
    ls, ws, hs = length / 1.5, width / .66, height / .73
    wood = material('A desk dark brown wood', (.075, .047, .030), .48)
    top = material('A desk satin tabletop', (.095, .066, .044), .4)
    box('Solid rectangular tabletop', (0, 0, height-.026*hs),
        (length, width, .052*hs), top, edge=.012)
    box('Long rear apron', (0, .25*ws, .665*hs), (1.30*ls, .035*ws, .075*hs), wood)
    box('Long front apron', (0, -.25*ws, .665*hs), (1.30*ls, .035*ws, .075*hs), wood)
    for index, x in enumerate([-.58*ls, .58*ls]):
        box(f'Trestle {index} bottom plinth', (x, 0, .033*hs), (.14*ls, .58*ws, .066*hs), wood, edge=.009)
        box(f'Trestle {index} upper saddle', (x, 0, .665*hs), (.14*ls, .56*ws, .055*hs), wood)
        box(f'Trestle {index} central spine', (x, 0, .36*hs), (.065*ls, .032*ws, .56*hs), wood, edge=.01)
        for side in [-1, 1]:
            scroll_panel(f'Trestle {index} scroll {side}', x, side, wood, ls, ws, hs)
    box('Low connecting stretcher', (0, 0, .205*hs), (1.16*ls, .045*ws, .06*hs), wood, edge=.008)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    author(args.run.resolve(), 'desk', 'furniture/table', build)
