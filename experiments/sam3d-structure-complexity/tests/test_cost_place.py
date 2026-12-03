"""Guard single-chair placement input roles and immutable source identities."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('cost_place_test',Path(__file__).resolve().parents[1]/'cost_place.py')
p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)


class PlacementContractTests(unittest.TestCase):
    def test_exact_two_alignment_frames_required(self):
        views=[dict(role='alignment',frame=30),dict(role='alignment',frame=270)]
        self.assertEqual(p.checked_views(dict(views=views)),views)
        for bad in [[views[0]],views[::-1],[views[0],views[0]]]:
            with self.assertRaises(ValueError):p.checked_views(dict(views=bad))

    def test_validation_rejects_mutation_and_evaluation_role(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);run=root/'run';run.mkdir();source=root/'source';source.write_bytes(b'fixture')
            config=dict(inputs={'source':p.sha(source)},freeze='frozen',generation='generated',
                        case=dict(views=[dict(role='alignment',frame=30),dict(role='alignment',frame=270)]))
            p.write(run/'run.json',config)
            with patch.object(p,'ROOT',root):
                p.validate(run)
                source.write_bytes(b'changed')
                with self.assertRaisesRegex(ValueError,'Changed placement input'):p.validate(run)
                source.write_bytes(b'fixture');config['case']['views'].append(dict(role='evaluation',frame=45))
                p.write(run/'run.json',config)
                with self.assertRaisesRegex(ValueError,'Non-alignment'):p.validate(run)


if __name__=='__main__':unittest.main()
