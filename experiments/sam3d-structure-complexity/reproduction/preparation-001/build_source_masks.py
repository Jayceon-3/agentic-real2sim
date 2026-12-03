"""Rasterize source annotation polygons and locally refine soft silhouette edges."""
from pathlib import Path
import json
import cv2
import numpy as np
from PIL import Image,ImageDraw,ImageOps
from annotations import OPERATOR

RUN=Path(__file__).resolve().parents[1]


def raster(polygons):
    mask=np.zeros((720,1280),np.uint8)
    for polygon in polygons:cv2.fillPoly(mask,[np.array(polygon,np.int32)],255)
    return mask


def refine(image,mask,ignore):
    # A two-pixel source-color edge adjustment cannot invent hidden geometry.
    kernel=np.ones((3,3),np.uint8)
    sure=cv2.erode(mask,kernel,iterations=2)>0
    possible=cv2.dilate(mask,kernel,iterations=2)>0
    labels=np.zeros(mask.shape,np.uint8)
    labels[possible]=cv2.GC_PR_BGD
    labels[mask>0]=cv2.GC_PR_FGD
    labels[sure]=cv2.GC_FGD
    labels[ignore>0]=cv2.GC_BGD
    if sure.any():
        bg=np.zeros((1,65),np.float64);fg=bg.copy()
        cv2.setRNGSeed(442)
        cv2.grabCut(image,labels,None,bg,fg,3,cv2.GC_INIT_WITH_MASK)
        return np.where((labels==cv2.GC_FGD)|(labels==cv2.GC_PR_FGD),255,0).astype(np.uint8)
    return mask


def build(name,annotations):
    folder=RUN/'cases'/name
    (folder/'masks').mkdir(exist_ok=True)
    overlays=[]
    for frame,record in annotations.items():
        image=np.array(Image.open(folder/'images'/f'frame-{frame:06d}.png').convert('RGB'))
        mask=raster(record['polygons']);ignore=raster(record.get('ignore',[]))
        mask=refine(image,mask,ignore)
        if name=='operator-chair' and len(record['polygons'])>1:
            base=raster(record['polygons'][1:])>0
            # Source-pixel dark-body filter opens visible floor gaps between spokes.
            mask[base & (image.max(axis=2)>65)]=0
        if name=='desk':
            legs=raster(record['polygons'][1:])>0
            mask[legs & (image.max(axis=2)>105)]=0
            # Reuse existing source annotations only to exclude foreground chair pixels.
            old=RUN.parents[1]/'office48-sam3d-ab/frozen-v1'
            lock=json.loads((old/'lock.json').read_text())
            chair=next(o for o in lock['objects'] if o['id']=='chair')
            match=next((v for v in chair['views'] if v['frame']==frame),None)
            if match is not None:
                foreground=np.array(Image.open(old/match['mask']))>0
                mask[foreground]=0
        if name=='operator-chair':
            desk=RUN/'cases/desk/masks'/f'frame-{frame:06d}.png'
            if desk.exists():mask[np.array(Image.open(desk))>0]=0
        if record.get('subtract'):
            mask[raster(record['subtract'])>0]=0
        mask_path=folder/'masks'/f'frame-{frame:06d}.png';Image.fromarray(mask).save(mask_path)
        if ignore.any():Image.fromarray(ignore).save(folder/'masks'/f'frame-{frame:06d}-ignore.png')
        overlay=image.astype(float);overlay[mask>0]=overlay[mask>0]*.5+np.array([30,255,100])*.5
        overlay[ignore>0]=overlay[ignore>0]*.5+np.array([255,150,0])*.5
        ys,xs=np.where(mask>0);box=(max(0,int(xs.min())-30),max(0,int(ys.min())-30),min(1280,int(xs.max())+30),min(720,int(ys.max())+30))
        panel=Image.new('RGB',(960,420),(25,28,32));d=ImageDraw.Draw(panel)
        for i,im in enumerate([Image.fromarray(image),Image.fromarray(overlay.astype('uint8')),Image.fromarray(mask).convert('RGB')]):
            thumb=ImageOps.contain(im.crop(box),(310,380));panel.paste(thumb,(320*i+5,30))
        d.text((8,8),f'{name} / source {frame} / source, visible mask, binary / green target, orange ignored ambiguity',fill='white')
        (folder/'review').mkdir(exist_ok=True);panel.save(folder/'review'/f'frame-{frame:06d}.jpg',quality=95)
        overlays.append(panel)
        print(name,frame,int((mask>0).sum()))
    sheet=Image.new('RGB',(960,420*len(overlays)),(25,28,32))
    for i,p in enumerate(overlays):sheet.paste(p,(0,i*420))
    sheet.save(folder/'review/contact.jpg',quality=94)


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--object',choices=['desk','operator-chair'],default='operator-chair');args=parser.parse_args()
    from desk_annotations import DESK
    build(args.object,DESK if args.object=='desk' else OPERATOR)
