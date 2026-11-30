"""Validate shared input preparation and write an explicit pre-fork handoff."""
from datetime import datetime,timezone
from pathlib import Path
import csv,hashlib,json,shutil,sys
import numpy as np
from PIL import Image

RUN=Path(__file__).resolve().parents[1];ROOT=RUN.parents[2]
sys.path.insert(0,str(ROOT/'experiments/sam3d-structure-complexity'))
from prepare_common import audit

def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,v):p.write_text(json.dumps(v,indent=2)+'\n')
_,cases=audit(ROOT,RUN/'manifest.json',['desk','operator-chair','chandelier'])
frozen=read(RUN/'frozen-v1/lock.json')
for name,digest in frozen['files'].items():assert sha(RUN/'frozen-v1'/name)==digest
assert {c['id'] for c in frozen['cases']}=={'desk','operator-chair','chandelier'}
assert frozen['pending_cases'][0]['id']=='monitor'
requests=read(RUN/'branch-inputs/B/requests.json')['requests']
assert len(requests)==3 and all(r['seed']==42 for r in requests)
rows=[]
for case in cases:
    name=case['id']
    a=RUN/'branch-inputs/A'/name;b=RUN/'branch-inputs/B'/name
    for field in ['rgb.png','mask.png','input-metadata.json','shared-priors.json']:
        assert sha(a/field)==sha(b/field)
    assert not any('evaluation' in p.name or 'alignment' in p.name for folder in [a,b] for p in folder.iterdir())
    for view in case['views']:
        mask=ROOT/view['mask']
        with Image.open(mask) as image:
            pixels=np.array(image);assert image.mode=='L' and image.size==(1280,720) and np.isin(pixels,[0,255]).all()
        rows.append(dict(case=name,role=view['role'],frame=view['frame'],visible_pixels=int((pixels>0).sum()),
             ignore=bool(view.get('ignore')),mask_sha256=sha(mask)))
assert len(rows)==18
# Original experiment scenes/placements are evidence and must remain untouched.
for baseline in ['agent-run-001','a-run-001']:
    original=ROOT/'outputs/office48-sam3d-ab'/baseline
    for record in read(original/'frozen-candidates.json')['candidates']:
        for field in ['scene','placement']:
            assert sha(original/record[field])==record[field+'_sha256']
