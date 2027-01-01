"""AAPS composition-conditioned, read-only demonstration of the existing RAIO engine.

Historical chart shares are observations. Everything about intervention eligibility,
routing, effectiveness, cost and measurement precision is hypothetical. The engine's
numeric opportunity field is used with composition-index units, never measured kg.
"""
from dataclasses import dataclass

from adaptive_engine import AdaptiveModel, Pilot
from optimize_engine import Action, Opportunity

# Only public-facing aggregate values from the project's supplied chart summaries.
SCHOOLS = {
    "Huron High School": ("March 22, 2023", 60.2, 8.9, 30.9),
    "Pioneer High School": ("March 20, 2023", 58.0, 19.8, 22.3),
    "Skyline High School": ("March 24, 2023", 36.8, 24.4, 38.8),
}
SCOPES = {
    "Recycling only (no compost route)": (.50, 0.0),
    "Both routes · low eligibility": (.25, .25),
    "Both routes · central scenario": (.50, .50),
    "Both routes · high eligibility": (.75, 1.0),
}
DEFAULT_SCOPE = "Both routes · central scenario"
# Same disclosed illustrative packages and effect ranges as the AAPS benchmark.
PACKAGES = (
    ("Targeted signs", 35., ("recycle",), 0., .20),
    ("Paired bins and tailored prompts", 90., ("recycle",), .12, .40),
    ("Rinse/empty station and staff coordination", 180., ("recycle",), .20, .60),
    ("Compost collection pilot package", 250., ("food",), .25, .60),
    ("Staffed compost pilot package", 400., ("food",), .45, .85),
    ("Integrated staffed sorting and compost package", 460., ("recycle", "food"), .30, .70),
)
ASSUMPTION = "Illustrative scenario input; not a measured effect, actual price or approved service."


@dataclass
class Demo:
    model: AdaptiveModel
    eligible: dict
    static: object
    adaptive: object


def make_demo(school="Huron High School", scope=DEFAULT_SCOPE, budget=600.,
              pilot_cost=10., se=.04, credible=.90):
    """Construct a historical-composition proxy and solve both policies.

    This never reads or mutates audit/session records. All synthetic opportunity
    groups are isolated from the verified field workflow.
    """
    _, food, recycle, landfill = SCHOOLS[school]
    total = food + recycle + landfill
    rf, ff = SCOPES[scope]
    eligible = {"recycle": 100 * recycle / total * rf,
                "food": 100 * food / total * ff}
    groups = [
        Opportunity(k, school, "Hypothetical composition proxy", "Trash",
                    "Recycling" if k == "recycle" else "Compost", mass, 0)
        for k, mass in eligible.items() if mass > 0
    ]
    actions = [
        Action(name, cost, targets, low, high, ASSUMPTION)
        for name, cost, targets, low, high in PACKAGES
        if all(eligible[t] > 0 for t in targets)
    ]
    pilots = [Pilot(i, pilot_cost, se, ASSUMPTION) for i in range(len(actions))]
    model = AdaptiveModel(groups, actions, pilots, objective="diversion", credible=credible)
    return Demo(model, eligible, model.plan(budget, depth=0), model.plan(budget, depth=1))


def selected_names(model, policy):
    return tuple(model.actions[i].name for i in model.selected[policy.mask])


def outcome_for_signal(policy, signal):
    """Return planned branch without inventing or recording a measurement."""
    if policy.kind != "pilot":
        raise ValueError("The current policy does not call for an information pilot.")
    if signal not in (0, 1, 2, 3, 4):
        raise ValueError("Unknown simulated signal.")
    return next((prob, child) for j, prob, child in policy.branches if j == signal)


def _portfolio(model, policy):
    return " + ".join(selected_names(model, policy)) or "No package within this budget"


def _money(value):
    return f"${value:,.0f}"


def _chart(school):
    import plotly.graph_objects as go
    _, food, recycle, landfill = SCHOOLS[school]
    labels = ["Food compostable", "Recyclable", "Landfill"]
    values = [food, recycle, landfill]
    fig = go.Figure(go.Pie(
        labels=labels, values=values, sort=False, direction="clockwise", hole=.70,
        marker=dict(colors=["#60d6a0", "#75b9f4", "#9caaac"],
                    line=dict(color="#112f27", width=3)),
        text=[f"{x:.1f}%" for x in values], textinfo="text",
        textfont=dict(size=15, color="#102720"), insidetextorientation="horizontal",
        hovertemplate="%{label}: %{value:.1f}% reported<extra></extra>",
        showlegend=False))
    fig.add_annotation(text="<b>2023</b><br><span style='font-size:11px'>reported shares</span>",
                       showarrow=False, font=dict(size=18, color="#eaf6ee"), x=.5, y=.5)
    fig.update_layout(height=250, margin=dict(l=0, r=0, t=5, b=0),
                      paper_bgcolor="#102720", plot_bgcolor="#102720",
                      font=dict(color="#eaf6ee"))
    return fig


