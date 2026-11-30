"""Known-mask and frozen-batch checks for post-hoc secondary metrics."""
import importlib.util
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_cdt

HERE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('office48_supplement_test', HERE / 'supplement.py')
secondary = importlib.util.module_from_spec(spec)
spec.loader.exec_module(secondary)
base = secondary.base


class MetricTests(unittest.TestCase):
    def test_known_overlap_and_empty_prediction(self):
        gt = np.zeros((8,8),bool);gt[2:4,2:4]=True
        pred = np.zeros_like(gt);pred[2:4,3:5]=True
        values,_,_ = secondary.measure(gt,pred,np.ones_like(gt),1)
        self.assertAlmostEqual(values['mask_iou'],1/3)
        self.assertEqual((values['tp'],values['fp'],values['fn']),(2,2,2))
        self.assertEqual(values['precision'],.5)
        self.assertEqual(values['recall'],.5)
        self.assertEqual(values['fp_outside_reference_bbox'],2)
        values,_,_ = secondary.measure(gt,np.zeros_like(gt),np.ones_like(gt),1)
        self.assertIsNone(values['precision'])
        self.assertEqual(values['recall'],0)
        self.assertEqual(values['mask_iou'],0)
        self.assertEqual(values['boundary_iou'],0)
        with self.assertRaisesRegex(ValueError,'No visible'):
            secondary.measure(np.zeros_like(gt),pred,np.ones_like(gt),1)

    def test_boundary_matches_independent_distance_definition_at_image_border(self):
        full = np.ones((5,5),bool)
        self.assertEqual(int(secondary.boundary(full,1).sum()),16)
        self.assertEqual(int(secondary.boundary(full,2).sum()),24)
        random = np.random.default_rng(442)
        for width in [1,2,3]:
            mask = random.random((18,23))>.15
            distances = distance_transform_cdt(np.pad(mask,1),metric='chessboard')[1:-1,1:-1]
            expected = mask & (distances<=width)
            np.testing.assert_array_equal(secondary.boundary(mask,width),expected)
        self.assertEqual(secondary.band_width([1280,720]),7)

    def test_hole_changes_boundary_despite_high_area_overlap(self):
        gt=np.zeros((100,100),bool);gt[10:90,10:90]=True
        pred=gt.copy();pred[45:55,45:55]=False
        values,_,_=secondary.measure(gt,pred,np.ones_like(gt),1)
        self.assertGreater(values['mask_iou'],values['boundary_iou'])
        self.assertGreater(values['mask_iou'],.98)

    def test_aggregation_is_view_macro_mean_then_seed_mean(self):
        rows=[]
        for tag,values in [('A-run-1',[0,.5,1]),('B-seed-42',[1,1,1]),
                           ('B-seed-43',[.5,.5,.5]),('B-seed-44',[.25,.25,.25])]:
            for value in values:
                rows.append(dict(object='chair',condition=tag[0],label=tag,
                                 **{metric:value for metric in secondary.METRICS}))
        assets,summary,comparisons=secondary.aggregate(rows)
        a=next(r for r in assets if r['label']=='A-run-1')
        self.assertEqual(a['mask_iou'],.5)
        b=next(r for r in summary if r['condition']=='B')
        self.assertAlmostEqual(b['mask_iou_mean'],(1+.5+.25)/3)
        self.assertEqual(b['scored_assets'],3)
        a_summary=next(r for r in summary if r['condition']=='A')
        self.assertIsNone(a_summary['mask_iou_sample_std'])

    def test_ignore_does_not_create_an_artificial_boundary(self):
        gt=np.zeros((20,20),bool);gt[2:18,2:18]=True
        valid=np.ones_like(gt);valid[:,10:]=False
        pred=gt.copy();pred[:,10:]=False
        values,gb,pb=secondary.measure(gt,pred,valid,2)
        self.assertEqual(values['mask_iou'],1)
        self.assertEqual(values['boundary_iou'],1)
        self.assertFalse(gb[:,8:].any())
        self.assertFalse(pb[:,8:].any())
        # A valid interior island with no evaluable boundary is explicitly undefined.
        valid=np.zeros_like(gt);valid[7:9,7:9]=True
        values,_,_=secondary.measure(gt,gt,valid,2)
        self.assertIsNone(values['boundary_iou'])


