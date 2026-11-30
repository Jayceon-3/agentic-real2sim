"""Shared-input freeze checks against stale, unreviewed or leaked source evidence."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

from PIL import Image

HERE=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('common_preparation',HERE/'prepare_common.py')
prep=importlib.util.module_from_spec(spec);spec.loader.exec_module(prep)


class PrepareTests(unittest.TestCase):
    def fixture(self,root):
        for name in ['video','camera','template','source_scene']:(root/name).write_bytes(name.encode())
        resource=lambda name:dict(path=name,sha256=prep.sha(root/name))
        prep.write(root/'report.json',dict(status='passed',target_id='furniture/test',
                   template_sha256=prep.sha(root/'template'),remaining_target_meshes=0,
                   camera_check=dict(frames_checked=6)))
        views=[]
        for frame,role in enumerate(['generation','alignment','alignment','evaluation','evaluation','evaluation']):
            image=root/f'{frame}-rgb.png';mask=root/f'{frame}-mask.png'
            Image.new('RGB',(6,4),(100,100,100)).save(image)
            Image.new('L',(6,4),255).save(mask)
            views.append(dict(frame=frame,role=role,image=image.name,image_sha256=prep.sha(image),
                              mask=mask.name,mask_sha256=prep.sha(mask),reviewed=True))
        case=dict(id='case-one',target_id='furniture/test',status='ready_for_shared_freeze',
                  identity_reviewed=True,identity_review='Source target confirmed',
                  **{name:resource(name) for name in ['video','camera','template','source_scene']},
                  template_report='report.json',frame_count=6,image_size=[6,4],views=views,
                  candidate_group='unassigned_borderline',group_status='not_enrolled_binary_H1',
                  complexity_review=dict(total=3),support_policy=dict(kind='floor'),limitations=[])
        manifest=root/'manifest.json';prep.write(manifest,dict(cases=[case,dict(id='monitor',status='deferred_missing_resources',pending_reason='Missing source')]))
        return manifest,case

    def test_copy_preserves_inputs_and_keeps_deferred_and_group_status(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);manifest,_=self.fixture(root)
            before={p:prep.sha(p) for p in root.iterdir() if p.is_file()}
            prep.freeze(root,manifest,['case-one'],root/'frozen')
            self.assertEqual(before,{p:prep.sha(p) for p in before})
            lock=prep.read(root/'frozen/lock.json')
            self.assertEqual(lock['cases'][0]['group_status'],'not_enrolled_binary_H1')
            self.assertEqual(lock['pending_cases'][0]['id'],'monitor')
            for relative,checksum in lock['files'].items():self.assertEqual(prep.sha(root/'frozen'/relative),checksum)
            with self.assertRaises(FileExistsError):prep.freeze(root,manifest,['case-one'],root/'frozen')

    def test_rejects_unreviewed_duplicate_frames_and_pending_case(self):
        for failure in ['unreviewed','duplicate','pending']:
            with self.subTest(failure=failure),tempfile.TemporaryDirectory() as temporary:
                root=Path(temporary);manifest,case=self.fixture(root)
                if failure=='unreviewed':case['views'][0]['reviewed']=False
                elif failure=='duplicate':case['views'][-1]['frame']=0
                else:case['status']='deferred_missing_resources'
                prep.write(manifest,dict(cases=[case]))
                with self.assertRaises(ValueError):prep.audit(root,manifest,['case-one'])

    def test_rejects_changed_resource_or_leaked_target(self):
        for failure in ['source','leak']:
            with self.subTest(failure=failure),tempfile.TemporaryDirectory() as temporary:
                root=Path(temporary);manifest,_=self.fixture(root)
                if failure=='source':(root/'camera').write_bytes(b'changed')
                else:
                    report=prep.read(root/'report.json');report['remaining_target_meshes']=1;prep.write(root/'report.json',report)
                with self.assertRaises(ValueError):prep.audit(root,manifest,['case-one'])

    def test_rejects_empty_mask_and_all_target_ignored(self):
        for failure in ['empty','ignore']:
            with self.subTest(failure=failure),tempfile.TemporaryDirectory() as temporary:
                root=Path(temporary);manifest,case=self.fixture(root)
                if failure=='empty':
                    Image.new('L',(6,4),0).save(root/'0-mask.png')
                    case['views'][0]['mask_sha256']=prep.sha(root/'0-mask.png')
                else:
                    Image.new('L',(6,4),255).save(root/'ignore.png')
                    case['views'][0].update(ignore='ignore.png',ignore_sha256=prep.sha(root/'ignore.png'))
                prep.write(manifest,dict(cases=[case]))
                with self.assertRaises(ValueError):prep.audit(root,manifest,['case-one'])


if __name__=='__main__':unittest.main()
