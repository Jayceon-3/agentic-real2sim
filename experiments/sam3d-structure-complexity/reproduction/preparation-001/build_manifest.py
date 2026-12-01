"""Record source-only review, study enrollment limits and shared-input identities."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib,json
import numpy as np
from PIL import Image

RUN=Path(__file__).resolve().parents[1];ROOT=RUN.parents[2]
def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,v):p.write_text(json.dumps(v,indent=2)+'\n')
def resource(p):return dict(path=p.relative_to(ROOT).as_posix(),sha256=sha(p))
video=ROOT/'data/local/office48/source.mp4'
camera=ROOT/'outputs/office48-baseline-001/inputs/camera-v001/camera.npz'
original=ROOT/'outputs/office48-baseline-001/blender/furnished-v006/room.blend'
selection=read(RUN/'source/frame-selection.json')['frames']
settings={
'desk':dict(target='furniture/desk',candidate_group='unassigned_borderline',group_status='not_enrolled_binary_H1',
 identity='The dark trestle desk in Office48, excluding all loose tabletop objects, guest/operator chairs and the separate floor cabinet.',
 scores=[1,1,1],rationale='Mostly planar top but clearly curved cutout trestles plus assembly and openings; score 3 is borderline under the frozen draft rubric. Do not call it low to fill a quota.',
 support=dict(kind='floor_or_rug_contact',whole_object_only=True),
 limits=['Ornamental trestle cutouts make the original low-complexity proposal borderline.','Several views are clipped by the image border; guest chairs obscure the underside.','Source-only desk masks exclude props and reuse reviewed foreground-chair source masks where available; no projected baseline mask is used.']),
'operator-chair':dict(target='furniture/chair-operator',candidate_group='high',group_status='source_review_high_with_occlusion_limit',
 identity='The dark swivel/operator chair behind the desk, distinct from both light upholstered guest chairs.',
 scores=[1,2,1],rationale='Curved back, central seat/base connection and branching caster structure visible below the desk; the complete base is not observed in every frame. Structural label has moderate confidence.',
 support=dict(kind='floor_or_rug_contact',front_direction=[1,0,0],whole_object_only=True),
 limits=['Desk hides substantial seat/base structure; early views mainly constrain the back silhouette.','Two early views exclude an explicitly source-ambiguous bottom region using frozen ignore masks, identically for A/B.','Source blur, shadows and dark overlapping parts create annotation uncertainty; source annotations are not a measured physical silhouette.']),
'chandelier':dict(target='lighting/chandelier',candidate_group='high',group_status='source_review_high',
 identity='The suspended ring chandelier above the desk, including visible ceiling mount/chain, suspension rods, ring, holders and emitting bulb cores; excluding beams and glow halo.',
 scores=[1,2,2],rationale='Ring curvature plus multiple connected holders/emitters and slender suspended structures; unlike furniture it is ceiling supported.',
 support=dict(kind='fixed_ceiling_attachment',floor_snap_allowed=False,front_direction=None,whole_object_only=True),
 limits=['Evaluation azimuth/view-direction span is only about 12 degrees; no broad multiview or hidden-surface claim.','Chain/canopy is clipped in some evaluation views.','Thin dark structures and emissive bulb edges are manually source-traced approximations; emitting cores are included, surrounding glow is excluded.','Source-light appearance is not standardized by these masks; geometry and photometry must remain distinct.'])
}
c2w=np.load(camera)['c2w'];cases=[];summary=[]
for name,frames in selection.items():
 setting=settings[name];folder=RUN/'cases'/name;template=RUN/'templates'/name/'common-room.blend'
 report=read(template.parent/'report.json');center=np.array(report['shared_priors']['world_bbox_center'])
 rays=c2w[frames,:3,3]-center;rays/=np.linalg.norm(rays,axis=1)[:,None]
 angles=np.degrees(np.arccos(np.clip(rays@rays.T,-1,1)))
 roles=['generation','alignment','alignment','evaluation','evaluation','evaluation']
 views=[]
 for frame,role in zip(frames,roles):
  image=folder/'images'/f'frame-{frame:06d}.png';mask=folder/'masks'/f'frame-{frame:06d}.png'
  with Image.open(mask) as im: values=np.array(im);assert im.mode=='L' and im.size==(1280,720) and np.isin(values,[0,255]).all() and (values>0).any()
  v=dict(frame=frame,role=role,image=image.relative_to(ROOT).as_posix(),image_sha256=sha(image),
         mask=mask.relative_to(ROOT).as_posix(),mask_sha256=sha(mask),reviewed=True,reviewer='Codex',
         annotation_method='Source-only manually specified visible regions with local RGB edge/contrast refinement; no model-projected mask.',
         visible_pixels=int((values>0).sum()),review_image=(folder/'review'/f'frame-{frame:06d}.jpg').relative_to(ROOT).as_posix())
  ignore=folder/'masks'/f'frame-{frame:06d}-ignore.png'
  if ignore.exists():
   v.update(ignore=ignore.relative_to(ROOT).as_posix(),ignore_sha256=sha(ignore),ignore_reason='Dark, blurred interleaving of operator base and desk at the lower image edge cannot be assigned confidently from source. Frozen before A/B creation; never a model-error exclusion.')
  views.append(v)
 review=dict(reviewer='Codex',reviewed_at=datetime.now(timezone.utc).isoformat(),source_only=True,
     image_panels_inspected=[v['review_image'] for v in views],notes=setting['limits'],
     independence='Current session inspected every annotation view. Fresh A authoring tasks must use generation-only packets; do not claim a strictly unseen/blinded study.',
     mask_definition='Visible target only, holes/occluders/background black, native 1280x720 binary L PNG. No amodal completion.')
 write(folder/'review/review.json',review)
 case=dict(id=name,target_id=setting['target'],status='ready_for_shared_freeze',identity_reviewed=True,
    identity_review=setting['identity'],candidate_group=setting['candidate_group'],group_status=setting['group_status'],
    complexity_review=dict(scores=setting['scores'],total=sum(setting['scores']),rationale=setting['rationale'],texture='Low-pattern surfaces; emission caveat for chandelier'),
    video=resource(video),camera=resource(camera),source_scene=resource(original),template=resource(template),
    template_report=(template.parent/'report.json').relative_to(ROOT).as_posix(),shared_priors=report['shared_priors'],
    support_policy=setting['support'],frame_count=303,fps=30,image_size=[1280,720],views=views,
    evaluation_view_span_degrees=float(angles[3:,3:].max()),
    review_report=(folder/'review/review.json').relative_to(ROOT).as_posix(),
    source_view_span_basis='Approximate original target bounding center and original camera cache, not independently measured object center.',
    limitations=setting['limits'])
 cases.append(case);summary.append(dict(id=name,source_frames=frames,evaluation_view_span_degrees=case['evaluation_view_span_degrees'],complexity_total=sum(setting['scores']),group_status=setting['group_status']))
cases.append(dict(id='monitor',target_id='monitor_2',status='deferred_missing_resources',
    pending_reason='User confirmed source clip, matching room and camera trajectory are unavailable. Historical RGB indices1410/1440 alone do not support this experiment. No replacement was selected.',
    historical_inputs=['monitor_2_inputs/1410','monitor_2_inputs/1440'],views=[]))
write(RUN/'manifest.json',dict(schema_version=1,phase='common_pre_asset_preparation',seed=42,cases=cases,
    planned_new_generation_requests=3,asset_authoring_or_inference_started=False,
    branch_budget=dict(asset_minutes_per_target=20,quality_based_regeneration=False,one_SAM_seed=42),
    study_status='Shared inputs prepared for three cases; monitor deferred and binary low-group enrollment unresolved for desk.'))
write(RUN/'source-review-summary.json',summary)
print(json.dumps(summary,indent=2))
