"""Analytic transform tests, independent of Blender and experiment artifacts."""

from pathlib import Path
import unittest

import numpy as np

from inject_errors import configurations, perturbation_matrix, reference_paths, verify_reference_paths


class PerturbationTests(unittest.TestCase):
    def test_requested_configurations_and_unique_ids(self):
        cases = configurations()
        self.assertEqual(len(cases),15)
        self.assertEqual(len({c["experiment_id"] for c in cases}),15)
        self.assertEqual(sum(c["is_identity"] for c in cases),3)
        for family, values in [("scale",[.8,.9,1.,1.1,1.2]),("translation_x",[-.2,-.1,0.,.1,.2]),("rotation_z",[-20.,-10.,0.,10.,20.])]:
            self.assertEqual([c["parameter"] for c in cases if c["family"]==family],values)

    def test_all_identity_matrices_exact(self):
        for family, value in [("scale",1.),("translation_x",0.),("rotation_z",0.)]:
            np.testing.assert_array_equal(perturbation_matrix(family,value,[.642,.918,0]),np.eye(4))

    def test_uniform_scale_about_documented_pivot(self):
        pivot = np.array([2.,3.,0.])
        transform = perturbation_matrix("scale",1.2,pivot)
        np.testing.assert_allclose(transform@np.r_[pivot,1],np.r_[pivot,1])
        point = np.array([3.,5.,4.,1.])
        np.testing.assert_allclose(transform@point,[3.2,5.4,4.8,1])

    def test_translation_is_world_x_and_uses_scene_units(self):
        transform = perturbation_matrix("translation_x",-.2,[7.,8.,9.])
        np.testing.assert_allclose(transform@[1,2,3,1],[.8,2,3,1])
        np.testing.assert_array_equal(transform[:3,:3],np.eye(3))
        self.assertEqual(next(c for c in configurations() if c["family"]=="translation_x")["parameter_units"],"Blender_scene_units")

    def test_rotation_is_vertical_and_positive_counterclockwise(self):
        transform = perturbation_matrix("rotation_z",90,[2.,3.,0.])
        np.testing.assert_allclose(transform@[3,3,4,1],[2,4,4,1],atol=1e-14)
        self.assertAlmostEqual(np.linalg.det(transform[:3,:3]),1)

    def test_six_points_receive_one_common_transform(self):
        points=np.array([[0,0,0],[1,0,0],[0,1,0],[1,1,0],[.5,.5,.6],[.2,.5,.5]])
        for config in configurations():
            transform=perturbation_matrix(config["family"],config["parameter"],[.5,.5,0])
            moved=np.c_[points,np.ones(6)]@transform.T
            ratio=config["parameter"] if config["family"]=="scale" else 1
            np.testing.assert_allclose(np.linalg.norm(moved[:,:3]-moved[0,:3],axis=1),
                                       ratio*np.linalg.norm(points-points[0],axis=1),atol=1e-12)

    def test_protocol_reference_paths_cannot_be_swapped(self):
        root=Path(__file__).parent/"fixture_only_not_created"
        for protocol in ["synthetic_controlled","real_source"]:
            verify_reference_paths(root,protocol,reference_paths(root,protocol))
        with self.assertRaisesRegex(ValueError,"must not be mixed"):
            verify_reference_paths(root,"real_source",reference_paths(root,"synthetic_controlled"))
        with self.assertRaises(ValueError):
            reference_paths(root,"ambiguous")

    def test_invalid_transforms_rejected(self):
        for family, value, pivot in [("scale",0,[0,0,0]),("scale",-1,[0,0,0]),("unknown",1,[0,0,0]),("scale",1,[0,0]),("scale",float("nan"),[0,0,0])]:
            with self.subTest(family=family,value=value),self.assertRaises(ValueError):
                perturbation_matrix(family,value,pivot)


if __name__=="__main__":
    unittest.main()
