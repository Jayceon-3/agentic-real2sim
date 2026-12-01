"""Fresh source-frame ring chandelier with canopy, links, stays and candle lights."""
import argparse
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from author_asset_common import author, bpy, cylinder, ellipsoid, material, torus


def build(prior):
    sx, sy, height = prior['world_bbox_dimensions']
    diameter = (sx+sy)/2
    radius = diameter/2 - .005
    metal = material('A chandelier dark bronze', (.035, .026, .018), .36, .65)
    ivory = material('A chandelier warm candle glass', (.95, .73, .39), .25)
    bsdf = ivory.node_tree.nodes.get('Principled BSDF')
    bsdf.inputs['Emission Color'].default_value = (1.0, .57, .19, 1)
    bsdf.inputs['Emission Strength'].default_value = 2.5
    ring_z = .012
    joint_z = height*.455
    torus('Thin circular lower frame', (0,0,ring_z), radius, .009, metal)
    # Nine distinct bright tips are visible; one additional rear station is a
    # declared symmetric completion where flame glare/occlusion is ambiguous.
    for index in range(10):
        angle = 2*math.pi*index/10
        x, y = radius*math.cos(angle), radius*math.sin(angle)
        cylinder(f'Candle foot {index}', (x,y,ring_z-.004), (x,y,ring_z+.032), .015, metal)
        cylinder(f'Candle saucer {index}', (x,y,ring_z+.022), (x,y,ring_z+.029), .032, metal)
        cylinder(f'Candle socket {index}', (x,y,ring_z+.029), (x,y,ring_z+.060), .016, metal, radius2=.013)
        cylinder(f'Candle sleeve {index}', (x,y,ring_z+.056), (x,y,ring_z+.105), .011, ivory)
        ellipsoid(f'Candle flame {index}', (x,y,ring_z+.131), (.026,.026,.063), ivory)
    for index in range(3):
        angle = 2*math.pi*index/3 + math.pi/6
        cylinder(f'Slender suspension stay {index}',
                 (radius*math.cos(angle),radius*math.sin(angle),ring_z),
                 (0,0,joint_z), .0045, metal, vertices=16)
    torus('Lower chain connection eye', (0,0,joint_z+.014), .017, .004, metal,
          rotation=(math.pi/2,0,0))
    # Interleaved narrow links are authored geometry, not a texture or copied mesh.
    canopy_bottom = height-.045
    link_start = joint_z+.028
    count = max(8, int((canopy_bottom-link_start)/.026))
    step = (canopy_bottom-link_start)/max(1,count-1)
    for index in range(count):
        rotation = (math.pi/2,0,0) if index % 2 == 0 else (0,math.pi/2,0)
        link = torus(f'Chain link {index:02d}', (0,0,link_start+index*step), .0105, .0025, metal, rotation)
        # Local Y is vertical for the first orientation; local X for the second.
        link.scale = (1,1.55,1) if index % 2 == 0 else (1.55,1,1)
    cylinder('Top mounting collar', (0,0,height-.055), (0,0,height-.025), .016, metal)
    cylinder('Ceiling canopy', (0,0,height-.028), (0,0,height), .045, metal, radius2=.040)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    author(args.run.resolve(), 'chandelier', 'lighting/chandelier', build)
