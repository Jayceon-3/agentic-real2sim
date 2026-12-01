"""A input guards: native assets stay frozen and target identities remain paired."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

HERE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('structure_post_common_guard', HERE / 'post_common.py')
common = importlib.util.module_from_spec(spec)
spec.loader.exec_module(common)


class NativeInputTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.lock = dict(cases=[], files={})
        self.config = dict(freeze_sha256='shared-source-hash', artifacts={})
        records = []
        for identity in common.CASES:
            folder = self.root / identity
            folder.mkdir()
            target = 'target/' + identity
            self.lock['cases'].append(dict(id=identity, target_id=target,
                                          views=[dict(role='generation', image=identity+'/rgb', mask=identity+'/mask')]))
            record = dict(case=identity, object_id=target)
            self.config['artifacts'][identity] = {}
            for name, field in [('asset.blend', 'asset'), ('object.glb', 'glb'), ('geometry.npz', 'geometry'),
                                ('visual-review.json', 'review'), ('validation.json', 'validation')]:
                (folder / name).write_bytes((identity+name).encode())
                record[field+'_sha256'] = common.digest(folder / name)
                self.config['artifacts'][identity][name] = common.digest(folder / name)
            inputs = self.root / 'inputs' / identity
            inputs.mkdir(parents=True)
            for name, field in [('rgb.png', 'rgb'), ('mask.png', 'mask')]:
                (inputs / name).write_bytes((identity+field).encode())
                self.lock['files'][identity+'/'+field] = common.digest(inputs / name)
            records.append(record)
        common.write(self.root / 'run.json', dict(input_hashes={}))
        common.write(self.root / 'validation.json', dict(status='passed'))
        common.write(self.root / 'roundtrip-vertex-check.json', dict(status='passed'))
        self.native = dict(condition='A', status='frozen', source_freeze_sha256=self.config['freeze_sha256'],
                           assets=records, room_imported=False, run_sha256=common.digest(self.root / 'run.json'),
                           validation_sha256=common.digest(self.root / 'validation.json'),
                           roundtrip_check_sha256=common.digest(self.root / 'roundtrip-vertex-check.json'))
        self.seal()

    def tearDown(self):
        self.temp.cleanup()

    def seal(self):
        common.write(self.root / 'native-assets-freeze.json', self.native)
        self.config['native_freeze_sha256'] = common.digest(self.root / 'native-assets-freeze.json')

    def test_valid_native_a_needs_no_sam_request_or_batch(self):
        common.verify_native_assets(self.root, self.config, self.lock)

    def test_changed_editable_asset_rejected(self):
        (self.root / 'desk/asset.blend').write_bytes(b'changed native geometry')
        with self.assertRaisesRegex(ValueError, 'native asset changed'):
            common.verify_native_assets(self.root, self.config, self.lock)

    def test_same_hash_binding_cannot_pair_wrong_target(self):
        self.native['assets'][0]['object_id'] = 'another/target'
        self.seal()
        with self.assertRaisesRegex(ValueError, 'target identity mismatch'):
            common.verify_native_assets(self.root, self.config, self.lock)


if __name__ == '__main__':
    unittest.main()
