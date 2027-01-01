import unittest
import random
from warm_factors import savings_per_kg, SHORT_TON_KG
from optimize_engine import (Action, Opportunity, opportunities, evaluate, solve, enumerate_plans,
                             best_plan, frontier, greedy_baseline, frequent_baseline, sensitivity, paired_impact, calibrate_effect)

def row(**kw):
    return dict({"record_id":"1","site":"School","location":"Cafe","bin_found":"Trash",
        "verified_target_bin":"Recycling","verification_note":"Hauler rules reviewed","mass_kg":10},**kw)

class EngineTests(unittest.TestCase):
    def setUp(self):
        self.g = [Opportunity("r","School","Cafe","Trash","Recycling",10,20),
                  Opportunity("c","School","Cafe","Recycling","Trash",8,5)]
        self.a = [Action("Sign",40,("r","c"),.1,.4,"Assumption"),
                  Action("Station",70,("r",),.4,.7,"Assumption"),
                  Action("Workshop",50,("c",),.3,.8,"Assumption")]
    def test_verified_only(self):
        groups, stats = opportunities([row(),row(record_id="2",verification_note=""),row(record_id="3",mass_kg=None)])
        self.assertEqual(len(groups),1)
        self.assertEqual(stats["eligible_kg"],10)
        self.assertEqual(stats["unverified_kg"],10)
        self.assertEqual(stats["unweighed_records"],1)
    def test_exclude_special_and_unknown(self):
        groups,stats = opportunities([row(material_category="Hazardous or special waste"),row(record_id="2",bin_found="Unsure")])
        self.assertFalse(groups)
        self.assertEqual(stats["excluded_kg"],10)
    def test_duplicate_ids(self):
        with self.assertRaises(ValueError): opportunities([row(),row()])
    def test_mass_balance(self):
        groups,stats=opportunities([row(),row(record_id="2",verified_target_bin="Trash"),row(record_id="3",verification_note=""),row(record_id="4",special_waste="Yes")])
        self.assertEqual(stats["measured_kg"],sum(stats[k] for k in ["eligible_kg","correct_kg","unverified_kg","excluded_kg"]))
    def test_overlap(self):
        x=evaluate(self.g,self.a,(0,1),"high")
        self.assertAlmostEqual(x["diversion"],7)
        self.assertAlmostEqual(x["contamination"],3.2)
        self.assertLessEqual(x["combined"],18)
    def test_budget_and_objectives(self):
        self.assertEqual(solve(self.g,self.a,0)["selected"],())
        self.assertEqual(solve(self.g,self.a,70,"low","diversion")["selected"],(1,))
        self.assertEqual(solve(self.g,self.a,70,"low","contamination")["selected"],(2,))
        self.assertEqual(solve(self.g,self.a,120)["selected"],(1,2))
    def test_exact_dominates_baselines(self):
        for budget in range(0,201,5):
            for scenario in ("low","mid","high"):
                for obj in ("combined","diversion","contamination"):
                    exact=solve(self.g,self.a,budget,scenario,obj)
                    self.assertLessEqual(exact["cost"],budget)
                    for baseline in (frequent_baseline,greedy_baseline):
                        self.assertGreaterEqual(exact["value"]+1e-9, baseline(self.g,self.a,budget,scenario,obj)["value"])
    def test_floating_cost(self):
        a=[Action("x",.1,("r",),.1,.3,"x"),Action("y",.2,("c",),.1,.3,"x")]
        self.assertEqual(solve(self.g,a,.3)["selected"],(0,1))
    def test_frontier(self):
        f=frontier(enumerate_plans(self.g,self.a,200))
        for x,y in zip(f,f[1:]):
            self.assertLess(x["cost"],y["cost"])
            self.assertLess(x["value"],y["value"])
    def test_interval_order(self):
        for selected in [(0,), (1,2), (0,1,2)]:
            vals=[evaluate(self.g,self.a,selected,x)["value"] for x in ("low","mid","high")]
            self.assertEqual(vals,sorted(vals))
    def test_sensitivity(self):
        result=sensitivity(self.g,self.a,90,"combined")
        self.assertEqual(len(result),3)
        self.assertTrue(all(r["max_endpoint_regret_kg"]>=0 for r in result))
    def test_invalid(self):
        for a in [Action("x",10,("r",),.9,.2,"x"), Action("x",10,("missing",),.1,.2,"x"), Action("x",10,("r",),.1,.2,"")]:
            with self.assertRaises(ValueError): solve(self.g,[a],50)
    def test_validation(self):
        rows=[dict(block=str(i),before_meals=100,before_landfill_kg=15,after_meals=200,after_landfill_kg=20,
                   control_before_meals=100,control_before_landfill_kg=15,control_after_meals=100,control_after_landfill_kg=14) for i in range(6)]
        p=paired_impact(rows)
        self.assertEqual(p["effect"],5)
        self.assertEqual(p["interval"],[5,5])
        self.assertEqual(paired_impact(rows,controlled=True)["effect"],4)
        self.assertIsNone(paired_impact(rows[:2])["interval"])
        with self.assertRaises(ValueError): paired_impact([rows[0],rows[0]])
    def test_validation_negative(self):
        p=paired_impact([dict(block="A",before_meals=100,before_landfill_kg=1,after_meals=100,after_landfill_kg=2)])
        self.assertEqual(p["effect"],-1)

