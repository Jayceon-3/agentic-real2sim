"""Exercise CLI usage parsing/capture with synthetic processes, without model calls."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPT=Path(__file__).resolve().parents[1]/'sam3d_objects/codex_usage.py'
spec=importlib.util.spec_from_file_location('codex_task_usage_test',SCRIPT)
usage=importlib.util.module_from_spec(spec);spec.loader.exec_module(usage)


class UsageTests(unittest.TestCase):
    def test_subsets_are_not_added_to_total_and_api_count_is_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            events=Path(tmp)/'events.jsonl'
            events.write_text(json.dumps(dict(type='turn.completed',usage=dict(input_tokens=100,output_tokens=20,
                              cached_input_tokens=80,reasoning_output_tokens=10)))+'\n')
            result=usage.extract(events)
            self.assertEqual(result['tokens']['total_tokens'],120)
            self.assertIsNone(result['api_call_count'])
            self.assertEqual(result['unit'],'codex_cli_turn_summary')

    def test_missing_failed_and_multiple_turn_usage_are_not_zero_or_summed(self):
        for rows in [[],[dict(type='turn.failed')],[dict(type='turn.completed')],
                     [dict(type='turn.completed',usage=dict(input_tokens=1,output_tokens=1))]*2]:
            with self.subTest(rows=rows),tempfile.TemporaryDirectory() as tmp:
                events=Path(tmp)/'events.jsonl'
                events.write_text(''.join(json.dumps(r)+'\n' for r in rows))
                with self.assertRaises(ValueError):usage.extract(events)

    def test_capture_keeps_raw_stream_prompt_wall_time_and_failure_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);prompt=root/'prompt.md';prompt.write_text('Synthetic task, not a model request.\n')
            fake=root/'fake.py'
            fake.write_text('import json,sys\nsys.stdin.read()\nprint(json.dumps({"type":"turn.completed","usage":{"input_tokens":10,"output_tokens":2}}))\n')
            result=usage.capture(root/'success',prompt,'B-dispatch',[sys.executable,str(fake),'exec','--json'])
            self.assertEqual(result['usage']['tokens']['total_tokens'],12)
            self.assertGreater(result['wall_seconds'],0)
            self.assertTrue((root/'success/events.jsonl').is_file())
            fake.write_text('import sys\nsys.exit(1)\n')
            with self.assertRaises(ValueError):usage.capture(root/'failed',prompt,'B-dispatch',[sys.executable,str(fake),'exec','--json'])
            failure=json.loads((root/'failed/usage-receipt.json').read_text())
            self.assertEqual(failure['status'],'command_failed')
            self.assertIsNone(failure['usage'])


if __name__=='__main__':unittest.main()
