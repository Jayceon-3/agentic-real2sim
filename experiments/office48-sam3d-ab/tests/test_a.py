"""Regression checks for A normalization, freeze identity and run accounting."""
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
from a_common import digest, read, validate_freeze, world_delta, write
import a


class ATests(unittest.TestCase):
    def test_original_world_normalization_round_trip_and_similarity(self):
        from scipy.spatial.transform import Rotation
        normal = np.eye(4)
        normal[:3, :3] = Rotation.from_euler('z', 90, degrees=True).as_matrix()
        center = np.array([-.2, 2.3, .5])
        normal[:3, 3] = -normal[:3, :3] @ center
        # A chair's native -90 degree prior recovers its authored world geometry.
        placement = dict(scale=[1, 1, 1], rotation_euler_xyz_deg=[0, 0, -90], translation_m=center.tolist())
        np.testing.assert_allclose(world_delta(placement, normal), np.eye(4), atol=1e-14)
        placement['scale'] = [1.2] * 3
        matrix = world_delta(placement, normal)
        np.testing.assert_allclose(matrix[:3, :3].T @ matrix[:3, :3], np.eye(3)*1.44, atol=1e-14)
        placement['scale'] = [1, 2, 1]
        with self.assertRaises(ValueError):
            world_delta(placement, normal)

    def test_freeze_binds_both_scenes_placements_and_review(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            lock = root / 'lock.json'
            write(lock, dict(files={}, resources={}))
            write(root / 'run.json', dict(lock=str(lock), lock_sha256=digest(lock)))
            records = []
            for name in ['cabinet', 'chair']:
                record = dict(object=name)
                for key in ['scene', 'placement', 'build_report', 'review']:
                    path = root / (name + '-' + key)
                    path.write_text('fixture')
                    record[key] = path.name
                    record[key + '_sha256'] = digest(path)
                records.append(record)
            write(root / 'frozen-candidates.json', dict(condition='A', lock_sha256=digest(lock), candidates=records))
            validate_freeze(root)
            (root / records[0]['scene']).write_text('changed')
            with self.assertRaisesRegex(ValueError, 'Frozen artifact changed'):
                validate_freeze(root)

    def test_freeze_rejects_duplicate_targets(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            lock = root / 'lock.json'
            write(lock, dict(files={}, resources={}))
            write(root / 'run.json', dict(lock=str(lock), lock_sha256=digest(lock)))
            write(root / 'frozen-candidates.json', dict(condition='A', lock_sha256=digest(lock),
                  candidates=[dict(object='cabinet'), dict(object='cabinet')]))
            with self.assertRaisesRegex(ValueError, 'both A targets'):
                validate_freeze(root)

    def test_summary_fixed_A_is_one_run_with_no_sample_deviation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            paths = []
            for label, value in [('A-run-1', .6), ('B-seed-42', .7), ('B-seed-43', .8), ('B-seed-44', .9)]:
                path = root / (label + '.json')
                write(path, dict(object='chair', label=label, role='evaluation', lock_sha256='same', mean_iou=value))
                paths.append(path)
            from types import SimpleNamespace
            a.scoring.summarize(SimpleNamespace(scores=paths, out=root / 'summary', a_runs=1))
            groups = read(root / 'summary/summary.json')['groups']
            self.assertEqual(groups[0]['planned_runs'], 1)
            self.assertIsNone(groups[0]['sample_std_iou'])
            self.assertEqual(groups[1]['planned_runs'], 3)
            self.assertAlmostEqual(groups[1]['mean_iou'] - groups[0]['mean_iou'], .2)


if __name__ == '__main__':
    unittest.main()