def _risk_chart(static, adaptive):
    import plotly.graph_objects as go
    values = [float(static), float(adaptive)]
    fig = go.Figure(go.Bar(
        x=values, y=["Immediate robust plan", "Adaptive RAIO"], orientation="h",
        marker_color=["#90a6ab", "#60d6a0"],
        text=[f"{x:.2f}" for x in values], textposition="outside",
        cliponaxis=False, hovertemplate="%{y}: %{x:.3f} index units<extra></extra>"))
    fig.update_layout(
        height=205, margin=dict(l=10, r=52, t=8, b=38), paper_bgcolor="#102720",
        plot_bgcolor="#102720", font=dict(color="#eaf6ee", size=12),
        xaxis=dict(title="Modeled regret (lower is better)", gridcolor="#2c463d",
                   range=[0, max(1., max(values) * 1.18)], zeroline=False),
        yaxis=dict(autorange="reversed"), showlegend=False,
    )
    return fig


def render_aaps_demo():
    import streamlit as st

    st.subheader("AAPS Intervention Simulator")
    st.markdown("**A school has a waste problem. What should it fund first?**")
    st.caption("Choose a historical school profile and a hypothetical budget. The live RAIO engine chooses whether to deploy immediately or test an intervention first.")
    with st.container(border=True):
        a, b, c = st.columns([1.15, 1, 1.4])
        school = a.selectbox("Historical school", list(SCHOOLS), key="aaps_demo_school")
        budget = b.slider("Hypothetical total budget ($)", 100, 600, 600, 100, key="aaps_demo_budget")
        scope = c.selectbox("Assumed recovery scope", list(SCOPES),
                            index=list(SCOPES).index(DEFAULT_SCOPE), key="aaps_demo_scope")
        rf, ff = SCOPES[scope]
        st.caption(
            f"Scenario only: {rf:.0%} of reported recyclables and {ff:.0%} of reported food are assumed "
            "misrouted and recoverable. Both-route scenarios assume an approved compost service; "
            "actual routing and permissions are unknown."
        )
        with st.expander("Adjust information-pilot assumptions"):
            l, m, r = st.columns(3)
            pilot_cost = l.selectbox("Assumed pilot cost ($)", [10., 35.], key="aaps_demo_cost")
            se_pp = m.selectbox("Assumed signal error (percentage points)", [4, 12], key="aaps_demo_se")
            credible = r.selectbox("Credible joint scenario coverage", [.90, 1.],
                                   format_func=lambda x: f"{x:.0%}", key="aaps_demo_credible")

    demo = make_demo(school, scope, float(budget), pilot_cost, se_pp / 100, credible)
    model, static, adaptive = demo.model, demo.static, demo.adaptive
    date, food, recycle, landfill = SCHOOLS[school]
    left, right = st.columns([.88, 1.12], gap="large")
    with left:
        with st.container(border=True):
            st.markdown("#### Historical composition")
            st.caption(f"{school} · {date}")
            st.plotly_chart(_chart(school), use_container_width=True, key="aaps_demo_composition",
                            config={"displayModeBar": False})
            a, b, c = st.columns(3)
            a.metric("Food compostable", f"{food:.1f}%")
            b.metric("Recyclable", f"{recycle:.1f}%")
            c.metric("Landfill", f"{landfill:.1f}%")
            st.caption("Reported chart percentages. The measurement basis (mass or count) is unspecified. Pioneer totals 100.1% due to rounding; the model normalizes totals.")
            st.markdown("**Assumed eligible opportunity**")
            st.write(f"{demo.eligible['food']:.2f} food + {demo.eligible['recycle']:.2f} recycling index units")
            st.caption("Index units are shares of a hypothetical normalized 100-unit composition, not measured kilograms.")
    with right:
        with st.container(border=True):
            st.markdown("#### What RAIO recommends")
            if adaptive.kind == "pilot":
                pilot = model.pilots[adaptive.pilot]
                action = model.actions[adaptive.pilot]
                st.success("TEST FIRST")
                st.markdown(f"**{action.name}**")
                st.write(f"Allocate {_money(pilot.cost)} to an assumed information-only pilot. "
                         f"Keep {_money(budget - pilot.cost)} available for implementation.")
                st.caption("This is a simulated recommendation, not an approved or priced school pilot.")
            else:
                st.success("DEPLOY DIRECTLY")
                st.markdown(f"**{_portfolio(model, adaptive)}**")
                st.write(f"Illustrative implementation cost: {_money(model.costs[adaptive.mask] / 100)}. "
                         "No information pilot improves the selected modeled regret objective.")
            st.markdown("**Compare with the immediate robust plan**")
            st.plotly_chart(_risk_chart(static.risk, adaptive.risk), use_container_width=True,
                            key="aaps_demo_regret", config={"displayModeBar": False})
            reduction = (static.risk - adaptive.risk) / static.risk if static.risk > 1e-10 else 0.
            m1, m2 = st.columns(2)
            m1.metric("Modeled regret reduction", f"{max(0., reduction):.1%}")
            m2.metric("Expected spend (assumed)", _money(adaptive.expected_spend))
            st.caption("Regret is the maximum conditional expected opportunity loss against an ideal plan "
                       "that already knows the true effects, within the selected credible worlds. "
                       "It is not measured waste saved. The immediate policy is always a fallback.")

    st.markdown("#### Explore the decision")
    if adaptive.kind == "pilot":
        st.caption("Change the simulated information signal to see the next budget-constrained decision. "
                   "No actual measurement is collected or saved.")
        action = model.actions[adaptive.pilot]
        pilot = model.pilots[adaptive.pilot]
        cut1, cut2 = (action.low + action.mid) / 2, (action.mid + action.high) / 2
        options = {1: f"Low (< {cut1:.0%})", 2: f"Middle ({cut1:.0%} to {cut2:.0%})",
                   3: f"High (> {cut2:.0%})", 0: "Invalid (outside 0–100%)"}
        signal = st.radio("Simulated pilot result", list(options), index=2,
                          format_func=options.get, horizontal=True, key="aaps_demo_signal")
        _, child = outcome_for_signal(adaptive, signal)
        with st.container(border=True):
            if child is None:
                st.warning("PAUSE FOR REVIEW")
                st.write("The model does not automatically deploy after an invalid or effectively impossible result.")
            else:
                cost = model.costs[child.mask] / 100
                st.markdown(f"**Deploy: {_portfolio(model, child)}**")
                a, b, c = st.columns(3)
                a.metric("Information pilot", _money(pilot.cost))
                b.metric("Implementation", _money(cost))
                c.metric("Total committed", _money(pilot.cost + cost))
                st.progress(min(1., (pilot.cost + cost) / budget),
                            text=f"{_money(budget - pilot.cost - cost)} remains in the assumed budget")
                st.caption(f"Posterior mean modeled benefit: {child.mean:.2f} index units. "
                           "This is conditional on the simulated signal and effect assumptions.")
    else:
        with st.container(border=True):
            st.markdown(f"**Deploy: {_portfolio(model, adaptive)}**")
            cost = model.costs[adaptive.mask] / 100
            st.progress(min(1., cost / budget), text=f"{_money(cost)} of {_money(budget)} allocated")
            st.caption(f"Posterior mean modeled benefit: {adaptive.mean:.2f} index units.")

    with st.expander("Evidence, method and limitations"):
        st.markdown("**Historical source:** project-supplied AAPS waste audit chart summaries dated March 20, 22 and 24, 2023. The observed data establish composition only. Current conditions, weights, original bin destinations, and service approvals are unverified.")
        st.markdown("**Model inputs:** the listed prices, effect intervals, eligible fractions and information-pilot signal model are hypothetical. The engine uses an independent three-state effectiveness prior (25% lower / 50% middle / 25% upper), exact feasible immediate-portfolio comparison and one-pilot Bayesian lookahead.")
        st.dataframe([
            {"Hypothetical package": a.name, "Cost ($)": a.cost,
             "Effect interval": f"{a.low:.0%}–{a.high:.0%}"}
            for a in model.actions
        ], hide_index=True, use_container_width=True)
        st.markdown("**Computational evidence:** in a separate 576-scenario, one-pilot grid, "
                    "the model chose to test in 77 scenarios and deploy directly in 499. "
                    "In 18 central continuous-world scenarios with independent effects and nominal noise, "
                    "average modeled regret was 0.334 vs 0.538 for the static robust baseline. "
                    "The ranking reversed under correlated effects. These are simulated comparisons, not field impact.")
        st.caption("For planning with actual measured and independently verified audit records, use Optimize or Adaptive lab. This demonstration never imports synthetic opportunities into those tools.")
