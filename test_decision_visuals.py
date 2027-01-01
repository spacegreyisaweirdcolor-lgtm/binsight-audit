import unittest
from optimize_engine import opportunities, enumerate_plans, best_plan, evaluate
from optimize_ui import demo_audit_rows, demo_actions
from decision_visuals import modeled_flows, frontier_figure, flow_figure
from streamlit.testing.v1 import AppTest
from pathlib import Path


class VisualTests(unittest.TestCase):
    def test_flow_conservation_and_solver_agreement(self):
        groups, stats = opportunities(demo_audit_rows())
        actions = demo_actions(groups)
        for objective in ("combined", "climate", "diversion", "contamination"):
            for budget in (0, 40, 250, 460):
                for policy in ("low", "mid"):
                    plans = enumerate_plans(groups, actions, budget, policy, objective)
                    chosen = best_plan(plans)
                    self.assertTrue(frontier_figure(plans, chosen, budget, "kg", policy, actions).to_json())
                    for scenario in ("low", "mid", "high"):
                        flows = modeled_flows(groups, actions, chosen["selected"], scenario)
                        evaluated = evaluate(groups, actions, chosen["selected"], scenario, objective)
                        self.assertAlmostEqual(sum(flows.values()), stats["eligible_kg"])
                        self.assertAlmostEqual(sum(v for (_, dest), v in flows.items() if dest != "Still incorrect"),
                                               evaluated["combined"])
                        self.assertTrue(flow_figure(groups, actions, chosen["selected"], scenario).to_json())

    def test_studio_is_non_destructive(self):
        app = AppTest.from_file(str(Path(__file__).with_name("app.py")), default_timeout=60).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state.rows, [])
        slider = next(e for e in app.slider if e.label == "Scenario budget ($)")
        slider.set_value(0).run()
        self.assertFalse(app.exception)
        self.assertEqual(next(e.value for e in app.metric if e.label == "Modeled scenario objective"), "0.00 kg")
        next(e for e in app.slider if e.label == "Scenario budget ($)").set_value(460).run()
        next(e for e in app.selectbox if e.label == "Scenario objective").set_value("climate").run()
        self.assertFalse(app.exception)
        self.assertIn("kg CO₂e", next(e.value for e in app.metric if e.label == "Modeled scenario objective"))
        self.assertEqual(app.session_state.rows, [])


if __name__ == "__main__":
    unittest.main()