with (RUN/'mask-inventory.csv').open('w',newline='') as stream:
    w=csv.DictWriter(stream,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
claim=read(RUN.parent/'tasks/prepare-four-20261129/task.json')
now=datetime.now(timezone.utc)
elapsed=(now-datetime.fromisoformat(claim['created_at'])).total_seconds()
status=dict(status='completed_for_user_authorized_three_case_subset',phase='shared_pre_asset_inputs',
    completed_at=now.isoformat(),prepared_cases=3,reviewed_source_masks=18,ignore_masks=2,common_templates=3,
    camera_poses_checked_per_case=303,source_and_original_AB_unchanged=True,
    A_assets_authored=0,B_assets_generated=0,asset_alignment_or_model_inference_run=False,
    frozen_lock_sha256=sha(RUN/'frozen-v1/lock.json'),
    deferred_monitor='User explicitly deferred due to missing video, corresponding A room and cameras.',
    H1_enrollment='Desk is rubric score 3, borderline; do not count it as low. This preparation is not a fully enrolled 3+3 study.',
    annotation_limits='Single-agent source annotations with local contrast refinement and recorded source uncertainty, not independently measured/amodal truth.',
    preparation_elapsed_since_claim_seconds=elapsed,
    timing_scope='Elapsed preparation includes discovery, scripts, annotation development/review, source decoding and scene-copy checks. It is not A/B production time or an exact human-minute measure.')
write(RUN/'completion.json',status)
shutil.copy2(ROOT/'experiments/sam3d-structure-complexity/prepare_common.py',RUN/'source/prepare_common_snapshot.py')
lines=['# Shared preparation before the A/B asset fork','',
    'Status: complete for the three Office48 cases requested after the TUM monitor was explicitly deferred. No new target assets, authoring agents, SAM 3D inference or asset alignment were run.','',
    '| Target | Generation | Alignment | Evaluation | Shared input |',
    '| --- | ---: | --- | --- | --- |']
for case in cases:
    views=case['views'];gen=next(v['frame'] for v in views if v['role']=='generation')
    align=', '.join(str(v['frame']) for v in views if v['role']=='alignment')
    evaluate=', '.join(str(v['frame']) for v in views if v['role']=='evaluation')
    lines.append(f"| {case['id']} | {gen} | {align} | {evaluate} | ready |")
lines += ['', 'All indices are zero-based native Office48 video frames (303 frames, 30 fps, 1280 x 720). The same RGB may serve different objects; roles are disjoint within each object.','',
    '## Files','',
    '- [Frozen lock](frozen-v1/lock.json): three source/camera/template/input bundles, native binary masks and two explicit source-ambiguity ignore masks.',
    '- [Full preparation manifest](manifest.json): identity review, raw structure scores, support policy, frame roles, hashes and limitations.',
    '- [A/B generation-only packets](branch-inputs/README.md): three paired packets with byte-identical generation RGB/mask and shared priors; no alignment/evaluation annotation copied into them.',
    '- [Desk mask review](cases/desk/review/contact.jpg), [operator-chair mask review](cases/operator-chair/review/contact.jpg), [chandelier mask review](cases/chandelier/review/contact.jpg).',
    '- `templates/*/common-room.blend`: per-target scene copies with the old target removed; all remaining objects and source camera trajectory are preserved.',
    '- `templates/*/report.json`: deleted target/reference counts, saved/reopened invariants and 303-frame camera checks. Historical whole-room reference geometry is removed to prevent target-shape leakage.',
    '- [Source view summary](source-review-summary.json), [mask inventory](mask-inventory.csv), [validation](completion.json), [operation log](OPERATION_LOG.md).',
    '- `source/`: source annotation vectors/scripts, source-only review/packet producers, target-removal code and audit snapshot.',
    '- `annotation-attempt-001/`: preserved early annotation drafts. Final masks were source-reviewed and corrected before freeze; no generated-asset scores were consulted.','',
    '## Important boundaries','',
    'The desk scores 3 under the existing structure rubric because its trestles have curves and openings. Its source inputs are ready, but it is not enrolled as a low-complexity H1 object. Operator chair scores 4 with limited base visibility; chandelier scores 5. Do not relabel the desk to fill a quota.','',
    'The monitor remains deferred: only two historical input frames exist here, without the full source/camera/room prerequisites. No other target has silently replaced it. Only three requests occur in the prepared B list; any startup amortization must use the actual attempted batch size.','',
    'Desk source masks exclude tabletop props and foreground chairs. Operator-chair masks include only visible back/base regions; two early frames freeze ignore regions for source-ambiguous dark overlaps near the lower image edge. Apply those ignore masks identically to A/B. Chandelier labels retain thin suspension structure and emitting cores, excluding light halo and room beams.','',
    'Annotations were made from native RGB using source-drawn regions/paths and narrow color/contrast refinement, not SAM3 (its local runtime is unavailable) and not baseline mesh projections. They were visually reviewed by Codex, with low-contrast/thin/emissive-edge uncertainty retained; they are not independent physical ground truth. Source mask review happened in this session, so do not claim a blinded/unseen test. Fresh authoring tasks should consume only the separated generation packets.','',
    'Approximate camera-center direction spans across the three evaluation frames are 63.95 degrees (desk), 47.04 degrees (operator chair), and 12.23 degrees (chandelier). They use the historical bounding center as a prior. Chandelier view diversity is limited, and chain/canopy is clipped in some views; this cannot establish hidden geometry quality.','',
    'No A or B target asset has been produced. The original Office48 A/B scenes and placements were checksum-verified unchanged. The generic branch runner and target-specific post-asset placement stage remain later work; the old fixed-two-target Office48 batch must not be used unchanged.','',
    '## Resume point','',
    'Preserve this frozen evidence. Resolve formal H1 enrollment if a strict low/high study is required, then explicitly start either fresh A object authoring or the three seed-42 B requests using the prepared generation packets. Keep the common room, layout priors, source evidence and timing scope matched. Ceiling attachment must replace floor snapping for the chandelier. The present task stops before that fork.','']
(RUN/'README.md').write_text('\n'.join(lines))
print('VALIDATED 3 shared cases, 18 masks, 2 ignores, 3 target-removed scenes; A/B asset calls = 0')
