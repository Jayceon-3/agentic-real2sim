"""Keep observed task usage distinct from missing usage and nested timing totals."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cost_summary import token_totals, asset_components


class CostSummaryTests(unittest.TestCase):
    def test_subsets_and_unknown_usage_are_not_added_as_extra_tokens_or_zero(self):
        known = dict(usage=dict(tokens=dict(input_tokens=100, cached_input_tokens=80,
                     output_tokens=20, reasoning_output_tokens=10, total_tokens=120)))
        result = token_totals([known, dict(usage=None)])
        self.assertEqual(result['observed']['total_tokens'], 120)
        self.assertEqual(result['missing_usage_tasks'], 1)
        self.assertFalse(result['all_listed_tasks_have_usage'])
        self.assertIsNone(token_totals([dict(usage=None)])['observed']['total_tokens'])

    def test_invalid_inclusive_total_is_rejected(self):
        bad = dict(usage=dict(tokens=dict(input_tokens=100, output_tokens=20, total_tokens=200)))
        with self.assertRaises(ValueError): token_totals([bad])

    def test_explicit_parent_components_do_not_readd_nested_diagnostics(self):
        names = ['A-author-001','A-author-002','A-recovery-001','A-support-review-001',
                 'A-support-recovery-001','A-native-001','A-review-001','B-dispatch-001',
                 'B-dispatch-002','B-generation-001','B-native-001','B-review-001']
        values = {name:1 for name in names}
        values.update(accounted_active_seconds=400, B_startup_seconds=200, nested_Blender_seconds=100)
        self.assertEqual(asset_components(values), dict(A=7, B=5))


if __name__ == '__main__': unittest.main()
