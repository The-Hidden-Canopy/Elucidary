import json
import unittest
from verifier_lab.repository_workload import analyze_receipt, format_report

def receipt(*rows):
    return json.dumps({"schema":"elucidary.workload.v1","rows":rows}).encode()
def row(run="a",revision="r1",operation="thumbnail",input_id="sample",output_id="preview",context="tutorial",duration_ns=100):
    return locals()

class WorkloadTests(unittest.TestCase):
    def test_repeat_vs_independent_trials(self):
        for inputs,kind in [([row(),row(duration_ns=200)],"repeated_within_run"),
                            ([row(),row(run="b",duration_ns=200)],"matched_repeat_across_runs"),
                            ([row(),row(output_id="other")],"different_reported_outputs")]:
            r=analyze_receipt(receipt(*inputs))
            self.assertEqual(r["findings"][0]["classification"],kind)
            self.assertIn("not elapsed wall time",format_report(r))
        r=analyze_receipt(receipt(row(),row(duration_ns=200)))
        self.assertEqual(r["findings"][0]["median_duration_ns"],150)
        self.assertEqual(r["findings"][0]["row_numbers"],[1,2])
    def test_revision_and_context_isolate(self):
        self.assertEqual(analyze_receipt(receipt(row(),row(revision="r2"),row(context="other")))["findings"],[])
    def test_invalid_receipt(self):
        for raw in [receipt(row(duration_ns=-2)),receipt(row(duration_ns=True)),b'{"schema":"elucidary.workload.v1","schema":"x","rows":[]}']:
            with self.assertRaises(ValueError): analyze_receipt(raw)
