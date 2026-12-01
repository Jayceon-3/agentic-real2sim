"""Detection accounting, duplicate controls, and conservative feedback contracts."""

import copy
import json
from pathlib import Path
import unittest

import numpy as np
from jsonschema import Draft202012Validator, ValidationError

from analyze_failures import (SCHEMA, confusion, deduplicate_experiments, feedback_record,
                              metrics_for_scope, threshold_analysis, threshold_prediction)
from inject_errors import ROOT, digest
from score_iou import score_masks


def toy_case(identifier="control", changed=False):
    reference=np.zeros((4,4),dtype=bool)
    reference[0:2,0:2]=True
    rendered=np.zeros_like(reference)
    rendered[1:3,1:3]=True
    if not changed:
        rendered=reference.copy()
    measurements=[{"frame_id":frame,**score_masks(reference,rendered)} for frame in [0,193]]
    matrix=np.eye(4)
    if changed:
        matrix[0,3]=.1 if identifier!="change2" else .2
    return {"experiment_id":identifier,"is_identity":not changed,"world_delta_matrix":matrix.tolist(),
            "family":"translation_x","parameter":float(matrix[0,3]),"parameter_units":"Blender_scene_units",
            "case_id":identifier,"source_experiment_ids":[identifier],
            "changed_pixels_vs_baseline":{"0":0 if not changed else 6,"193":0 if not changed else 6},
            "protocols":{p:{"per_view":copy.deepcopy(measurements)} for p in ["synthetic_controlled","real_source"]}}


class FailureAnalysisTests(unittest.TestCase):
    def setUp(self):
        self.schema=json.loads(SCHEMA.read_text())
        self.validator=Draft202012Validator(self.schema)

    def validate_record(self,record):
        document={"schema_version":1,"analysis_scope":"development_only","object_id":"desk_front_1","records":[record]}
        self.validator.validate(document)

    def test_confusion_counts_and_undefined_precision(self):
        m=confusion([True,False,True,False],[True,True,False,False])
        self.assertEqual([m[k] for k in ["true_positives","false_positives","true_negatives","false_negatives"]],[1,1,1,1])
        self.assertEqual(m["precision"],.5);self.assertEqual(m["recall"],.5)
        self.assertIsNone(confusion([True,False],[False,False])["precision"])
        with self.assertRaises(ValueError): confusion([True],[])

    def test_strict_threshold_boundary_and_nonfinite_rejection(self):
        self.assertFalse(threshold_prediction(.9,"less_than",.9))
        self.assertTrue(threshold_prediction(.899,"less_than",.9))
        self.assertFalse(threshold_prediction(.05,"greater_than",.05))
        with self.assertRaises(ValueError):threshold_prediction(float("nan"),"less_than",.9)

    def test_duplicate_identity_controls_count_once(self):
        controls=[toy_case(name) for name in ["scale_zero","translation_zero","rotation_zero"]]
        unique=deduplicate_experiments([*controls,toy_case("change1",True),toy_case("change2",True)])
        self.assertEqual(len(unique),3)
        self.assertEqual(len(unique[0]["source_experiment_ids"]),3)
        self.assertEqual(sum(c["is_identity"] for c in unique),1)
        choices=threshold_analysis(unique)
        row=next(r for r in choices if r["scope"]=="aggregate" and r["feature"]=="iou" and r["threshold"]==.9)
        self.assertEqual((row["true_positives"],row["true_negatives"],row["sample_count"]),(2,1,3))

    def test_inconsistent_identity_labels_or_measurements_rejected(self):
        wrong=toy_case("wrong",True);wrong["is_identity"]=True
        with self.assertRaisesRegex(ValueError,"label disagrees"):
            deduplicate_experiments([toy_case(),wrong])
        wrong=toy_case("wrong");wrong["protocols"]["real_source"]["per_view"][0]["silhouette_iou"]=.5
        with self.assertRaisesRegex(ValueError,"inconsistent"):
            deduplicate_experiments([toy_case(),wrong])

    def test_synthetic_status_is_scoped_to_difference_detection(self):
        for changed,expected in [(False,"pass"),(True,"fail")]:
            record=feedback_record(toy_case(changed=changed),"synthetic_controlled")
            self.assertEqual(record["failure_status"],expected)
            self.assertFalse(record["decision_policy"]["deployable"])
            self.assertIsNone(record["causal_attribution"]["error_type"])
            self.validate_record(record)

    def test_real_quality_remains_uncertain_even_at_perfect_iou(self):
        record=feedback_record(toy_case(),"real_source")
        self.assertEqual(record["metrics"]["aggregate"]["equal_view_mean_iou"],1)
        self.assertEqual(record["failure_status"],"uncertain")
        self.assertIsNone(record["decision_policy"]["threshold"])
        self.validate_record(record)
        record["failure_status"]="pass"
        with self.assertRaises(ValidationError):self.validate_record(record)

    def test_invalid_inputs_are_uncertain_and_not_geometric_failures(self):
        record=feedback_record(toy_case(changed=True),"synthetic_controlled",inputs_valid=False)
        self.assertEqual(record["failure_status"],"uncertain")
        self.assertEqual(record["input_validity"]["status"],"invalid")
        self.assertIsNone(record["metrics"]["aggregate"])
        self.validate_record(record)
        record["failure_status"]="fail"
        with self.assertRaises(ValidationError):self.validate_record(record)

    def test_uncalibrated_confidence_and_causal_labels_forbidden(self):
        record=feedback_record(toy_case(changed=True),"synthetic_controlled")
        self.assertIsNone(record["reliability"]["confidence_probability"])
        record["reliability"]["confidence_probability"]=.99
        with self.assertRaises(ValidationError):self.validate_record(record)
        record=feedback_record(toy_case(changed=True),"synthetic_controlled")
        record["causal_attribution"]["error_type"]="scale_mismatch"
        with self.assertRaises(ValidationError):self.validate_record(record)

    def test_feedback_does_not_use_oracle_error_type_as_decision_input(self):
        case=toy_case(changed=True)
        before=feedback_record(case,"synthetic_controlled")
        case["family"]="rotation_z";case["parameter"]=999;case["is_identity"]=True
        after=feedback_record(case,"synthetic_controlled")
        self.assertEqual(before,after)

    def test_mean_area_ratio_can_hide_opposing_view_responses(self):
        case=toy_case(changed=True)
        views=case["protocols"]["synthetic_controlled"]["per_view"]
        views[0]["area_ratio"]=.8;views[1]["area_ratio"]=1.2
        metrics=metrics_for_scope(case["protocols"]["synthetic_controlled"],"aggregate")
        self.assertEqual(metrics["absolute_mean_area_ratio_error"],0)
        self.assertAlmostEqual(metrics["mean_absolute_area_ratio_error"],.2)


class ActualFailureAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out=ROOT/"failure_analysis"
        if not (cls.out/"analysis.json").exists():
            raise unittest.SkipTest("Execute analyze_failures.py before checking actual artifacts")
        cls.analysis=json.loads((cls.out/"analysis.json").read_text())

    def test_actual_dataset_counts_and_schema_valid_feedback(self):
        r=self.analysis
        self.assertEqual((r["unique_geometry_count"],r["synthetic_positive_count"],r["synthetic_unique_negative_count"]),(13,12,1))
        feedback=json.loads((self.out/"feedback.json").read_text())
        Draft202012Validator(json.loads(SCHEMA.read_text())).validate(feedback)
        self.assertEqual(len(feedback["records"]),26)
        synthetic=[f for f in feedback["records"] if f["evaluation_target"]=="synthetic_geometry_difference"]
        real=[f for f in feedback["records"] if f["evaluation_target"]=="real_source_acceptability"]
        self.assertEqual(sum(f["failure_status"]=="fail" for f in synthetic),12)
        self.assertTrue(all(f["failure_status"]=="uncertain" for f in real))
        self.assertIsNone(r["real_quality_confusion_matrix"])
        self.assertIsNone(r["held_out_evaluation"])

    def test_actual_development_threshold_results(self):
        candidates=self.analysis["illustrative_operating_points"]
        mean=next(r for r in candidates if r["scope"]=="aggregate" and r["feature"]=="iou")
        first=next(r for r in candidates if r["scope"]==0)
        self.assertEqual([mean[k] for k in ["true_positives","false_positives","true_negatives","false_negatives"]],[12,0,1,0])
        self.assertEqual([first[k] for k in ["true_positives","false_positives","true_negatives","false_negatives"]],[11,0,1,1])
        self.assertEqual(first["false_negative_case_ids"],["translation_x_m0p100"])

    def test_all_previous_experiments_untouched(self):
        integrity=json.loads((self.out/"input_integrity.json").read_text())
        self.assertTrue(integrity["original_experiments_preserved"])
        for path,expected in integrity["prior_file_sha256"].items():
            self.assertEqual(digest(path),expected,path)


if __name__=="__main__":
    unittest.main()
