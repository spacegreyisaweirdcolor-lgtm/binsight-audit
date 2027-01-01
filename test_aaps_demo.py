"""Regression tests for the isolated historical AAPS simulator."""
import itertools
import unittest

import numpy as np

from aaps_demo import DEFAULT_SCOPE, SCOPES, SCHOOLS, make_demo, outcome_for_signal, selected_names


class AapsModelTests(unittest.TestCase):
    def test_huron_reference_case(self):
        d = make_demo()
        self.assertAlmostEqual(d.eligible["food"], 30.1)
        self.assertAlmostEqual(d.eligible["recycle"], 4.45)
        self.assertEqual(d.adaptive.kind, "pilot")
        self.assertIn("Integrated staffed sorting and compost", d.model.actions[d.adaptive.pilot].name)
        self.assertAlmostEqual(d.static.risk, 9.75)
        self.assertAlmostEqual(d.adaptive.risk, 5.405, places=3)
        low = outcome_for_signal(d.adaptive, 1)[1]
        high = outcome_for_signal(d.adaptive, 3)[1]
        self.assertEqual(len(selected_names(d.model, low)), 2)
        self.assertEqual(len(selected_names(d.model, high)), 1)
        self.assertEqual(d.model.costs[low.mask], 58000)
        self.assertEqual(d.model.costs[high.mask], 46000)
        self.assertIsNone(outcome_for_signal(d.adaptive, 0)[1])
        self.assertIsNone(outcome_for_signal(d.adaptive, 4)[1])

    def test_scenario_grid_budget_and_no_double_count(self):
        for school, scope, budget in itertools.product(SCHOOLS, SCOPES, (100., 300., 600.)):
            with self.subTest(school=school, scope=scope, budget=budget):
                d = make_demo(school, scope, budget)
                self.assertLessEqual(d.adaptive.risk, d.static.risk + 1e-8)
                self.assertTrue(np.all(d.adaptive.value <= sum(d.eligible.values()) + 1e-8))
                self.assertTrue(np.all(d.adaptive.spend <= budget + 1e-8))
                if d.adaptive.kind == "pilot":
                    for _, _, child in d.adaptive.branches:
                        if child is not None:
                            self.assertLessEqual(d.model.costs[child.mask] / 100 + d.model.pilots[d.adaptive.pilot].cost, budget)
                if not SCOPES[scope][1]:
                    self.assertFalse(any("food" in a.targets for a in d.model.actions))
                    self.assertEqual(d.eligible["food"], 0.)

    def test_pioneer_rounding(self):
        d = make_demo("Pioneer High School", DEFAULT_SCOPE)
        self.assertAlmostEqual(d.eligible["food"], 58.0 / 100.1 * 50)
        self.assertAlmostEqual(d.eligible["recycle"], 19.8 / 100.1 * 50)

    def test_no_automatic_outcome_for_direct_deploy(self):
        d = make_demo(budget=100.)
        self.assertEqual(d.adaptive.kind, "deploy")
        with self.assertRaises(ValueError):
            outcome_for_signal(d.adaptive, 3)


class AapsStreamlitTests(unittest.TestCase):
    def test_interactive_reference_and_isolation(self):
        from pathlib import Path
        from streamlit.testing.v1 import AppTest

        a = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=60).run()
        self.assertFalse(a.exception)
        self.assertEqual(a.tabs[0].label, "AAPS Simulator")
        self.assertEqual(a.session_state.rows, [])
        self.assertTrue(any(x.label == "Modeled regret reduction" and x.value == "44.6%" for x in a.metric))
        self.assertTrue(any(x.label == "Total committed" and x.value == "$470" for x in a.metric))
        a.radio(key="aaps_demo_signal").set_value(1).run()
        self.assertFalse(a.exception)
        self.assertTrue(any(x.label == "Total committed" and x.value == "$590" for x in a.metric))
        a.radio(key="aaps_demo_signal").set_value(0).run()
        self.assertFalse(a.exception)
        self.assertTrue(any("PAUSE FOR REVIEW" in x.value for x in a.warning))
        a.slider(key="aaps_demo_budget").set_value(100).run()
        self.assertFalse(a.exception)
        self.assertTrue(any("DEPLOY DIRECTLY" in x.value for x in a.success))
        a.selectbox(key="aaps_demo_school").set_value("Skyline High School").run()
        self.assertFalse(a.exception)
        self.assertTrue(any(x.label == "Food compostable" and x.value == "36.8%" for x in a.metric))
        a.selectbox(key="aaps_demo_scope").set_value("Recycling only (no compost route)").run()
        self.assertFalse(a.exception)
        self.assertEqual(a.session_state.rows, [])


if __name__ == "__main__":
    unittest.main()
