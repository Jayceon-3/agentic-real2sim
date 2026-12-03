"""Verify one session/model, failure preservation and portable B-input binding."""
import importlib.util
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

HERE=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('structure_b_test',HERE/'run_b.py')
runner=importlib.util.module_from_spec(spec);spec.loader.exec_module(runner)
ROOT=HERE.parents[1]


class BTests(unittest.TestCase):
    def fixture(self,root):
        bundle=root/'bundle';bundle.mkdir();files={};requests=[];frozen_files={};cases=[]
        for name,target in runner.CASES.items():
            folder=bundle/name;folder.mkdir()
            Image.new('RGB',(1280,720),(100,110,120)).save(folder/'rgb.png')
            Image.new('L',(1280,720),255).save(folder/'mask.png')
            cases.append(dict(id=name,target_id=target,views=[dict(role='generation',frame=7,image=name+'/rgb.png',mask=name+'/mask.png')]))
            for suffix in ['rgb.png','mask.png']:
                files[name+'/'+suffix]=runner.digest(folder/suffix);frozen_files[name+'/'+suffix]=files[name+'/'+suffix]
            requests.append(dict(case=name,object_id=target,seed=42,image=name+'/rgb.png',mask=name+'/mask.png',input_metadata=name+'/metadata.json'))
        runner.write(bundle/'source-freeze.json',dict(cases=cases,files=frozen_files))
        freeze_hash=runner.digest(bundle/'source-freeze.json');files['source-freeze.json']=freeze_hash
        for row in requests:
            path=bundle/row['input_metadata'];runner.write(path,dict(object_id=row['object_id'],frame=7,frozen_lock_sha256=freeze_hash))
            files[row['input_metadata']]=runner.digest(path)
        (bundle/'code').mkdir()
        for filename in ['infer.py','run_b.py']:
            p=bundle/'code'/filename;p.write_text('# test snapshot\n');files['code/'+filename]=runner.digest(p)
        runner.write(bundle/'manifest.json',dict(schema_version=1,mode='resident_reuse',requests=requests,files=files,source_freeze_sha256=freeze_hash))
        return SimpleNamespace(bundle=bundle,project_root=root,out=root/'generated',upstream=root/'upstream',checkpoint=root/'pipeline.yaml',cuda_home=None,verify_only=False,validate_only=False)

    def fake(self,fail=None):
        sessions=[];models=[]
        def arguments(argv):
            return {argv[i]:argv[i+1] for i in range(0,len(argv)-1,2)}
        def execute(args,session):
            sessions.append(id(session))
            folder=Path(args['--out']);folder.mkdir(parents=True)
            if fail==len(sessions):raise RuntimeError('synthetic failure')
            reused=hasattr(session,'model')
            if not reused:session.model=object();models.append(session.model)
            for name in ['object.glb','pose.json']:(folder/name).write_bytes(b'artifact')
            runner.write(folder/'artifacts.json',{name:dict(sha256=runner.digest(folder/name)) for name in ['object.glb','pose.json']})
            runner.write(folder/'report.json',dict(status='completed',session=dict(reused=reused),timings_seconds=dict(inference=1)))
            return 0
        return SimpleNamespace(InferenceSession=SimpleNamespace,arguments=arguments,run=execute),sessions,models

    def test_three_requests_share_exactly_one_session_and_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            args=self.fixture(Path(tmp));fake,sessions,models=self.fake()
            torch=SimpleNamespace(cuda=SimpleNamespace(synchronize=lambda:None,memory_allocated=lambda:10,memory_reserved=lambda:20))
            with patch.object(runner,'wrapper_module',return_value=fake),patch.dict(sys.modules,{'torch':torch}):runner.generate(args)
            self.assertEqual(len(set(sessions)),1);self.assertEqual(len(models),1)
            report=runner.read(args.out/'batch.json');self.assertEqual(report['status'],'completed')
            self.assertEqual([r['reused'] for r in report['requests']],[False,True,True])
            self.assertEqual(len({r['model_instance_id'] for r in report['requests']}),1)
            with self.assertRaises(FileExistsError):runner.generate(args)

    def test_failure_preserves_status_and_does_not_start_third(self):
        with tempfile.TemporaryDirectory() as tmp:
            args=self.fixture(Path(tmp));fake,sessions,_=self.fake(fail=2)
            torch=SimpleNamespace(cuda=SimpleNamespace(synchronize=lambda:None,memory_allocated=lambda:10,memory_reserved=lambda:20))
            with patch.object(runner,'wrapper_module',return_value=fake),patch.dict(sys.modules,{'torch':torch}):
                with self.assertRaisesRegex(RuntimeError,'synthetic'):runner.generate(args)
            report=runner.read(args.out/'batch.json')
            self.assertEqual([r['status'] for r in report['requests']],['completed','failed_or_interrupted','not_started'])
            self.assertTrue((args.out/'error.txt').exists());self.assertEqual(len(sessions),2)

    def test_optional_cost_ledger_imports_runtime_without_full_workflow_claim(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);args=self.fixture(root);fake,_,_=self.fake()
            spec=importlib.util.spec_from_file_location('structure_cost_test',ROOT/'scripts/sam3d_objects/costs.py')
            costs=importlib.util.module_from_spec(spec);spec.loader.exec_module(costs)
            args.cost_ledger=root/'cost-ledger';costs.Ledger.create(args.cost_ledger,list(runner.CASES))
            snapshot=args.bundle/'code/costs.py';snapshot.write_bytes((ROOT/'scripts/sam3d_objects/costs.py').read_bytes())
            manifest=runner.read(args.bundle/'manifest.json');manifest['files']['code/costs.py']=runner.digest(snapshot)
            runner.write(args.bundle/'manifest.json',manifest)
            torch=SimpleNamespace(cuda=SimpleNamespace(synchronize=lambda:None,memory_allocated=lambda:10,memory_reserved=lambda:20))
            with patch.object(runner,'wrapper_module',return_value=fake),patch.dict(sys.modules,{'torch':torch}):runner.generate(args)
            report=costs.summarize(costs.Ledger(args.cost_ledger))
            self.assertEqual(report['sam_runtime']['attempted_requests'],3)
            self.assertIsNone(report['pairs'][0]['routes']['B']['resident_wall_seconds'])
            self.assertIsNone(report['pairs'][0]['routes']['B']['total_tokens'])

    def test_verify_only_and_tampered_inputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            args=self.fixture(Path(tmp));args.verify_only=True
            with patch.object(runner,'wrapper_module',side_effect=AssertionError('No runtime import')):runner.generate(args)
            self.assertFalse(args.out.exists())
            (args.bundle/'desk/mask.png').write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'file changed'):runner.generate(args)

    def test_single_operator_chair_is_one_cold_attempt_with_its_own_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);args=self.fixture(root);fake,sessions,_=self.fake()
            manifest=runner.read(args.bundle/'manifest.json')
            manifest['requests']=[r for r in manifest['requests'] if r['case']=='operator-chair']
            manifest['planned_attempts']=1
            spec=importlib.util.spec_from_file_location('single_operator_cost',ROOT/'scripts/sam3d_objects/costs.py')
            costs=importlib.util.module_from_spec(spec);spec.loader.exec_module(costs)
            args.cost_ledger=root/'ledger';costs.Ledger.create(args.cost_ledger,['operator-chair'])
            snapshot=args.bundle/'code/costs.py';snapshot.write_bytes((ROOT/'scripts/sam3d_objects/costs.py').read_bytes())
            manifest['files']['code/costs.py']=runner.digest(snapshot)
            runner.write(args.bundle/'manifest.json',manifest)
            torch=SimpleNamespace(cuda=SimpleNamespace(synchronize=lambda:None,memory_allocated=lambda:10,memory_reserved=lambda:20))
            with patch.object(runner,'wrapper_module',return_value=fake),patch.dict(sys.modules,{'torch':torch}):runner.generate(args)
            batch=runner.read(args.out/'batch.json')
            self.assertEqual(len(sessions),1);self.assertEqual(batch['planned_attempts'],1)
            self.assertEqual([r['case'] for r in batch['requests']],['operator-chair'])
            self.assertFalse(batch['requests'][0]['reused'])
            self.assertFalse((args.out/'desk').exists());self.assertFalse((args.out/'chandelier').exists())
            self.assertEqual(costs.summarize(costs.Ledger(args.cost_ledger))['sam_runtime']['attempted_requests'],1)

    def test_duplicate_or_inconsistent_subset_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            args=self.fixture(Path(tmp));manifest=runner.read(args.bundle/'manifest.json')
            manifest['requests']=[manifest['requests'][0],manifest['requests'][0]]
            runner.write(args.bundle/'manifest.json',manifest)
            with self.assertRaisesRegex(ValueError,'distinct subset'):runner.verify(args.bundle)
            manifest['requests']=manifest['requests'][:1];manifest['planned_attempts']=3
            runner.write(args.bundle/'manifest.json',manifest)
            with self.assertRaisesRegex(ValueError,'attempt count'):runner.verify(args.bundle)

    def test_real_wrapper_validate_only_never_loads_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);args=self.fixture(root);args.validate_only=True
            args.upstream.mkdir();(args.upstream/'notebook').mkdir();(args.upstream/'notebook/inference.py').write_text('# CPU validation fixture\n')
            args.checkpoint.write_text('test: true\n')
            wrapper=runner.wrapper_module(ROOT/'scripts/sam3d_objects/infer.py',root)
            with patch.object(runner,'wrapper_module',return_value=wrapper),patch.object(wrapper,'load_runtime',side_effect=AssertionError('No model loading')):
                runner.generate(args)
            report=runner.read(args.out/'batch.json');self.assertEqual(report['status'],'validated_only')
            self.assertEqual(len(report['requests']),3)
            for name in runner.CASES:self.assertFalse((args.out/name/'object.glb').exists())


if __name__=='__main__':unittest.main()