class CalibrationTests(unittest.TestCase):
    def test_calibration(self):
        rows=[dict(block=str(i),before_meals=100,before_target_problem_kg=10,
                   after_meals=100,after_target_problem_kg=6) for i in range(5)]
        r=calibrate_effect(rows)
        self.assertAlmostEqual(r["effect"],.4)
        self.assertEqual(r["planner_candidate_range"],[.4,.4])
        self.assertIsNone(calibrate_effect(rows[:2])["planner_candidate_range"])
    def test_adverse_pilot_not_clipped(self):
        rows=[dict(block=str(i),before_meals=100,before_target_problem_kg=10,
                   after_meals=100,after_target_problem_kg=12) for i in range(5)]
        r=calibrate_effect(rows)
        self.assertLess(r["effect"],0)
        self.assertIsNone(r["planner_candidate_range"])

class ClimateTests(unittest.TestCase):
    def test_conversion_and_unsupported(self):
        self.assertAlmostEqual(savings_per_kg("Aluminum cans","Recycling"),9.15*1000/SHORT_TON_KG)
        self.assertAlmostEqual(savings_per_kg("Food waste","Compost"),.65*1000/SHORT_TON_KG)
        self.assertIsNone(savings_per_kg("Food waste","Recycling"))
        self.assertIsNone(savings_per_kg("Not coded / unknown","Recycling"))
    def test_coverage_only_for_verified_diversion(self):
        rows=[row(warm_material="Aluminum cans",mass_kg=2),
              row(record_id="2",mass_kg=3,warm_material="Not coded / unknown"),
              row(record_id="3",mass_kg=4,bin_found="Recycling",verified_target_bin="Trash",warm_material="Aluminum cans"),
              row(record_id="4",mass_kg=5,verification_note="",warm_material="Aluminum cans")]
        g,stats=opportunities(rows)
        self.assertEqual(stats["climate_eligible_kg"],5)
        self.assertEqual(stats["climate_covered_kg"],2)
        self.assertAlmostEqual(sum(x.climate_potential_kgco2e for x in g),2*savings_per_kg("Aluminum cans","Recycling"))
        self.assertEqual(sum(x.mass for x in g),9)
    def test_climate_objective_can_select_other_plan(self):
        groups,stats=opportunities([row(warm_material="Aluminum cans",mass_kg=2),
                                    row(record_id="2",location="Hall",warm_material="Glass",mass_kg=10)])
        a=[Action(g.location,50,(g.id,),.5,.5,"test") for g in groups]
        mass=solve(groups,a,50,"low","diversion")
        climate=solve(groups,a,50,"low","climate")
        self.assertNotEqual(mass["selected"],climate["selected"])
        self.assertEqual(a[climate["selected"][0]].name,"Cafe")
    def test_climate_overlap(self):
        groups,_=opportunities([row(warm_material="Aluminum cans",mass_kg=2)])
        a=[Action("A",10,(groups[0].id,),.5,.5,"test"),Action("B",10,(groups[0].id,),.7,.7,"test")]
        self.assertAlmostEqual(evaluate(groups,a,(0,1),"low","climate")["climate_covered_diversion"],1.4)
        self.assertAlmostEqual(evaluate(groups,a,(0,1),"low","climate")["value"],1.4*savings_per_kg("Aluminum cans","Recycling"))
        result=sensitivity(groups,a,20,"climate")
        self.assertTrue(all(r["max_endpoint_regret_kg"] is None for r in result))

if __name__=="__main__": unittest.main()
