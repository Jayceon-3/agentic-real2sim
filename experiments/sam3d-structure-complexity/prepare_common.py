"""Audit and freeze shared pre-authoring inputs; never create A or B assets."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import re
from pathlib import Path
import shutil

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
ROLES = {'generation': 1, 'alignment': 2, 'evaluation': 3}


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False)+'\n',encoding='utf-8')


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def source(root, path):
    value = (root / path).resolve()
    value.relative_to(root.resolve())
    return value


def audit(root, manifest, selected):
    data = read(manifest)
    cases = []
    if not selected:
        raise ValueError('Select at least one case')
    if any(not re.fullmatch(r'[a-z0-9][a-z0-9-]*',identity) for identity in selected):
        raise ValueError('Case IDs must be safe lowercase identifiers')
    if len(selected) != len(set(selected)):
        raise ValueError('Duplicate case ID')
    for identity in selected:
        matches = [c for c in data['cases'] if c['id']==identity]
        if len(matches)!=1:
            raise ValueError('Unknown or duplicated case: '+identity)
        case=matches[0]
        if case.get('status')!='ready_for_shared_freeze':
            raise ValueError('Case is not ready: '+identity)
        if case.get('identity_reviewed') is not True or not case.get('identity_review','').strip():
            raise ValueError('Source identity must be reviewed')
        if Counter(v['role'] for v in case['views']) != ROLES:
            raise ValueError('Expected one generation, two alignment and three evaluation views')
        frames = [v['frame'] for v in case['views']]
        if len(set(frames))!=6 or any(type(f) is not int or not 0<=f<case['frame_count'] for f in frames):
            raise ValueError('Frame IDs must be disjoint native source indices')
        for field in ['video','camera','template','source_scene']:
            path=source(root,case[field]['path'])
            if sha(path)!=case[field]['sha256']:
                raise ValueError('Source resource changed: '+field)
        template=read(source(root,case['template_report']))
        if (template['status']!='passed' or template['target_id']!=case['target_id']
                or template['template_sha256']!=case['template']['sha256']
                or template['remaining_target_meshes']!=0
                or template['camera_check']['frames_checked']!=case['frame_count']):
            raise ValueError('Invalid target-removed common scene')
        for view in case['views']:
            if view['reviewed'] is not True:
                raise ValueError('Unreviewed visible mask')
            image=source(root,view['image']);mask=source(root,view['mask'])
            if sha(image)!=view['image_sha256'] or sha(mask)!=view['mask_sha256']:
                raise ValueError('Image or mask changed')
            with Image.open(image) as im:
                if im.mode!='RGB' or list(im.size)!=case['image_size']:
                    raise ValueError('Source RGB dimensions differ')
            with Image.open(mask) as im:
                values=np.array(im)
                if im.mode!='L' or list(im.size)!=case['image_size'] or not np.isin(values,[0,255]).all() or not (values>0).any():
                    raise ValueError('Mask must be nonempty native binary L PNG')
            if view.get('ignore'):
                ignore=source(root,view['ignore'])
                if sha(ignore)!=view['ignore_sha256']:
                    raise ValueError('Ignore annotation changed')
                with Image.open(ignore) as im:
                    iv=np.array(im)
                    if im.mode!='L' or list(im.size)!=case['image_size'] or not np.isin(iv,[0,255]).all():
                        raise ValueError('Ignore mask must be native binary L PNG')
                if not ((values>0)&(iv==0)).any():
                    raise ValueError('Ignore mask removes all visible target pixels')
        cases.append(case)
    return data,cases


def freeze(root,manifest,selected,out):
    if out.exists():
        raise FileExistsError('Preserve previous evidence; choose a new output directory')
    data,cases=audit(root,manifest,selected)
    out.mkdir(parents=True)
    files={};frozen=[]
    def copy(path,relative):
        original=source(root,path);target=out/relative;target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(original,target);files[relative]=sha(target)
        if files[relative]!=sha(original):raise ValueError('Copy identity differs')
        return relative
    for case in cases:
        record={key:case[key] for key in ['id','target_id','identity_review','frame_count','image_size','candidate_group','group_status','complexity_review','support_policy','limitations']}
        record['resources']={}
        for field in ['video','camera','template','source_scene']:
            record['resources'][field]=case[field]
        # Source videos stay shared; template/cache are standalone frozen branch inputs.
        record['camera']=copy(case['camera']['path'],f"{case['id']}/camera.npz")
        record['template']=copy(case['template']['path'],f"{case['id']}/common-room.blend")
        if case.get('review_report'):
            record['review_report']=copy(case['review_report'],f"{case['id']}/source-review.json")
        record['shared_priors']=case.get('shared_priors')
        record['evaluation_view_span_degrees']=case.get('evaluation_view_span_degrees')
        record['template_report']=copy(case['template_report'],f"{case['id']}/template-report.json")
        record['views']=[]
        for index,view in enumerate(case['views']):
            v=dict(frame=view['frame'],role=view['role'],reviewed=True)
            for field in ['image','mask']:
                v[field]=copy(view[field],f"{case['id']}/inputs/{index:02d}-{field}.png")
            if view.get('ignore'):
                v['ignore']=copy(view['ignore'],f"{case['id']}/inputs/{index:02d}-ignore.png")
                v['ignore_reason']=view['ignore_reason']
            record['views'].append(v)
        frozen.append(record)
    copy(str(manifest.relative_to(root)),'source-manifest.json')
    write(out/'lock.json',dict(schema_version=1,status='frozen',phase='shared_pre_asset_inputs',
          frozen_at=datetime.now(timezone.utc).isoformat(),files=files,cases=frozen,
          pending_cases=[dict(id=c['id'],status=c['status'],reason=c.get('pending_reason')) for c in data['cases'] if c['id'] not in selected],
          fork='A procedural target authoring or B SAM 3D generation; neither has been run',
          measurement_limits='Source annotations/identity review are not model accuracy; structural grouping is separately reported.'))
    print('SHARED_INPUTS_FROZEN',out,len(cases))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage',choices=['audit','freeze'])
    p.add_argument('--root',type=Path,default=ROOT)
    p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--cases',nargs='+',required=True)
    p.add_argument('--out',type=Path)
    a=p.parse_args();a.root=a.root.resolve();a.manifest=a.manifest.resolve()
    if a.stage=='audit':
        _,cases=audit(a.root,a.manifest,a.cases);print('SHARED_INPUTS_VALID',len(cases))
    else:
        if a.out is None:p.error('freeze requires --out')
        freeze(a.root,a.manifest,a.cases,a.out.resolve())


if __name__=='__main__':main()
