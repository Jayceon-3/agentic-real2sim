"""Stage generation-only branch packets; no model or agent authoring is invoked."""
from pathlib import Path
import hashlib,json,shutil

RUN=Path(__file__).resolve().parents[1];ROOT=RUN.parents[2];FROZEN=RUN/'frozen-v1'
def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,v):p.write_text(json.dumps(v,indent=2)+'\n')
lock=read(FROZEN/'lock.json')
for p,h in lock['files'].items():assert sha(FROZEN/p)==h
requests=[];packets=[]
for case in lock['cases']:
    generation=next(v for v in case['views'] if v['role']=='generation')
    source_metadata=dict(case=case['id'],object_id=case['target_id'],frame=generation['frame'],
         image_size=case['image_size'],source_video_sha256=case['resources']['video']['sha256'],
         frozen_lock_sha256=sha(FROZEN/'lock.json'),source_mask='Visible source annotation; reviewed by Codex with recorded uncertainty; no generated/model-projected annotation.',
         support_policy=case['support_policy'],shared_priors=case['shared_priors'])
    for branch in ['A','B']:
        folder=RUN/'branch-inputs'/branch/case['id'];folder.mkdir(parents=True,exist_ok=False)
        for field,dest in [('image','rgb.png'),('mask','mask.png')]:
            shutil.copy2(FROZEN/generation[field],folder/dest)
            assert sha(folder/dest)==sha(FROZEN/generation[field])
        write(folder/'input-metadata.json',source_metadata)
        write(folder/'shared-priors.json',case['shared_priors'])
        if branch=='A':
            common=dict(scene=(FROZEN/case['template']).relative_to(ROOT).as_posix(),camera=(FROZEN/case['camera']).relative_to(ROOT).as_posix())
            task=dict(status='prepared_not_executed',object_id=case['target_id'],input_image='rgb.png',input_mask='mask.png',
                common_context=common,support_policy=case['support_policy'],asset_minutes_cap=20,
                instructions='Create a fresh native target asset from Blender/RoomKit primitives using only generation evidence. Preserve the common room. Do not copy other meshes or historical target code. Do not access alignment/evaluation RGB or masks, and do not use SAM or another image-to-3D route. Stop at a saved asset for the separate common placement stage.',
                allowed_evidence='This generation packet plus named target-removed scene/cache and numeric shared priors only.',
                timing='Measure fresh task/API waiting, code, prototype inspection, corrections and asset save; original historical authoring costs cannot be substituted.',
                study_enrollment=case['group_status'])
            write(folder/'authoring-task.json',task)
        else:
            requests.append(dict(case=case['id'],object_id=case['target_id'],seed=42,
                 image=(folder/'rgb.png').relative_to(ROOT).as_posix(),mask=(folder/'mask.png').relative_to(ROOT).as_posix(),
                 input_metadata=(folder/'input-metadata.json').relative_to(ROOT).as_posix(),
                 out=f"outputs/sam3d-structure-complexity/B-generation-001/{case['id']}"))
    packets.append(case['id'])
write(RUN/'branch-inputs/B/requests.json',dict(schema_version=1,status='prepared_not_executed',
    requested_mode='one resident model, serial requests',requests=requests,planned_attempts=3,
    startup_accounting='Charge shared startup to the actual three attempted requests if only this subset runs. Monitor is excluded, not implicitly counted.',
    warning='This is an input request list, not an executed generation report. The Office48-specific two-object runner must not be used unchanged.'))
write(RUN/'branch-inputs/packet-index.json',dict(status='prepared_not_executed',cases=packets,
    frozen_lock_sha256=sha(FROZEN/'lock.json'),no_alignment_or_evaluation_masks_in_generation_packets=True,
    study_limit='Desk is rubric-borderline; monitor is deferred. Preparing inputs does not establish three enrolled targets per complexity group.'))
(RUN/'branch-inputs/README.md').write_text('''# Generation-only branch packets

A and B receive byte-identical per-target `rgb.png`, `mask.png` and shared numeric
priors from the frozen inputs. No alignment or evaluation annotation is copied
into these generation packets. A task records the target-removed common scene
and camera; B requests contain seed 42 and intended output paths. No task/model
has run. Full evaluator evidence remains in the separate frozen directory.

These are prepared input contracts, not a working generic branch launcher or
existing output assets. Do not run the Office48-specific fixed-two-target batch
unchanged. Launching authoring/inference is outside the current preparation task.
The desk's binary H1 enrollment remains unresolved despite ready source inputs.
''')
print('GENERATION_PACKETS_PREPARED',packets)
