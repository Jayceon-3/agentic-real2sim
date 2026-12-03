"""Verify a support adapter retains construction/export and actual bounds checks."""
import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location('support_adapter_test',Path(__file__).resolve().parents[1]/'cost_a_support.py')
s=importlib.util.module_from_spec(spec);spec.loader.exec_module(s)


class SupportTests(unittest.TestCase):
    def test_only_inserts_root_translation_and_original_bounds_recheck(self):
        prefix='root = make_chair()\n'
        checks=s.START+'\nminimum = actual_bounds(root)\nmaximum = actual_max(root)\n'
        tail=s.ASSERT+'\n    raise ValueError("support")\nexport_asset(root)\n'
        original=prefix+checks+tail
        result=s.patched(original,-.02)
        self.assertTrue(result.startswith(prefix+checks))
        self.assertTrue(result.endswith(tail))
        self.assertEqual(result.count(checks),2)
        self.assertIn('root.location.z += -0.02',result)
        self.assertEqual(result.count('make_chair()'),1)
        self.assertEqual(result.count('export_asset(root)'),1)

    def test_unknown_or_duplicate_guard_is_rejected(self):
        for source in ['different builder',s.START+'\n'+s.ASSERT+'\n'+s.ASSERT]:
            with self.subTest(source=source),self.assertRaises(AssertionError):s.patched(source,-.02)


if __name__=='__main__':unittest.main()
