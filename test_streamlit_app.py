import unittest
import io
from optimize_ui import import_audit_csv
from streamlit.testing.v1 import AppTest
from pathlib import Path
APP = str(Path(__file__).with_name("app.py"))

def get(elements,label):
    return next(x for x in elements if x.label==label)

class StreamlitTests(unittest.TestCase):
    def new(self):
        a=AppTest.from_file(APP,default_timeout=60).run()
        self.assertFalse(a.exception)
        return a
    def test_demo_and_sensitivity(self):
        a=self.new()
        get(a.button,"Load optimization example").click().run()
        self.assertFalse(a.exception)
        get(a.button,"Load synthetic intervention assumptions").click().run()
        self.assertFalse(a.exception)
        self.assertIsNotNone(a.session_state.latest_opt_plan["id"])
        get(a.button,"Run decision sensitivity").click().run()
        self.assertFalse(a.exception)
        self.assertTrue(a.session_state.opt_sensitivity_result[4])
        get(a.selectbox,"Goal").set_value("climate").run()
        self.assertFalse(a.exception)
        self.assertTrue(any(x.label=="Objective at midpoint" and "CO₂e" in x.value for x in a.metric))
        get(a.button,"Run decision sensitivity").click().run()
        self.assertFalse(a.exception)
        self.assertTrue(a.session_state.opt_sensitivity_result[4])
        get(a.radio,"Follow-up data source").set_value("Synthetic example").run()
        self.assertFalse(a.exception)
        self.assertTrue(any(x.label=="Mean reduction" for x in a.metric))
    def test_manual_save(self):
        a=self.new()
        get(a.text_input,"Observed item").set_value("Aluminum can")
        get(a.selectbox,"Observed material").set_value("Metal")
        get(a.selectbox,"Initial sorting guess (optional)").set_value("Recycling")
        get(a.button,"Review manual item").click().run()
        self.assertFalse(a.exception)
        get(a.selectbox,"Where was this item found?").set_value("Trash")
        get(a.number_input,"Measured mass (kg)").set_value(0.1)
        get(a.selectbox,"Independently verified feasible target route").set_value("Recycling")
        get(a.text_input,"Local verification source (staff, hauler rule or approved pilot)").set_value("School confirms clean cans")
        get(a.button,"Save final result to audit dashboard").click().run()
        self.assertFalse(a.exception)
        row=a.session_state.rows[0]
        self.assertEqual(row["verified_target_bin"],"Recycling")
        self.assertEqual(row["audit_judgment"],"Not diverted")
        self.assertTrue(any(x.label=="Potentially correctable" and x.value=="0.10 kg" for x in a.metric))
        self.assertTrue(any(x.label=="Diversion mass with supported material factor" and x.value=="0.00 / 0.10 kg" for x in a.metric))

    def test_csv_coding_and_legacy_import(self):
        old=io.StringIO("date,location,bin_found,item_name,material_category\n2026-12-01,Cafeteria,Trash,Bottle,Plastic\n")
        r=import_audit_csv(old)[0]
        self.assertEqual(r["warm_material"],"")
        self.assertEqual(r["verified_target_bin"],"")
        bad=io.StringIO("date,location,bin_found,item_name,material_category,warm_material\n2026-12-01,Cafeteria,Trash,Bottle,Plastic,Plastic\n")
        with self.assertRaises(ValueError): import_audit_csv(bad)

if __name__=="__main__": unittest.main()
