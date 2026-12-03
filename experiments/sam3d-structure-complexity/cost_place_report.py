"""Summarize paired alignment-only evidence, retain source snapshots and freeze scenes."""
import argparse
import csv
from pathlib import Path
import shutil

import numpy as np
from PIL import Image,ImageDraw,ImageOps
from scipy.ndimage import binary_erosion

from cost_place import ROOT,CASE,read,write,sha,relative,validate
from post_report import scorer


def binary(path):
    with Image.open(path) as image:
        assert image.mode=='L' and image.size==(1280,720)
        a=np.array(image)
    assert np.isin(a,[0,255]).all()
    return a>127


def report(out):
    completion=read(out/'completion.json');assert completion['status']=='imported_and_aligned'
    if (out/'frozen-alignment-scenes.json').exists():raise FileExistsError('Alignment already frozen')
    metrics=scorer();all_rows=[];images={};summaries={}
    snapshots=out/'source-snapshots';snapshots.mkdir()
    for c in 'AB':
        run=out/c;config,freeze,_,lock=validate(run);case=lock['cases'][0]
        scene=run/'scenes'/CASE/'scene.blend';assert sha(scene)==completion['scenes'][c]['sha256']
        receipt=read(run/'review'/CASE/'render.json');assert receipt['status']=='completed' and receipt['role']=='alignment'
        assert receipt['scene_sha256']==sha(scene) and [v['frame'] for v in receipt['views']]==[30,270]
        assert receipt['engine']=='CYCLES' and receipt['device']=='CUDA' and receipt['samples']==32
        for name,digest in config['inputs'].items():
            if Path(name).suffix in ['.py','.cpp']:
                dest=snapshots/name
                if not dest.exists():dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/name,dest)
                assert sha(dest)==digest
        for view,rendered in zip(case['views'],receipt['views']):
            folder=run/'review'/CASE
            for name in ['rgb','mask']:assert sha(folder/rendered[name])==rendered[name+'_sha256']
            truth=binary(freeze/view['mask']);prediction=binary(folder/rendered['mask'])
            valid=~binary(freeze/view['ignore']) if view.get('ignore') else np.ones_like(truth)
            values,_,_=metrics.measure(truth,prediction,valid,metrics.band_width((1280,720)))
            all_rows.append(dict(condition=c,frame=view['frame'],role='alignment',**{k:values[k] for k in ['mask_iou','boundary_iou','precision','recall']}))
            with Image.open(freeze/view['image']) as im:source=im.convert('RGB').copy()
            overlay=np.array(source).astype(float);visible=prediction&valid
            overlay[visible]=overlay[visible]*.5+np.array([255,90,30])*.5
            boundary=(truth^binary_erosion(truth))&valid;overlay[boundary]=[20,255,100]
            overlay[~valid]=overlay[~valid]*.5+np.array([150,70,200])*.5
            overlay=Image.fromarray(overlay.astype('uint8'));overlay.save(folder/f'source-{view["frame"]:06d}-overlay.png')
            with Image.open(folder/rendered['rgb']) as im:rgb=im.convert('RGB').copy()
            images[c,view['frame']]=dict(source=source,rgb=rgb,overlay=overlay,bbox=Image.fromarray((truth*255).astype('uint8')).getbbox())
        own=[r for r in all_rows if r['condition']==c]
        summaries[c]=dict(alignment_metrics={k:sum(r[k] for r in own)/2 if all(r[k] is not None for r in own) else None for k in ['mask_iou','boundary_iou','precision','recall']},
                          placement=read(run/'placements'/f'{CASE}.json'),
                          integrity=read(run/'scenes'/CASE/'integrity.json'),
                          static_check=read(run/'scenes'/CASE/'target-placement.json'),
                          optimization=read(run/'optimization'/f'{CASE}.json'))
    sheet=Image.new('RGB',(1920,492),'white');draw=ImageDraw.Draw(sheet)
    focus=Image.new('RGB',(1536,768),'white');fd=ImageDraw.Draw(focus)
    for row,frame in enumerate([30,270]):
        a=images['A',frame];b=images['B',frame]
        for col,(title,im) in enumerate([('Source',a['source']),('A procedural',a['rgb']),('B SAM seed 42',b['rgb']),('A mask overlay',a['overlay']),('B mask overlay',b['overlay'])]):
            sheet.paste(im.resize((384,216)),(col*384,row*246+30));draw.text((col*384+5,row*246+8),f'{frame}: {title}',fill='black')
        x0,y0,x1,y1=a['bbox'];crop=(max(0,x0-32),max(0,y0-32),min(1280,x1+32),min(720,y1+32))
        for col,(title,im) in enumerate([('Source crop',a['source']),('A overlay',a['overlay']),('B overlay',b['overlay'])]):
            focus.paste(ImageOps.pad(im.crop(crop),(512,354),color='white'),(col*512,row*384+30));fd.text((col*512+8,row*384+8),f'{frame}: {title}',fill='black')
    sheet.save(out/'alignment-contact.png');focus.save(out/'alignment-focus.png')
    with (out/'alignment-metrics.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(all_rows[0]));writer.writeheader();writer.writerows(all_rows)
    write(out/'summary.json',dict(status='alignment_completed',case=CASE,alignment_frames=[30,270],conditions=summaries,
          evaluation_performed=False,limits='Optimized development views only. These IoUs are not final evaluation or evidence of a quality-qualified cost win.'))
    evidence={}
    for c in 'AB':
        run=out/c
        for p in [run/'run.json',run/'placements'/f'{CASE}.json',run/'scenes'/CASE/'scene.blend',run/'scenes'/CASE/'integrity.json',run/'review'/CASE/'render.json']:
            evidence[str(p.relative_to(out))]=sha(p)
    write(out/'frozen-alignment-scenes.json',dict(status='frozen_before_evaluation',files=evidence,
          alignment_frames=[30,270],evaluation_performed=False,scene_paths=completion['scenes'],
          review='Root agent inspected native-facing evidence before optimization and actual alignment contact/focus images before delivery; see OPERATION_LOG.md.'))
    print('PAIRED_ALIGNMENT_REPORT_CREATED',out)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--run',type=Path,required=True)
    report(p.parse_args().run.resolve())
