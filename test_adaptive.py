import copy
import json
import unittest
import numpy as np

from adaptive_engine import AdaptiveModel, Pilot, likelihoods, credible_set, SIGNALS
from adaptive_session import demo_site_plan, model_from_config, export_checkpoint, resume_checkpoint, pilot_summary
from optimize_engine import Opportunity, Action, evaluate
from optimize_ui import demo_audit_rows,demo_actions
from optimize_engine import opportunities
from streamlit.testing.v1 import AppTest
from pathlib import Path


def config():
    p=demo_site_plan()
    return {"schema":"raio-config-1","site_plan":p,"initial_budget":75.,"objective":"combined",
            "prior":"middle_weighted","credible":.9,"depth":2,"assumptions":"Synthetic test",
            "pilots":[{"action":i,"cost":10.,"se":.04,"evidence":"Synthetic test"} for i in range(5)]}


class AdaptiveTests(unittest.TestCase):
    def setUp(self):
        self.cfg=config()
        _,self.m=model_from_config(self.cfg)

    def test_worlds_and_credible_ties(self):
        self.assertEqual(len(self.m.worlds),243)
        self.assertEqual(len(self.m.masks),32)
        self.assertAlmostEqual(self.m.initial.sum(),1.)
        self.assertEqual(list(credible_set(np.array([.6,.2,.2]),.7)),[0,1,2])
        self.assertEqual(list(credible_set(np.array([.6,.2,.2]),1)),[0,1,2])

    def test_matrix_matches_original_engine_for_every_world_and_portfolio(self):
        for goal in ("combined","diversion","contamination"):
            m=AdaptiveModel(self.m.groups,self.m.actions,[],goal)
            for mask,selected in enumerate(m.selected):
                for w,world in enumerate(m.worlds):
                    exact=evaluate(m.groups,m.actions,selected,"mid",goal,dict(enumerate(world)))["value"]
                    self.assertAlmostEqual(m.values[mask,w],exact,places=9)

    def test_immediate_minimax_matches_exhaustive_oracle(self):
        m=self.m; budget=75.
        p=m.plan(budget,depth=0)
        feasible=[i for i,c in enumerate(m.costs) if c<=budget*100]
        cred=credible_set(m.initial,m.credible)
        oracle={w:max(m.values[q,w] for q in feasible) for w in cred}
        r={q:max(oracle[w]-m.values[q,w] for w in cred) for q in feasible}
        self.assertAlmostEqual(p.risk,min(r.values()))
        self.assertAlmostEqual(r[p.mask],p.risk)

    def test_likelihoods_and_bayes_update_are_normalized(self):
        a=self.m.actions[0]
        prob=likelihoods(a,np.array([a.low,a.mid,a.high]),.04)
        self.assertTrue(np.all(prob>=0))
        np.testing.assert_allclose(prob.sum(axis=1),1.)
        post,z=self.m.apply_signal(self.m.initial,0,a.high,.04)
        self.assertTrue(0<z<1)
        self.assertAlmostEqual(post.sum(),1.)
        self.assertGreater(self.m.marginals(post)[0][-1],.8)
        np.testing.assert_allclose(self.m.marginals(post)[1],self.m.marginals(self.m.initial)[1])

    def test_pilot_recommendation_and_budget_opportunity_cost(self):
        m=self.m
        p=m.plan(75.,depth=2)
        self.assertEqual(p.kind,"pilot")
        self.assertEqual(p.pilot,0)
        self.assertLess(p.risk,p.options[0]["worst_expected_regret_kg"])
        self.assertAlmostEqual(sum(b[1] for b in p.branches),1.)
        self.assertTrue(np.all(p.spend<=75.+1e-8))
        # A high signal changes the conditional implementation decision.
        desc=m.describe(p)
        self.assertNotEqual(desc["branches"][1]["next"]["actions"],desc["branches"][3]["next"]["actions"])
        costly=AdaptiveModel(m.groups,m.actions,[Pilot(i,75.,.04,"test") for i in range(5)])
        self.assertEqual(costly.plan(75.,depth=2).kind,"deploy")
        self.assertEqual(m.plan(0.,depth=2).kind,"deploy")
        self.assertEqual(m.plan(0.,depth=2).mean,0.)

    def test_two_pilot_lookahead_can_plan_a_second_pilot(self):
        m=AdaptiveModel(self.m.groups,self.m.actions,[Pilot(i,5.,.04,"synthetic") for i in range(5)])
        p=m.plan(75.,depth=2)
        self.assertEqual(p.kind,"pilot")
        self.assertTrue(any(child and child.kind=="pilot" for _,_,child in p.branches))
        self.assertTrue(np.all(p.spend<=75.+1e-8))
        self.assertLess(p.risk,m.plan(75.,depth=1).risk)

    def test_pilot_score_matches_world_conditional_value(self):
        m=self.m
        p=m.plan(75.,depth=2)
        n=len(m.worlds); reconstructed=np.zeros(n); paid=np.full(n,m.pilots[p.pilot].cost)
        probs=m._signals[p.pilot]
        for j,_,child in p.branches:
            if child:
                reconstructed+=probs[:,j]*child.value
                paid+=probs[:,j]*child.spend
        np.testing.assert_allclose(p.value,reconstructed)
        np.testing.assert_allclose(p.spend,paid)
        oracle=m.values[m.costs<=7500].max(axis=0)
        cred=credible_set(m.initial,m.credible)
        self.assertAlmostEqual(max((oracle-p.value)[cred]),p.risk)

    def test_spending_actual_not_prospective_and_replay_resume(self):
        e={"pilot_index":0,"estimate":.45,"se":.04,"paid_usd":12.50,"evidence":"Synthetic"}
        w,b,available,pause=self.m.replay(75.,[e])
        self.assertEqual(b,62.50)
        self.assertIsNone(pause)
        self.assertNotIn(0,available)
        self.assertGreater(self.m.marginals(w)[0][-1],.8)
        result=self.m.plan(b,w,available,2)
        self.assertTrue(np.all(result.spend<=b+1e-8))
        ck=export_checkpoint(self.cfg,[e],self.m.describe(result))
        restored=resume_checkpoint(json.loads(json.dumps(ck)))
        self.assertEqual(restored,{"config":self.cfg,"events":[e]})
        altered=copy.deepcopy(ck); altered["ledger"][0]["paid_usd"]=0
        with self.assertRaisesRegex(ValueError,"contents changed"):
            resume_checkpoint(altered)
        with self.assertRaises(ValueError):
            self.m.replay(75.,[e,e])

    def test_out_of_range_observation_pauses_without_credit(self):
        e={"pilot_index":0,"estimate":-.1,"se":.04,"paid_usd":10.,"evidence":"Synthetic adverse effect"}
        w,b,available,pause=self.m.replay(75.,[e])
        self.assertEqual(b,65.)
        self.assertTrue(pause)
        np.testing.assert_allclose(w,self.m.initial)
        with self.assertRaises(ValueError):
            self.m.replay(75.,[e,{**e,"pilot_index":1}])

    def test_measured_interval_outside_support_pauses(self):
        e={"pilot_index":0,"estimate":.1,"se":.1,"paid_usd":10.,"evidence":"Synthetic weak evidence",
           "matched_block_summary":{"interval":[-.1,.3]}}
        w,b,available,pause=self.m.replay(75.,[e])
        self.assertEqual(b,65.)
        self.assertIn("interval",pause)
        np.testing.assert_allclose(w,self.m.initial)

    def test_bootstrap_precision_from_independent_blocks(self):
        rows=[{"block":str(i),"before_meals":100,"after_meals":100,"before_target_problem_kg":10.,
               "after_target_problem_kg":float(5+i*.4)} for i in range(6)]
        p=pilot_summary(rows)
        self.assertAlmostEqual(p["effect"],.4)
        self.assertTrue(.01<=p["model_se"]<=.5)
        self.assertEqual(p["blocks"],6)
        with self.assertRaises(ValueError):
            pilot_summary(rows[:4])

    def test_ui_cycle_preserves_scanner(self):
        a=AppTest.from_file(str(Path(__file__).with_name("app.py")),default_timeout=90).run()
        self.assertFalse(a.exception)
        next(x for x in a.button if x.label=="Start adaptive planning").click().run()
        self.assertFalse(a.exception)
        self.assertEqual(a.session_state.raio_session["events"],[])
        self.assertTrue(any(x.label=="Remaining budget" and x.value=="$75.00" for x in a.metric))
        next(x for x in a.button if x.label=="Apply pilot and recompute").click().run()
        self.assertFalse(a.exception)
        self.assertEqual(len(a.session_state.raio_session["events"]),1)
        self.assertTrue(any(x.label=="Remaining budget" and x.value=="$70.00" for x in a.metric))
        self.assertEqual(a.session_state.rows,[])

if __name__=="__main__":
    unittest.main()
