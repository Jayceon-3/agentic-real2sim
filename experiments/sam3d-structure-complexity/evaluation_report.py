"""Create full-frame/focus A/B evidence and scientific plots from fixed-view scores."""
import argparse
import os
from pathlib import Path
import shutil

import numpy as np
from PIL import Image, ImageDraw, ImageOps
from scipy.ndimage import binary_erosion

from evaluate import validate_evaluation
from post_common import CASES, digest, event, read, write
from post_report import binary


def colored_overlay(source, truth, prediction, valid):
    values=np.asarray(source).astype(float)
    visible=prediction & valid
    values[visible]=values[visible]*.5+np.array([255,90,30])*.5
    edge=(truth ^ binary_erosion(truth)) & valid
    values[edge]=[20,255,100]
    values[~valid]=values[~valid]*.5+np.array([150,70,200])*.5
    return Image.fromarray(values.astype('uint8'))


def review_images(out,contract,freeze):
    for case in contract['cases']:
        destination=out/'review'/case['id']
        destination.mkdir(exist_ok=False)
        sheet=Image.new('RGB',(2400,900),'white')
        focus=Image.new('RGB',(1536,1050),'white')
        draw,focus_draw=ImageDraw.Draw(sheet),ImageDraw.Draw(focus)
        for index,view in enumerate(case['views']):
            frame=view['frame']
            with Image.open(freeze/view['image']) as image:source=image.convert('RGB').copy()
            truth=binary(freeze/view['mask'])
            valid=~binary(freeze/view['ignore']) if view.get('ignore') else np.ones_like(truth)
            renders,predictions,overlays={},{},{}
            for condition in ('A','B'):
                folder=out/'renders'/condition/case['id']
                with Image.open(folder/f'source-{frame:06d}-rgb.png') as image:
                    renders[condition]=image.convert('RGB').copy()
                predictions[condition]=binary(folder/f'source-{frame:06d}-mask.png')
                overlays[condition]=colored_overlay(source,truth,predictions[condition],valid)
                overlays[condition].save(destination/f'{condition}-source-{frame:06d}-overlay.png')
            panels=[('Source',source),('A procedural',renders['A']),('B SAM seed 42',renders['B']),
                    ('A overlay: predicted orange / source edge green',overlays['A']),
                    ('B overlay: predicted orange / source edge green',overlays['B'])]
            for col,(label,image) in enumerate(panels):
                x,y=col*480,index*300
                sheet.paste(image.resize((480,270)),(x,y+30))
                draw.text((x+6,y+8),f'{case["id"]} frame {frame}: {label}',fill='black')
            active=(truth|predictions['A']|predictions['B']) & valid
            ys,xs=np.where(active)
            crop=(max(0,int(xs.min())-40),max(0,int(ys.min())-40),
                  min(1280,int(xs.max())+41),min(720,int(ys.max())+41))
            for col,(label,image) in enumerate([('Source target region',source),('A overlay',overlays['A']),('B overlay',overlays['B'])]):
                x,y=col*512,index*350
                focus.paste(ImageOps.pad(image.crop(crop),(512,320),color=(235,235,235)),(x,y+30))
                focus_draw.text((x+8,y+8),f'Frame {frame}: {label}',fill='black')
        sheet.save(destination/'contact.jpg',quality=94)
        focus.save(destination/'focus.jpg',quality=94)


def plot(out,scores):
    os.environ.setdefault('MPLCONFIGDIR','/tmp/sam3d-structure-evaluation-mpl')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    destination=out/'figures'
    destination.mkdir(exist_ok=False)
    fig,axes=plt.subplots(1,2,figsize=(10,4),layout='constrained',sharey=True)
    positions=np.arange(3)
    labels=['Desk','Operator chair','Chandelier']
    for axis,metric,title in zip(axes,['mask_iou','boundary_iou'],['Visible Mask IoU','Boundary IoU (7-pixel band)']):
        for shift,condition,color in [(-.18,'A','#3973ac'),(.18,'B','#df842f')]:
            values=[row[condition+'_'+metric] for row in scores['comparison']]
            bars=axis.bar(positions+shift,values,width=.34,label='A procedural' if condition=='A' else 'B SAM 3D, seed 42',color=color)
            axis.bar_label(bars,fmt='%.3f',fontsize=8,padding=3)
        axis.set_xticks(positions,labels)
        axis.set_ylim(0,1)
        axis.set_title(title,fontsize=11)
        axis.grid(axis='y',alpha=.2)
        axis.set_axisbelow(True)
    axes[0].set_ylabel('Three fixed evaluation views: equal-weight mean')
    axes[1].legend(loc='upper right',fontsize=8)
    fig.suptitle('Office48: frozen A/B evaluation (one asset per condition and object)',fontsize=12)
    for extension in ['png','svg','pdf']:
        fig.savefig(destination/f'comparison.{extension}',dpi=180)
    plt.close(fig)


