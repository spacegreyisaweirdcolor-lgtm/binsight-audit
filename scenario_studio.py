"""Non-destructive public demonstration of the actual WasteWise optimizer."""
import streamlit as st

from optimize_engine import opportunities, enumerate_plans, best_plan, evaluate, frequent_baseline, greedy_baseline
from optimize_ui import demo_audit_rows, demo_actions
from decision_visuals import flow_figure, frontier_figure, method_figure

OBJ = {"combined": "Correct sorting", "diversion": "Divert from trash",
       "contamination": "Correct contamination", "climate": "Screen climate benefit"}
POLICIES = {"low": "Conservative", "mid": "Midpoint"}
SCENARIOS = {"low": "Lower", "mid": "Midpoint", "high": "Upper"}


def render_studio():
    st.markdown("""
<div class="studio-intro">
  <div><h2>Scenario studio</h2><p>Change a budget. Recompute the best action package. See where the waste could go.</p></div>
  <div class="studio-note">Synthetic scenario<br><small>Not measured impact</small></div>
</div>
""", unsafe_allow_html=True)
    st.caption("Interactive demonstration on an invented school audit and five hypothetical intervention packages. No real audit data are changed. Climate screening assumes trash is landfilled and verified alternative routes are realized; see Optimize for factor coverage and limitations.")
    groups, stats = opportunities(demo_audit_rows())
    actions = demo_actions(groups)
    control, main = st.columns([0.95, 3.05], gap="large")
    with control:
        st.markdown("#### Set your constraints")
        budget = st.slider("Scenario budget ($)", 0, 460, 250, step=5, key="studio_budget")
        goal = st.selectbox("Scenario objective", list(OBJ), format_func=OBJ.get, key="studio_goal")
        policy = st.radio("Portfolio selection policy", list(POLICIES), format_func=POLICIES.get, key="studio_policy")
        view = st.radio("Visualize effect scenario", list(SCENARIOS), index=1, format_func=SCENARIOS.get, key="studio_effect")
        st.caption("Lower / midpoint / upper effects are assumption scenarios, not confidence intervals. Conservative selection uses the lower endpoint.")
    plans = enumerate_plans(groups, actions, budget, policy, goal)
    best = best_plan(plans)
    low, mid, high = [evaluate(groups, actions, best["selected"], sc, goal) for sc in ("low", "mid", "high")]
    shown = {"low": low, "mid": mid, "high": high}[view]
    unit = "kg CO₂e" if goal == "climate" else "kg"
    with main:
        with st.container(border=True):
            st.markdown("#### Selected intervention portfolio")
            a,b,c = st.columns(3)
            a.metric("Modeled scenario objective", f"{shown['value']:.2f} {unit}")
            b.metric("Budget used", f"${best['cost']:,.0f} / ${budget:,}")
            c.metric("Feasible portfolios evaluated", f"{len(plans):,}")
            st.caption(f"Conditional objective range: {low['value']:.2f} to {high['value']:.2f} {unit}. "
                       f"Verified-target opportunity in the synthetic sample: {stats['eligible_kg']:.1f} kg.")
            if best["selected"]:
                for i in best["selected"]:
                    a = actions[i]
                    left, right = st.columns([4, 1])
                    left.markdown(f"**{a.name}**")
                    right.markdown(f"**${a.cost:,.0f}**")
            else:
                st.info("No positive-benefit intervention selected for this budget and policy.")
        st.plotly_chart(flow_figure(groups, actions, best["selected"], view), use_container_width=True,
                        key="studio_flow", theme=None, config={"displayModeBar": False})
        st.caption("The flow contains only verified wrong-bin mass in the synthetic audit. Gray links remain incorrectly sorted. No waste mass is created, and shared streams are never double counted.")
    left, right = st.columns([1.25, 1], gap="medium")
    with left:
        st.plotly_chart(frontier_figure(plans, best, budget, unit, policy, actions), use_container_width=True,
                        key="studio_frontier", theme=None, config={"displayModeBar": False})
        st.caption("Every dot is a feasible subset. The stepped line is the exact nondominated frontier. The diamond marks the chosen portfolio.")
    with right:
        base = frequent_baseline(groups, actions, budget, policy, goal)
        greedy = greedy_baseline(groups, actions, budget, policy, goal)
        st.plotly_chart(method_figure([("Largest target",base),("Greedy",greedy),("Exact",best)], unit, policy),
                        use_container_width=True, key="studio_methods", theme=None, config={"displayModeBar": False})
        st.caption("The three methods use the same objective, policy, costs and budget. The first uses observed record count, not the number of individual items.")
    if goal == "climate":
        st.info(f"Climate screening covers {stats['climate_covered_kg']:.1f} of {stats['climate_eligible_kg']:.1f} kg of eligible diversion opportunity in this example. National-average WARM factors, not measured emissions.")
    st.markdown("#### Put it to work")
    st.write("Use Scanner to record your own audit, Optimize to define and compare feasible interventions, District to allocate funding across schools, and Measure impact to test whether your intervention actually worked.")
