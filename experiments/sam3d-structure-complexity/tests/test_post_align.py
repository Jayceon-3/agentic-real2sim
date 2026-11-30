"""Critical placement constraints: upright uniform transforms and support anchors."""
import importlib.util
from pathlib import Path
import sys
import unittest

import numpy as np

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
spec = importlib.util.spec_from_file_location('structure_post_align', HERE / 'post_align.py')
align = importlib.util.module_from_spec(spec)
spec.loader.exec_module(align)


class PlacementTests(unittest.TestCase):
    def test_floor_and_ceiling_use_opposite_bounds_under_uniform_transform(self):
        points = np.array([[1., -4., -2.], [3., -1., 5.], [-2., 1., 1.]])
        original = points.copy()
        for ceiling, anchor in [(False, .018), (True, 3.97)]:
            with self.subTest(ceiling=ceiling):
                matrix, scale, translation = align.placement_matrix(
                    points, [-1.2, 2.6, 73., np.log(1.2)], .9, anchor, ceiling)
                world = points @ matrix[:3, :3].T + translation
                actual = world[:, 2].max() if ceiling else world[:, 2].min()
                self.assertAlmostEqual(actual, anchor)
                self.assertTrue(np.allclose(matrix[:3, :3].T @ matrix[:3, :3], np.eye(3) * scale**2))
                self.assertGreater(np.linalg.det(matrix[:3, :3]), 0)
                self.assertTrue(np.array_equal(points, original))

    def test_frozen_ignore_region_does_not_count_as_false_positive_or_negative(self):
        truth = np.array([[True, False], [True, False]])
        prediction = np.array([[True, True], [False, True]])
        valid = np.array([[True, False], [True, False]])
        self.assertEqual(align.scores(prediction, truth, valid), .5)


if __name__ == '__main__':
    unittest.main()
