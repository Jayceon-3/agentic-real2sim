"""Guard final-view selection, frozen candidates and undefined metric aggregation."""
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest

HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE))
spec=importlib.util.spec_from_file_location('three_object_evaluation',HERE/'evaluate.py')
evaluation=importlib.util.module_from_spec(spec)
spec.loader.exec_module(evaluation)


class EvaluationGuards(unittest.TestCase):
    def test_evaluation_frames_cannot_repeat_or_leak_alignment(self):
        case=dict(views=[dict(frame=1,role='generation'),dict(frame=2,role='alignment')]+
                        [dict(frame=f,role='evaluation') for f in [3,4,5]])
        self.assertEqual([v['frame'] for v in evaluation.evaluation_views(case)],[3,4,5])
        for frame in [2,3]:
            bad=dict(views=[dict(v) for v in case['views']])
            bad['views'][-1]['frame']=frame
            with self.assertRaises(ValueError):evaluation.evaluation_views(bad)

    def test_missing_precision_is_not_silently_dropped(self):
        self.assertIsNone(evaluation.complete_mean([.8,None,.6]))
        self.assertAlmostEqual(evaluation.complete_mean([.8,.7,.6]),.7)

    def test_changed_scene_is_rejected_after_candidate_freeze(self):
        with tempfile.TemporaryDirectory() as directory:
            folder=Path(directory)
            (folder/'placements').mkdir()
            candidates=[]
            for case in evaluation.CASES:
                scene=folder/(case+'.blend');scene.write_bytes(case.encode())
                placement=folder/'placements'/f'{case}.json';placement.write_text('{}')
                candidates.append(dict(case=case,scene=scene.name,scene_sha256=evaluation.digest(scene),
                                       placement_sha256=evaluation.digest(placement)))
            for name in ['summary.json','visual-review.json']:(folder/name).write_text('{}')
            record=dict(status='frozen',condition='A',source_freeze_sha256='source',candidates=candidates,
                        visual_review_sha256=evaluation.digest(folder/'visual-review.json'),
                        summary_sha256=evaluation.digest(folder/'summary.json'))
            evaluation.write(folder/'frozen-candidates.json',record)
            evaluation.checked_candidates(folder,'A','source')
            (folder/'desk.blend').write_bytes(b'edited after freeze')
            with self.assertRaisesRegex(ValueError,'Frozen scene changed'):
                evaluation.checked_candidates(folder,'A','source')

    def test_alignment_render_cannot_be_scored_as_evaluation(self):
        contract=dict(renderer_sha256='script',settings=dict(engine='CYCLES',device='CUDA',samples=32))
        case=dict(id='desk',views=[dict(frame=f) for f in [15,240,302]])
        report=dict(status='completed',role='evaluation',object='desk',label='B-seed-42',
                    scene_sha256='scene',lock_sha256='contract',script_sha256='script',engine='CYCLES',
                    device='CUDA',samples=32,views=[dict(frame=f) for f in [15,240,302]])
        evaluation.validate_render(report,contract,case,'B',dict(scene_sha256='scene'),'contract')
        report['role']='alignment'
        with self.assertRaises(ValueError):
            evaluation.validate_render(report,contract,case,'B',dict(scene_sha256='scene'),'contract')


if __name__=='__main__':unittest.main()
