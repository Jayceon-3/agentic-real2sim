"""Source-packet isolation and collection checks; no real authoring/model calls."""
import importlib.util
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('cost_a_test',Path(__file__).resolve().parents[1]/'cost_a.py')
a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a)


class AuthorPacketTests(unittest.TestCase):
    def fixture(self,root):
        packet=root/'b-inputs-001';source=packet/'operator-chair';source.mkdir(parents=True)
        for name in ['rgb.png','mask.png','input-metadata.json','shared-priors.json']:(source/name).write_bytes(b'source-fixture')
        a.write(packet/'manifest.json',dict(requests=[dict(case='operator-chair')],source_freeze_sha256='shared-fixture',
                files={'operator-chair/'+p.name:a.sha(p) for p in source.iterdir()}))
        a.write(root/'B-native-assets-freeze.json',dict(status='frozen_for_matched_evaluation'))
        blender=root/'blender';blender.write_bytes(b'not-an-executable-fixture')
        a.prepare(root,blender)
        return root/'A-task-001'

    def test_packet_has_only_source_and_generic_helpers_and_does_not_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);task=self.fixture(root)
            self.assertEqual(set(p.name for p in task.iterdir()),{'rgb.png','mask.png','input-metadata.json','shared-priors.json','run_build.py','AGENTS.md','task.json'})
            with self.assertRaises(FileExistsError):a.prepare(root,root/'blender')

    def finish_fixture(self,root,task):
        selected=task/'builds/attempt-001';selected.mkdir(parents=True)
        (selected/'object.glb').write_bytes(struct.pack('<4sII',b'glTF',2,12))
        for name in ['asset.blend','build_snapshot.py','blender.log']:(selected/name).write_bytes(b'fixture')
        a.write(selected/'build-receipt.json',dict(status='completed'))
        author=root/'A-author-001';author.mkdir()
        (author/'prompt.md').write_bytes((root/'A-author-prompt.md').read_bytes())
        a.write(author/'decision.json',dict(status='completed',selected_attempt='builds/attempt-001',native_front='-Y'))
        command=['codex','exec','--model','fixture-model','-c','model_reasoning_effort="high"']
        a.write(author/'usage-receipt.json',dict(status='completed',usage=dict(tokens=dict(total_tokens=1)),wall_seconds=12,
                artifacts={'prompt.md':a.sha(author/'prompt.md')},command=command))
        (root/'B-dispatch-002').mkdir();a.write(root/'B-dispatch-002/usage-receipt.json',dict(command=command))

    def test_collect_binds_source_and_usage_and_stops_before_native_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);task=self.fixture(root);self.finish_fixture(root,task);a.collect(root)
            receipt=a.read(root/'A-generation-001/generation-receipt.json')
            self.assertEqual(receipt['status'],'generated_pending_matched_native_review')
            self.assertFalse((root/'A-native-assets-freeze.json').exists())

    def test_changed_source_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);task=self.fixture(root);self.finish_fixture(root,task)
            (task/'rgb.png').write_bytes(b'changed')
            with self.assertRaises(AssertionError):a.collect(root)
            self.assertFalse((root/'A-generation-001').exists())

    def test_collect_named_retry_preserves_failed_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);task=self.fixture(root);self.finish_fixture(root,task)
            (root/'A-author-001').rename(root/'A-author-002')
            (root/'A-author-001').mkdir()
            a.write(root/'A-author-001/usage-receipt.json',dict(status='interrupted_or_failed',usage=None))
            a.collect(root,'A-author-002')
            self.assertEqual(a.read(root/'A-generation-001/generation-receipt.json')['author_run'],'A-author-002')
            self.assertEqual(a.read(root/'A-author-001/usage-receipt.json')['status'],'interrupted_or_failed')

    def test_unchanged_code_can_be_recovered_without_rewriting_failed_decision(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);task=self.fixture(root);self.finish_fixture(root,task)
            (task/'build.py').write_bytes((task/'builds/attempt-001/build_snapshot.py').read_bytes())
            decision=root/'A-author-001/decision.json';d=a.read(decision)
            d.update(status='failed',limitations=['WSL executable launch failed'])
            a.write(decision,d);original=a.sha(decision)
            def fake_build(*args,**kwargs):
                selected=task/'builds/attempt-002';selected.mkdir()
                for name in ['object.glb','asset.blend','build_snapshot.py','build-receipt.json','blender.log']:
                    (selected/name).write_bytes((task/'builds/attempt-001'/name).read_bytes())
            with patch.object(a.subprocess,'run',side_effect=fake_build):
                a.recover(root,'A-author-001','A-recovery-001')
            a.collect(root,'A-author-001','A-recovery-001')
            self.assertEqual(a.sha(decision),original)
            result=a.read(root/'A-generation-001/generation-receipt.json')
            self.assertEqual(result['selected_attempt'],'builds/attempt-002')
            self.assertTrue(result['external_recovery']['original_authoring_failed'])
            self.assertFalse(result['external_recovery']['llm_invoked_by_recovery'])


if __name__=='__main__':unittest.main()