def generate(out):
    contract,freeze,lock,_=validate_evaluation(out)
    scores=read(out/'metrics/scores.json')
    if scores['status']!='completed' or scores['input_contract_sha256']!=digest(out/'evaluation-inputs-freeze.json'):
        raise ValueError('Scores do not match the frozen evaluation')
    review_images(out,contract,freeze)
    plot(out,scores)
    diagnostics=[]
    for identity in CASES:
        views=[row for row in scores['per_view'] if row['case']==identity]
        deltas=[]
        for frame in [v['frame'] for c in contract['cases'] if c['id']==identity for v in c['views']]:
            a=next(r for r in views if r['condition']=='A' and r['frame']==frame)
            b=next(r for r in views if r['condition']=='B' and r['frame']==frame)
            deltas.append(dict(frame=frame,mask_iou_B_minus_A=b['mask_iou']-a['mask_iou'],
                               boundary_iou_B_minus_A=b['boundary_iou']-a['boundary_iou']))
        diagnostics.append(dict(case=identity,paired_views=deltas,
                                B_mask_iou_higher_views=sum(v['mask_iou_B_minus_A']>0 for v in deltas),
                                A_mask_iou_higher_views=sum(v['mask_iou_B_minus_A']<0 for v in deltas),
                                reference_boundary_fraction_of_valid_target=[dict(frame=r['frame'],condition=r['condition'],
                                    fraction=r['boundary_reference_pixels']/r['gt_visible_pixels']) for r in views],
                                scope='View counts describe repeated cameras of one object, not independent experimental replicates.'))
    write(out/'metrics/diagnostics.json',diagnostics)
    event(out,'comparison_visualizations_created',objects=list(CASES),view_pairs=9)
    print('EVALUATION_FIGURES_CREATED')


def quality_gate(out):
    """Apply the existing study's +/-0.02 engineering gate; never tune its margin."""
    contract,_,_,_=validate_evaluation(out)
    scores=read(out/'metrics/scores.json')
    # Preserve the already-written protocol before the result documentation update.
    protocol=Path(__file__).resolve().parent/'README.md'
    snapshot=out/'source/study-protocol-before-results.md'
    if snapshot.exists():
        raise FileExistsError('Quality-gate policy snapshot already exists')
    shutil.copy2(protocol,snapshot)
    rows=[]
    for comparison in scores['comparison']:
        static={c:read(Path(__file__).resolve().parents[2]/entry['run']/'scenes'/comparison['case']/'target-placement.json')['summary']['counts']
                for c,entry in contract['candidates'].items()}
        margin=.02
        mask_pass=comparison['B_mask_iou']>=comparison['A_mask_iou']-margin
        boundary_pass=comparison['B_boundary_iou']>=comparison['A_boundary_iou']-margin
        static_pass=all(counts['error']==0 and counts['warning']==0 for counts in static.values())
        rows.append(dict(case=comparison['case'],mask_margin_pass=mask_pass,boundary_margin_pass=boundary_pass,
                         static_no_errors_or_warnings=static_pass,static_counts=static,
                         quality_eligible=mask_pass and boundary_pass and static_pass,
                         full_cost_ratio=None,quality_qualified_cost_win=None,
                         cost_status='Full matched workflow cost is unmeasured; do not infer a speed win.'))
    write(out/'metrics/quality-eligibility.json',dict(policy_source='Existing structural-complexity study README Section 5; margins predate evaluation.',
         policy_snapshot_sha256=digest(snapshot),margin=.02,
         implementation_scope='Engineering gate applied after scoring under the existing written rule; not a post-result margin change or statistical test.',
         attempted_pairs=3,quality_eligible_pairs=sum(r['quality_eligible'] for r in rows),pairs=rows,
         limits='Unverified facing/volume checks remain visible and are not physical acceptance. Missing complete costs prevent a qualified-cost-win count.'))
    event(out,'existing_quality_gate_applied',margin=.02,eligible=sum(r['quality_eligible'] for r in rows),attempted=3)
    print('QUALITY_GATE_APPLIED',sum(r['quality_eligible'] for r in rows),'of 3')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',type=Path,required=True)
    p.add_argument('--quality-gate-only',action='store_true')
    a=p.parse_args()
    if a.quality_gate_only:
        quality_gate(a.run.resolve())
    else:
        generate(a.run.resolve())
