"""Reject evaluation frame substitution and changed frozen evidence."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cost_evaluate import selected_views, checked_hashes, sha


class CostEvaluationGuards(unittest.TestCase):
    def test_only_reviewed_fixed_frames_are_eligible(self):
        case = dict(views=[dict(frame=f, role='evaluation', reviewed=True) for f in [45, 240, 302]])
        self.assertEqual([v['frame'] for v in selected_views(case)], [45, 240, 302])
        case['views'][0]['frame'] = 30
        with self.assertRaises(ValueError): selected_views(case)
        case['views'][0]['frame'] = 45
        case['views'][0]['reviewed'] = False
        with self.assertRaises(ValueError): selected_views(case)

    def test_changed_evidence_and_path_escape_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            file = base / 'scene.blend'
            file.write_bytes(b'frozen fixture')
            files = {'scene.blend': sha(file)}
            checked_hashes(base, files)
            file.write_bytes(b'changed fixture')
            with self.assertRaises(ValueError): checked_hashes(base, files)
            with self.assertRaises(ValueError): checked_hashes(base, {'../outside': 'invalid'})


if __name__ == '__main__': unittest.main()
