"""Prepare and freeze measured standalone native-asset review, without room import."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import time


def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,d):p.write_text(json.dumps(d,indent=2,allow_nan=False)+'\n')


def prepare(root,blender,condition='B'):
    from PIL import Image,ImageDraw,ImageOps
    assert condition in ('A','B')
    generation=root/f'{condition}-generation-001';packet=root/'b-inputs-001/operator-chair'
    if condition=='B':
        batch=read(generation/'batch.json');asset=generation/'operator-chair'
        assert batch['status']=='completed' and len(batch['requests'])==1
        assert batch['requests'][0]['case']=='operator-chair' and batch['requests'][0]['seed']==42
        for name,row in read(asset/'artifacts.json').items():assert sha(asset/name)==row['sha256']
    else:
        asset=generation;receipt=read(asset/'generation-receipt.json')
        assert receipt['status']=='generated_pending_matched_native_review' and receipt['condition']=='A'
        for name,digest in receipt['files'].items():assert sha(asset/name)==digest
    with Image.open(packet/'rgb.png') as im:source=im.convert('RGB')
    with Image.open(packet/'mask.png') as im:mask=im.copy()
    assert source.size==mask.size==(1280,720) and mask.mode=='L'
    assert set(mask.getdata())<={0,255} and mask.getbbox()
    assert read(packet/'input-metadata.json')['frame']==225
    out=root/f'{condition}-native-001';out.mkdir(exist_ok=False)
    script=Path(__file__).with_name('cost_native_blender.py')
    shutil.copy2(script,out/'blender_snapshot.py');shutil.copy2(__file__,out/'controller_snapshot.py')
    def platform_path(p):
        return subprocess.check_output(['wslpath','-w',str(p.resolve())],text=True).strip() if str(blender).lower().endswith('.exe') else str(p.resolve())
    command=[str(blender),'--background','--python-exit-code','1','--python',platform_path(script),
             '--','--glb',platform_path(asset/'object.glb'),'--out',platform_path(out)]
    started=time.perf_counter();status='failed'
    try:
        with (out/'blender.log').open('w') as log:subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,check=True)
        report=read(out/'technical-checks.json')
        assert report['source_glb_sha256']==sha(asset/'object.glb')
        sheet=Image.new('RGB',(1536,816),'white');draw=ImageDraw.Draw(sheet)
        box=mask.getbbox();box=(max(0,box[0]-24),max(0,box[1]-24),min(1280,box[2]+24),min(720,box[3]+24))
        tint=Image.new('RGB',source.size,(240,100,20))
        overlay=Image.composite(Image.blend(source,tint,.45),source,mask)
        panels=[('Generation RGB: mask-derived crop',source.crop(box)),('Visible mask overlay: same crop',overlay.crop(box))]
        for entry in report['images']:
            assert sha(out/entry['file'])==entry['sha256']
            with Image.open(out/entry['file']) as image:panels.append((entry['view'],image.convert('RGB').copy()))
        for index,(label,image) in enumerate(panels):
            x=(index%4)*384;y=(index//4)*408
            draw.text((x+8,y+6),label,fill='black')
            sheet.paste(ImageOps.pad(image,(384,384),color='white'),(x,y+24))
        sheet.save(out/'native-contact.png')
        contact_hash=sha(out/'native-contact.png')
        prompt='''# Measured standalone B native-asset review

Use only the attached contact sheet and technical report below. No tool calls,
shell commands, parent-directory reads, subagents or additional API calls.
The first two panels show the generation RGB target crop and visible-mask overlay;
the remaining six panels are native GLB inspection views. Cropping is for review
only; the SAM input and evaluation references were not changed. Native axis labels
do not assert semantic front. Target: Office48 furniture/chair-operator, frame 225.

Review whether the generated asset plausibly matches the target operator chair
and whether a major visible defect prevents proceeding to fixed downstream
placement/evaluation. Do not score IoU, infer unseen views as ground truth, claim
watertightness/physical validity, or repair the asset. Preserve uncertainty and
technical open-edge findings. Output only the requested structured review.
This review does not retroactively turn the earlier ready=false dispatch into a
successful validation; that failed attempt and its token use remain recorded.

Technical report:
'''+json.dumps(report,indent=2)
        if condition=='A':
            prompt=prompt.replace('standalone B native-asset','standalone A native-asset')
            prompt=prompt.replace('This review does not retroactively turn the earlier ready=false dispatch into a\nsuccessful validation; that failed attempt and its token use remain recorded.',
               'Earlier authoring/tool failures and a rigid support-normalization continuation\nremain in the cost record. Do not relabel this as an unassisted first-pass success.')
        (out/'review-prompt.md').write_text(prompt+'\n')
        schema=dict(type='object',properties=dict(review_complete=dict(type='boolean'),
                    target_identity_matches=dict(type='boolean'),major_visible_defect=dict(type='boolean'),
                    observations=dict(type='array',items=dict(type='string')),
                    limitations=dict(type='array',items=dict(type='string'))),
                    required=['review_complete','target_identity_matches','major_visible_defect','observations','limitations'],additionalProperties=False)
        write(out/'review-schema.json',schema);status='completed'
    finally:
        write(out/'tool-receipt.json',dict(status=status,wall_seconds=time.perf_counter()-started,
              scope='Native Blender startup/import/check/render/reopen plus contact-sheet and review-input preparation; no LLM review or room import',
              source_glb_sha256=sha(asset/'object.glb'),command=command,
              source_rgb_sha256=sha(packet/'rgb.png'),source_mask_sha256=sha(packet/'mask.png'),
              contact_sheet_sha256=locals().get('contact_hash'),
              condition=condition,
              dispatch_gate_deviation=read(root/'B-dispatch-002/decision.json')['ready'] is not True if condition=='B' else None))
    print('NATIVE_REVIEW_INPUTS_READY',out)


def freeze(root,condition='B'):
    assert condition in ('A','B')
    native=root/f'{condition}-native-001';review=root/f'{condition}-review-001';target=root/f'{condition}-native-assets-freeze.json'
    if target.exists():raise FileExistsError('Native freeze already exists')
    technical=read(native/'technical-checks.json');receipt=read(review/'usage-receipt.json');decision=read(review/'decision.json')
    tool=read(native/'tool-receipt.json')
    assert technical['status']=='technical_checks_passed' and tool['status']=='completed'
    assert len(technical['images'])==6
    assert sha(native/'native-contact.png')==tool['contact_sheet_sha256']
    assert receipt['status']=='completed' and receipt['usage'] is not None
    for name,digest in receipt['artifacts'].items():assert sha(review/name)==digest
    assert sha(review/'prompt.md')==sha(native/'review-prompt.md')
    images=[receipt['command'][i+1] for i,v in enumerate(receipt['command'][:-1]) if v=='--image']
    assert len(images)==1 and Path(images[0]).resolve()==(native/'native-contact.png').resolve()
    assert decision['review_complete'] is True and decision['target_identity_matches'] is True
    assert decision['major_visible_defect'] is False, 'Review identified a defect; retain the result without quality-based regeneration'
    glb=root/'B-generation-001/operator-chair/object.glb' if condition=='B' else root/'A-generation-001/object.glb'
    assert sha(glb)==technical['source_glb_sha256']
    for entry in technical['images']:assert sha(native/entry['file'])==entry['sha256']
    assert sha(native/technical['blend']['file'])==technical['blend']['sha256']
    data=dict(status='frozen_for_matched_evaluation',condition=condition,case='operator-chair',seed=42 if condition=='B' else None,
              glb_sha256=sha(glb),native_checks_sha256=sha(native/'technical-checks.json'),
              contact_sheet_sha256=sha(native/'native-contact.png'),review_sha256=sha(review/'decision.json'),
              review_usage_sha256=sha(review/'usage-receipt.json'),
              limits='Native inspection freeze only; no room alignment/evaluation or complete A/B cost-win claim. Retain failed dispatch costs and unverified geometry.')
    if condition=='B':
        data.update(dispatch=read(root/'B-dispatch-002/decision.json'),
                    original_dispatch_gate_passed=read(root/'B-dispatch-002/decision.json')['ready'] is True,
                    dispatch_deviation_preserved=True)
    else:
        generation=root/'A-generation-001';receipt=read(generation/'generation-receipt.json')
        for name,digest in receipt['files'].items():assert sha(generation/name)==digest
        data.update(generation_receipt_sha256=sha(generation/'generation-receipt.json'),
                    original_native_blend_sha256=sha(generation/'asset.blend'),
                    external_recovery=receipt.get('external_recovery'),
                    authoring_deviations_preserved=True)
    with target.open('x') as stream:stream.write(json.dumps(data,indent=2)+'\n')
    print(condition+'_NATIVE_ASSET_FROZEN',target)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('stage',choices=['prepare','freeze'])
    p.add_argument('--root',type=Path,required=True);p.add_argument('--blender',type=Path)
    p.add_argument('--condition',choices=['A','B'],default='B')
    a=p.parse_args();root=a.root.resolve()
    if a.stage=='prepare':
        if a.blender is None:raise ValueError('--blender is required')
        prepare(root,a.blender,a.condition)
    else:freeze(root,a.condition)


if __name__=='__main__':main()
