import unittest
from verifier_lab.operator_context import OperatorContext

class ProfileTests(unittest.TestCase):
    def test_language_specific_level(self):
        p=OperatorContext.create("advanced","Python, C++, python","review evidence","concise")
        self.assertEqual(p.languages,("python","cpp"))
        self.assertEqual(p.level("python"),"technical")
        self.assertEqual(p.level("rust"),"explore")
        self.assertEqual(p.guidance("rust")["language_familiarity"],"not declared")
    def test_novice_and_goals(self):
        p=OperatorContext.create("novice","","interpret measurements","worked examples")
        self.assertEqual(p.level("javascript"),"beginner")
        self.assertIn("measurements",p.guidance()["guidance"][0])
    def test_invalid_context(self):
        with self.assertRaises(ValueError): OperatorContext.create("expert","","learn syntax","concise")
        with self.assertRaises(ValueError): OperatorContext.create("novice","unknown","learn syntax","concise")

    def test_controller_uses_language_context_without_sending_profile(self):
        from verifier_lab.elucidary_desktop import DesktopController
        from unittest.mock import Mock
        svc=Mock()
        svc.repository_explain.return_value={"facts":[]}
        ctl=DesktopController(svc)
        ctl.data={"repo_id":"r","scan_id":"s"}
        ctl.selected="f"
        ctl.nodes={"f":{"language":"rust"}}
        ctl.operator_context=OperatorContext.create("advanced","Python","review evidence","concise")
        result=ctl.explain("inquiry","technical")
        svc.repository_explain.assert_called_once_with("r","f","inquiry","explore","s",use_local_assistant=False)
        self.assertEqual(result["operator_context"]["goal"],"review evidence")
