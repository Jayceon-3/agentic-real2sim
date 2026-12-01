"""Rasterize source-only chandelier component annotations and refine a narrow edge band."""
from pathlib import Path
import cv2,numpy as np
from PIL import Image,ImageDraw,ImageOps
from lamp_annotations import LAMP,RINGS
from scipy.ndimage import median_filter
from build_source_masks import RUN,refine

def snap_stroke(image,points,radius,thickness,ridge=False,closed_ring=False):
    gray=cv2.cvtColor(image,cv2.COLOR_RGB2GRAY).astype(float)
    dense=[]
    centers=[]
    offsets=[]
    normals=[]
    for a,b in zip(points[:-1],points[1:]):
        a=np.array(a,float);b=np.array(b,float);tangent=b-a
        length=np.linalg.norm(tangent)
        if length==0:continue
        normal=np.array([-tangent[1],tangent[0]])/length
        for u in np.linspace(0,1,max(2,int(length*2)),endpoint=False):
            point=a+u*tangent;choices=[]
            for offset in range(-radius,radius+1):
                q=np.rint(point+normal*offset).astype(int)
                if 0<=q[0]<1280 and 0<=q[1]<720:
                    score=gray[q[1],q[0]]+3*abs(offset)
                    if ridge:
                        probe_a=np.rint(q+normal*4).astype(int);probe_b=np.rint(q-normal*4).astype(int)
                        if 0<=probe_a[0]<1280 and 0<=probe_a[1]<720 and 0<=probe_b[0]<1280 and 0<=probe_b[1]<720:
                            score=gray[q[1],q[0]]-.5*(gray[probe_a[1],probe_a[0]]+gray[probe_b[1],probe_b[0]])+.7*abs(offset)
                    choices.append((score,q))
            if choices:
                chosen=min(choices,key=lambda v:v[0])[1]
                centers.append(point);normals.append(normal);offsets.append(float((chosen-point)@normal))
    mask=np.zeros((720,1280),np.uint8)
    if centers:
        smooth=median_filter(np.array(offsets),size=11,mode='nearest')
        dense=np.rint(np.array(centers)+np.array(normals)*smooth[:,None]).astype(np.int32)
        if closed_ring:
            ellipse=cv2.fitEllipse(dense.astype(np.float32).reshape(-1,1,2))
            cv2.ellipse(mask,ellipse,255,thickness)
        else:
            cv2.polylines(mask,[dense],False,255,thickness)
    return mask

def fit_wire(image,start,end):
    gray=cv2.cvtColor(image,cv2.COLOR_RGB2GRAY).astype(float)
    start=np.array(start,float);end=np.array(end,float);delta=end-start
    normal=np.array([-delta[1],delta[0]])/np.linalg.norm(delta)
    best=None
    for offset in range(-10,11):
        values=[]
        for t in np.linspace(.18,.85,70):
            q=np.rint(start+t*delta+normal*offset*t).astype(int)
            a=np.rint(q+normal*4).astype(int);b=np.rint(q-normal*4).astype(int)
            if all(0<=v[0]<1280 and 0<=v[1]<720 for v in [q,a,b]):
                values.append(gray[q[1],q[0]]-.5*(gray[a[1],a[0]]+gray[b[1],b[0]]))
        score=np.mean(values)+.2*abs(offset) if values else 1e10
        if best is None or score<best[0]:best=(score,offset)
    adjusted=np.rint(end+normal*best[1]).astype(int)
    mask=np.zeros((720,1280),np.uint8)
    cv2.line(mask,tuple(np.rint(start).astype(int)),tuple(adjusted),255,1)
    return mask

folder=RUN/'cases/chandelier';(folder/'masks').mkdir(exist_ok=True);(folder/'review').mkdir(exist_ok=True)
panels=[]
for f,record in LAMP.items():
    image=np.array(Image.open(folder/'images'/f'frame-{f:06d}.png').convert('RGB'))
    mask=np.zeros((720,1280),np.uint8)
    cx,cy,ax,ay,angle=record['ring']
    # The final physical ring uses the source-traced curve, not an ideal ellipse.
    if record['chain']:cv2.polylines(mask,[np.array(record['chain'],np.int32)],False,255,2)
    if record['canopy']:
        x,y,a,b=record['canopy'];cv2.ellipse(mask,(x,y),(a,b),0,0,360,255,-1)
    cv2.circle(mask,record['stem'],5,255,-1)
    for end in record['ends']:cv2.line(mask,record['stem'],end,255,2)
    for x,y in record['bulbs']:
        cv2.ellipse(mask,(x,y),(4,10),0,0,360,255,-1)
        cv2.ellipse(mask,(x,y+15),(9,4),0,0,360,255,-1)
        cv2.ellipse(mask,(x,y+10),(5,5),0,0,360,255,-1)
    mask=refine(image,mask,np.zeros_like(mask))
    # Preserve thin paths that graph-cut alone drops; snap only to nearby source pixels.
    mask|=snap_stroke(image,RINGS[f],6,2,closed_ring=True)
    if record['chain']:mask|=snap_stroke(image,record['chain'],2,1)
    for end in record['ends']:mask|=fit_wire(image,record['stem'],end)
    Image.fromarray(mask).save(folder/'masks'/f'frame-{f:06d}.png')
    overlay=image.astype(float);overlay[mask>0]=overlay[mask>0]*.5+np.array([30,255,100])*.5
    ys,xs=np.where(mask>0);box=(max(0,int(xs.min())-20),max(0,int(ys.min())-10),min(1280,int(xs.max())+20),min(720,int(ys.max())+20))
    panel=Image.new('RGB',(960,440),(25,28,32));d=ImageDraw.Draw(panel)
    for i,im in enumerate([Image.fromarray(image),Image.fromarray(overlay.astype('uint8')),Image.fromarray(mask).convert('RGB')]):
        thumb=ImageOps.contain(im.crop(box),(310,400));panel.paste(thumb,(320*i+5,30))
    d.text((8,8),f'Chandelier source {f}: source / annotation / binary; no synthetic projection or model output',fill='white')
    panel.save(folder/'review'/f'frame-{f:06d}.jpg',quality=95);panels.append(panel)
    print(f,int((mask>0).sum()))
sheet=Image.new('RGB',(960,440*len(panels)),(25,28,32))
for i,p in enumerate(panels):sheet.paste(p,(0,i*440))
sheet.save(folder/'review/contact.jpg',quality=95)
