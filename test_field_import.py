"""Synthetic-only format/guardrail tests for the school field-import path."""
import io
import unittest
from pathlib import Path
from streamlit.testing.v1 import AppTest
from field_import import preview_field_import
from optimize_ui import audit_template,demo_audit_rows
from optimize_engine import opportunities

HEADER=audit_template()
def fixture(record="synthetic-fixture-1",source="field",note="Synthetic test evidence",mass="2.5"):
    return (HEADER+f"{record},Synthetic unit test site,2027-01-04,Cafeteria,Trash,Accepted bottles,Plastic,{mass},Recycling,{note},{source},\n").encode()

class TestFieldImport(unittest.TestCase):
    def test_verified_import(self):
        rows,stats,count=preview_field_import(fixture(),[])
        self.assertEqual(count,1)
        self.assertAlmostEqual(stats["eligible_kg"],2.5)
        self.assertAlmostEqual(opportunities(rows)[1]["eligible_kg"],2.5)
    def test_unverified_not_eligible(self):
        rows,stats,count=preview_field_import(fixture(note=""),[])
        self.assertEqual(stats["eligible_kg"],0)
        self.assertEqual(stats["unverified_kg"],2.5)
    def test_empty_id_and_duplicate_rejected(self):
        with self.assertRaises(ValueError):preview_field_import(fixture(record=""),[])
        rows,_,_=preview_field_import(fixture(),[])
        with self.assertRaises(ValueError):preview_field_import(fixture(),rows)
        self.assertEqual(len(rows),1)
    def test_demo_cannot_mix_or_be_imported(self):
        with self.assertRaises(ValueError):preview_field_import(fixture(source="demo"),[])
        with self.assertRaises(ValueError):preview_field_import(fixture(),demo_audit_rows())
        rows,_,_=preview_field_import(fixture(),demo_audit_rows(),True)
        self.assertEqual(len(rows),1)
    def test_app_has_real_field_upload(self):
        a=AppTest.from_file(str(Path(__file__).with_name("app.py")),default_timeout=60).run()
        self.assertFalse(a.exception)
        upload=next(x for x in a.get("file_uploader") if x.label=="Measured field-audit CSV")
        upload.upload("synthetic_test.csv",fixture(),mime_type="text/csv").run()
        self.assertFalse(a.exception)
        self.assertEqual(a.session_state.rows,[])
        self.assertTrue(next(x for x in a.button if x.label=="Apply measured audit import").disabled)
        next(x for x in a.checkbox if x.label.startswith("I confirm these are measured field records")).set_value(True).run()
        next(x for x in a.button if x.label=="Apply measured audit import").click().run()
        self.assertFalse(a.exception)
        self.assertEqual(len(a.session_state.rows),1)
        self.assertTrue(any(x.label=="Potentially correctable" and x.value=="2.50 kg" for x in a.metric))
        self.assertFalse(any(x.value for x in a.get("file_uploader") if x.label=="Measured field-audit CSV"))
if __name__=="__main__":unittest.main()
