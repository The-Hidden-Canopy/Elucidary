import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from verifier_lab.ingestion.common import Limits
from verifier_lab.service import Service,ServiceError

class InvestigationTests(unittest.TestCase):
    def test_history_is_append_only_revision_bound_and_persistent(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)/"repo";root.mkdir();ws=Path(tmp)/"ws"
            f=root/"maths.py";f.write_text("def area(w,h):\n    return w*h\n",encoding="utf-8")
            svc=Service(ws,limits=Limits(isolation="portable"))
            try:
                s=svc.repository_map(str(root),content_access="adult")
                ident="function:maths.py:area";args=(s["repo_id"],ident,s["scan_id"])
                self.assertEqual(svc.repository_inquiry_history(*args),[])
                a=svc.repository_record_inquiry(*args,0,"What does area compute?","Product of dimensions","open","Read the expression")
                self.assertEqual(a["revision"],1)
                with self.assertRaises(ServiceError): svc.repository_record_inquiry(*args,0,"Q","I","supported","R")
                first=svc.repository_inquiry_history(*args)[0]
                self.assertTrue(first["evidence"]["observations"])
                f.write_text("def area(w,h):\n    return w+h\n",encoding="utf-8")
                s2=svc.repository_map(str(root),content_access="adult")
                args2=(s2["repo_id"],ident,s2["scan_id"])
                self.assertTrue(svc.repository_inquiry_history(*args2)[0]["source_changed"])
                svc.repository_record_inquiry(*args2,1,"What does area compute?","Sum of dimensions","contradicted","New source revision")
                history=svc.repository_inquiry_history(*args2)
                self.assertEqual([h["revision"] for h in history],[1,2])
                self.assertEqual(history[0]["interpretation"],"Product of dimensions")
                self.assertFalse(history[1]["source_changed"])
                self.assertIn("not independently verified",history[1]["review_authority"])
            finally:svc.close()
            svc=Service(ws,limits=Limits(isolation="portable"))
            try:
                s=svc.repository_map(str(root),content_access="adult")
                self.assertEqual(len(svc.repository_inquiry_history(s["repo_id"],ident,s["scan_id"])),2)
                s=svc.repository_map(str(root),content_access="adult_reviewed")
                with self.assertRaises(ServiceError):svc.repository_inquiry_history(s["repo_id"],ident,s["scan_id"])
            finally:svc.close()
