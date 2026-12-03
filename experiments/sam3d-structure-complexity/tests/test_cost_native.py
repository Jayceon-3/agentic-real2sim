"""Native freeze rejects unreviewed, mismatched or visibly defective candidates."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec=importlib.util.spec_from_file_location('native_cost_test',Path(__file__).resolve().parents[1]/'cost_native.py')
n=importlib.util.module_from_spec(spec);spec.loader.exec_module(n)


class NativeFreezeTests(unittest.TestCase):
    def fixture(self,root):
        native=root/'B-native-001';review=root/'B-review-001'
        native.mkdir();review.mkdir();(root/'B-dispatch-002').mkdir()
        n.write(root/'B-dispatch-002/decision.json',dict(ready=False))
        generation=root/'B-generation-001/operator-chair';generation.mkdir(parents=True)
        (generation/'object.glb').write_bytes(b'fixture-not-real-glb')
        (native/'native-contact.png').write_bytes(b'fixture-sheet')
        (native/'native-inspection.blend').write_bytes(b'fixture-blend')
        images=[]
        for i in range(6):
            p=native/f'view-{i}.png';p.write_bytes(str(i).encode())
            images.append(dict(file=p.name,sha256=n.sha(p)))
        n.write(native/'technical-checks.json',dict(status='technical_checks_passed',images=images,
                source_glb_sha256=n.sha(generation/'object.glb'),
                blend=dict(file='native-inspection.blend',sha256=n.sha(native/'native-inspection.blend'))))
        n.write(native/'tool-receipt.json',dict(status='completed',contact_sheet_sha256=n.sha(native/'native-contact.png')))
        (native/'review-prompt.md').write_text('Synthetic review prompt')
        (review/'prompt.md').write_text('Synthetic review prompt')
        n.write(review/'decision.json',dict(review_complete=True,target_identity_matches=True,major_visible_defect=False))
        n.write(review/'usage-receipt.json',dict(status='completed',usage=dict(tokens=dict(total_tokens=12)),
                artifacts={'prompt.md':n.sha(review/'prompt.md')},command=['codex','exec','--image',str(native/'native-contact.png')]))

    def test_freeze_preserves_failed_dispatch_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.fixture(root);n.freeze(root)
            frozen=n.read(root/'B-native-assets-freeze.json')
            self.assertFalse(frozen['original_dispatch_gate_passed'])
            self.assertTrue(frozen['dispatch_deviation_preserved'])
            with self.assertRaises(FileExistsError):n.freeze(root)

    def test_rejects_geometry_mutation_bad_review_or_different_image(self):
        for failure in ['geometry','review','image','sheet']:
            with self.subTest(failure=failure),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);self.fixture(root)
                if failure=='geometry':(root/'B-generation-001/operator-chair/object.glb').write_bytes(b'changed')
                elif failure=='review':n.write(root/'B-review-001/decision.json',dict(review_complete=True,target_identity_matches=True,major_visible_defect=True))
                elif failure=='sheet':(root/'B-native-001/native-contact.png').write_bytes(b'changed')
                else:
                    path=root/'B-review-001/usage-receipt.json';r=n.read(path);r['command']=['codex','exec','--image','different.png'];n.write(path,r)
                with self.assertRaises(AssertionError):n.freeze(root)
                self.assertFalse((root/'B-native-assets-freeze.json').exists())

    def test_A_uses_same_gate_and_preserves_recovery_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.fixture(root)
            (root/'B-native-001').rename(root/'A-native-001')
            (root/'B-review-001').rename(root/'A-review-001')
            p=root/'A-review-001/usage-receipt.json';r=n.read(p)
            r['command']=['codex','exec','--image',str(root/'A-native-001/native-contact.png')];n.write(p,r)
            generation=root/'A-generation-001';generation.mkdir()
            (generation/'object.glb').write_bytes((root/'B-generation-001/operator-chair/object.glb').read_bytes())
            (generation/'asset.blend').write_bytes(b'original-editable-A')
            n.write(generation/'generation-receipt.json',dict(files={p.name:n.sha(p) for p in generation.iterdir()},external_recovery=dict(status='completed',support_normalization=True)))
            n.write(root/'B-native-assets-freeze.json',dict(status='original-B-freeze'))
            previous=n.sha(root/'B-native-assets-freeze.json')
            n.freeze(root,'A')
            frozen=n.read(root/'A-native-assets-freeze.json')
            self.assertEqual(frozen['condition'],'A')
            self.assertIsNone(frozen['seed'])
            self.assertTrue(frozen['external_recovery']['support_normalization'])
            self.assertEqual(n.sha(root/'B-native-assets-freeze.json'),previous)


if __name__=='__main__':unittest.main()