class BatchTests(unittest.TestCase):
    def fixture(self,root):
        frozen=root/'frozen';frozen.mkdir()
        objects=[];files={};size=[32,24]
        for identity in ['cabinet','chair']:
            views=[]
            for frame,edge in zip([3,4,5],[4,6,8]):
                image=frozen/f'{identity}-{frame}-rgb.png'
                Image.new('RGB',tuple(size),(80,90,100)).save(image)
                mask=frozen/f'{identity}-{frame}-mask.png'
                array=np.zeros((24,32),np.uint8);array[2:2+edge,2:2+edge]=255
                Image.fromarray(array).save(mask)
                for path in [image,mask]:files[path.name]=base.digest(path)
                views.append(dict(frame=frame,role='evaluation',image=image.name,mask=mask.name))
            objects.append(dict(id=identity,views=views))
        lock=frozen/'lock.json'
        base.write(lock,dict(status='frozen',files=files,resources={},objects=objects,protocol=dict(image_size=size)))
        for condition in ['A','B']:
            run=root/condition;run.mkdir();candidates=[]
            for obj in objects:
                for seed in ([1] if condition=='A' else [42,43,44]):
                    identity=obj['id'];name=identity if condition=='A' else f'{identity}-seed-{seed}'
                    tag='A-run-1' if condition=='A' else f'B-seed-{seed}'
                    scene=run/(name+'.blend');scene.write_bytes(b'synthetic-scene')
                    placement=run/(name+'.json');placement.write_text('{}')
                    folder=run/'renders/evaluation'/name;folder.mkdir(parents=True)
                    views=[];scores=[]
                    for view in obj['views']:
                        frame=view['frame'];truth=base.binary(frozen/view['mask'],size);pred=truth.copy()
                        if condition=='A':
                            ys=np.where(truth)[0];pred[(ys.min()+ys.max()+1)//2:,:]=False
                        elif seed==43:pred[20,25:27]=True
                        elif seed==44 and frame==5:pred[:]=False
                        mask=folder/f'{frame}-mask.png';Image.fromarray(pred.astype('uint8')*255).save(mask)
                        rgb=folder/f'{frame}-rgb.png';Image.new('RGB',tuple(size),(90,100,110)).save(rgb)
                        views.append(dict(frame=frame,mask=mask.name,mask_sha256=base.digest(mask),rgb=rgb.name,rgb_sha256=base.digest(rgb)))
                        value,_,_=secondary.measure(truth,pred,np.ones_like(truth),1)
                        scores.append(dict(frame=frame,iou=value['mask_iou']))
                    report=dict(status='completed',role='evaluation',label=tag,object=identity,
                                lock_sha256=base.digest(lock),scene_sha256=base.digest(scene),views=views,
                                engine='CYCLES',device='CPU',samples=32,blender_version='fixture')
                    base.write(folder/'render.json',report)
                    target=run/'metrics/evaluation'/name;target.mkdir(parents=True)
                    base.write(target/'scores.json',dict(role='evaluation',object=identity,label=tag,
                        lock_sha256=base.digest(lock),scene_sha256=base.digest(scene),render_sha256=base.digest(folder/'render.json'),
                        views=scores,mean_iou=np.mean([v['iou'] for v in scores])))
                    record=dict(scene=scene.name,scene_sha256=base.digest(scene),placement=placement.name,placement_sha256=base.digest(placement))
                    record.update(dict(object=identity) if condition=='A' else dict(candidate=name))
                    candidates.append(record)
            base.write(run/'frozen-candidates.json',dict(condition=condition,lock_sha256=base.digest(lock),candidates=candidates))
        return SimpleNamespace(root=root,lock=lock,a_run=root/'A',b_run=root/'B',out=root/'secondary')

    def test_complete_read_only_batch_and_undefined_accounting(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);args=self.fixture(root)
            before={p:base.digest(p) for p in root.rglob('*') if p.is_file()}
            secondary.evaluate(args)
            self.assertEqual(before,{p:base.digest(p) for p in before})
            results=base.read(args.out/'results.json')
            self.assertEqual(len(results['per_view']),24)
            self.assertEqual(len(results['per_asset']),8)
            self.assertEqual(len(list((args.out/'review').glob('*.jpg'))),8)
            a=next(r for r in results['per_asset'] if r['object']=='cabinet' and r['condition']=='A')
            self.assertEqual(a['mask_iou'],.5)
            b=next(r for r in results['summary'] if r['object']=='cabinet' and r['condition']=='B')
            self.assertIsNone(b['precision_mean'])
            self.assertEqual(b['precision_defined_assets'],2)
            self.assertEqual(base.read(args.out/'protocol.json')['status'],'completed')
            with self.assertRaises(FileExistsError):secondary.evaluate(args)

    def test_rejects_changed_mask_or_scene_before_creating_output(self):
        for kind in ['mask','scene']:
            with self.subTest(kind=kind),tempfile.TemporaryDirectory() as temporary:
                root=Path(temporary);args=self.fixture(root)
                path=root/'B/cabinet-seed-42.blend' if kind=='scene' else root/'B/renders/evaluation/cabinet-seed-42/3-mask.png'
                path.write_bytes(b'changed')
                with self.assertRaisesRegex(ValueError,'artifact changed'):secondary.evaluate(args)
                self.assertFalse(args.out.exists())

    def test_rejects_missing_views_and_changed_primary_iou(self):
        for failure in ['missing','iou']:
            with self.subTest(failure=failure),tempfile.TemporaryDirectory() as temporary:
                root=Path(temporary);args=self.fixture(root)
                score=root/'B/metrics/evaluation/chair-seed-44/scores.json'
                value=base.read(score)
                if failure=='missing':value['views'].pop()
                else:
                    value['views'][0]['iou']=.123
                    value['mean_iou']=sum(v['iou'] for v in value['views'])/len(value['views'])
                base.write(score,value)
                with self.assertRaises(ValueError):secondary.evaluate(args)
                if failure=='missing':self.assertFalse(args.out.exists())
                else:self.assertEqual(base.read(args.out/'protocol.json')['status'],'failed_or_interrupted')


if __name__=='__main__':
    unittest.main()
