import tempfile
import unittest
from pathlib import Path
from verifier_lab.repository_map import parse_python
from verifier_lab.repository_learning import explain_with_provider
from verifier_lab.service import Service, ServiceError
from verifier_lab.ingestion.common import Limits

class InquiryTests(unittest.TestCase):
    def test_arithmetic_inquiry(self):
        n=next(x for x in parse_python(b"def area(w, h):\n    return w * h\n","maths.py")["nodes"] if x["kind"]=="function")
        r=explain_with_provider(n,[],"inquiry","technical")
        self.assertTrue(any("w * h" in f and "h, w" in f for f in r["facts"]))
        self.assertTrue(any("Actual input values" in f for f in r["facts"]))
        self.assertTrue(any(c["line"]==2 for c in r["citations"]))
        ex=r["inquiry"]["examples"][0]
        self.assertEqual([c["mathematical_result"] for c in ex["cases"]],[4,6])
        self.assertEqual(ex["changed_input"],"h")
        self.assertIn("not execution",ex["limitation"])
    def test_analogy_question_requires_counterexample(self):
        n=next(x for x in parse_python(b"def area(w, h):\n    return w * h\n","maths.py")["nodes"] if x["kind"]=="function")
        r=explain_with_provider(n,[],"inquiry","technical")
        q=next(q for q in r["inquiry"]["questions"] if "analogy" in q["question"])
        self.assertIn("assumptions",q["needed"])
        self.assertIn("counterexample",q["needed"])
        self.assertIn("does not establish",q["needed"])
    def test_no_inference_on_call(self):
        n=next(x for x in parse_python(b"def area(w, h):\n    return calculate(w,h)\n","maths.py")["nodes"] if x["kind"]=="function")
        r=explain_with_provider(n,[],"inquiry","technical")
        self.assertFalse(any("For ordinary integer inputs" in f for f in r["facts"]))
    def test_service_and_scan_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"repo"; root.mkdir()
            (root/"m.py").write_text("def price(n):\n    return n * 3\n",encoding="utf-8")
            svc=Service(Path(tmp)/"ws",limits=Limits(isolation="portable"))
            try:
                s=svc.repository_map(str(root))
                args=(s["repo_id"],"function:m.py:price","inquiry","explore",s["scan_id"])
                r=svc.repository_explain(*args)
                self.assertTrue(any("n * 3" in f for f in r["facts"]))
                (root/"m.py").write_text("def price(n):\n    return n * 4\n",encoding="utf-8")
                svc.repository_map(str(root))
                with self.assertRaises(ServiceError): svc.repository_explain(*args)
            finally: svc.close()
