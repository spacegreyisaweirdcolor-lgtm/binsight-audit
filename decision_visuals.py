"""Shared, deterministic visualizations for modeled intervention decisions."""
from collections import defaultdict
from html import escape

import plotly.graph_objects as go

from optimize_engine import frontier

DARK = "#102720"
MINT = "#68e5b1"
ICE = "#79b9f7"
AMBER = "#f8c46a"
MUTED = "#93afa4"
WHITE = "#edf8f2"
BIN = {"Trash": "#f8c46a", "Recycling": "#79b9f7", "Compost": "#68e5b1"}
BIN_LINK = {"Trash": "rgba(248,196,106,.62)", "Recycling": "rgba(121,185,247,.58)",
            "Compost": "rgba(104,229,177,.65)"}
POLICY_NAMES = {"low": "Lower-bound policy", "mid": "Midpoint policy"}
SCENARIO_NAMES = {"low": "Lower", "mid": "Midpoint", "high": "Upper"}


def style(fig, title, height=365):
    fig.update_layout(
        title=dict(text=title, x=0.035, font=dict(size=17, color=WHITE)),
        paper_bgcolor=DARK, plot_bgcolor=DARK, font=dict(color=WHITE, family="Arial, sans-serif"),
        margin=dict(l=35, r=35, t=67, b=42), height=height,
        hoverlabel=dict(bgcolor="#16392e", font_color=WHITE),
        legend=dict(bgcolor="rgba(0,0,0,0)", font=dict(size=11)),
        xaxis=dict(gridcolor="#294339", zerolinecolor="#294339"),
        yaxis=dict(gridcolor="#294339", zerolinecolor="#294339"),
    )
    return fig


def modeled_flows(groups, actions, selected, scenario):
    """Split verified opportunity mass into corrected vs unresolved mass.
    Use precisely the same maximum-per-stream effect as the solver.
    Excludes correctly sorted, unverified, unweighed and special waste.
    """
    if scenario not in SCENARIO_NAMES:
        raise ValueError("Unknown scenario")
    fractions = {}
    for i in selected:
        for target in actions[i].targets:
            fractions[target] = max(fractions.get(target, 0.0), getattr(actions[i], scenario))
    flows = defaultdict(float)
    for g in groups:
        moved = g.mass * fractions.get(g.id, 0.0)
        flows[(g.found, f"Corrected to {g.target}")] += moved
        flows[(g.found, "Still incorrect")] += g.mass - moved
    return {k: v for k, v in flows.items() if v > 0}


def flow_figure(groups, actions, selected, scenario):
    flows = modeled_flows(groups, actions, selected, scenario)
    found = [b for b in BIN if any(k[0] == b for k in flows)]
    dest = [f"Corrected to {b}" for b in BIN] + ["Still incorrect"]
    dest = [b for b in dest if any(k[1] == b for k in flows)]
    labels = [f"Found in {b}" for b in found] + dest
    colors = [BIN[b] for b in found] + [BIN.get(b.removeprefix("Corrected to "), "#a4aaa8") for b in dest]
    pairs = list(flows)
    fig = go.Figure(go.Sankey(
        arrangement="snap",
        node=dict(label=labels, color=colors, pad=28, thickness=19,
                  line=dict(color=DARK, width=1),
                  hovertemplate="%{label}: %{value:.2f} kg<extra></extra>"),
        link=dict(source=[found.index(k[0]) for k in pairs],
                  target=[len(found) + dest.index(k[1]) for k in pairs],
                  value=[flows[k] for k in pairs],
                  color=[BIN_LINK.get(k[1].removeprefix("Corrected to "), "rgba(164,170,168,.28)") for k in pairs],
                  hovertemplate="%{source.label} → %{target.label}<br>%{value:.2f} kg<extra></extra>")
    ))
    return style(fig, f"Modeled waste flow · {SCENARIO_NAMES[scenario]} effects", 390)


def frontier_figure(plans, best, budget, objective_unit, policy, actions):
    edge = frontier(plans)
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=[p["cost"] for p in plans], y=[p["value"] for p in plans],
        mode="markers", name="Feasible portfolios",
        marker=dict(color=MUTED, opacity=0.38, size=6),
        customdata=[[len(p["selected"])] for p in plans],
        hovertemplate="$%{x:,.2f}<br>%{y:.2f} " + objective_unit + "<br>%{customdata[0]} actions<extra></extra>"))
    # Extend the best attainable value to the budget to show the decision plateau.
    x = [p["cost"] for p in edge]
    y = [p["value"] for p in edge]
    if x[-1] < budget:
        x += [budget]
        y += [y[-1]]
    fig.add_trace(go.Scatter(x=x, y=y, mode="lines+markers", name="Best attainable",
                             line=dict(color=MINT, width=3, shape="hv"), marker=dict(size=5),
                             hovertemplate="$%{x:,.2f}<br>%{y:.2f} " + objective_unit + "<extra></extra>"))
    fig.add_trace(go.Scatter(
        x=[best["cost"]], y=[best["value"]], mode="markers", name="Selected plan",
        marker=dict(color=AMBER, size=15, symbol="diamond", line=dict(color=DARK, width=1)),
        text=["<br>".join(escape(actions[i].name) for i in best["selected"]) or "No actions"],
        hovertemplate="$%{x:,.2f}<br>%{y:.2f} " + objective_unit + "<br>%{text}<extra></extra>"))
    fig = style(fig, f"Budget frontier · {POLICY_NAMES[policy]}", 390)
    fig.update_layout(xaxis_title="Spending ($)", yaxis_title=f"Modeled objective ({objective_unit})",
                      legend=dict(orientation="h", x=0, y=1.04, yanchor="bottom", font=dict(size=10)),
                      margin=dict(l=55, r=28, t=95, b=50))
    return fig


def method_figure(comparisons, objective_unit, policy):
    labels = [name for name, _ in comparisons]
    values = [p["value"] for _, p in comparisons]
    fig = go.Figure(go.Bar(
        x=values, y=labels, orientation="h",
        text=[f"{n:.2f} {objective_unit}" for n in values],
        textposition="auto", marker_color=[MUTED, ICE, MINT],
        customdata=[[p["cost"]] for _, p in comparisons],
        hovertemplate="%{y}<br>%{x:.2f} " + objective_unit + "<br>Spend: $%{customdata[0]:,.2f}<extra></extra>"))
    fig = style(fig, f"Same-budget alternatives · {POLICY_NAMES[policy]}", 390)
    fig.update_layout(xaxis_title=f"Modeled objective ({objective_unit})",
                      yaxis=dict(autorange="reversed", automargin=True))
    return fig


def district_policy_figure(result):
    labels = {"equal": "Equal split", "mass": "Maximum mass", "balanced": "Balanced coverage"}
    colors = {"equal": MUTED, "mass": MINT, "balanced": ICE}
    fig = go.Figure()
    for key in labels:
        p = result[key]
        fig.add_trace(go.Scatter(
            x=[p["min_coverage"] * 100], y=[p["policy_kg"]],
            mode="markers", name=labels[key], marker=dict(size=16, color=colors[key],
                symbol={"equal": "circle", "mass": "diamond", "balanced": "square"}[key]),
            customdata=[[p["cost"]]],
            hovertemplate=labels[key] + "<br>Minimum school coverage: %{x:.1f}%<br>Modeled goal: %{y:.2f} kg<br>Cost: $%{customdata[0]:,.2f}<extra></extra>"))
    fig = style(fig, "District trade-off: total mass vs minimum school coverage", 390)
    fig.update_layout(xaxis_title="Minimum modeled site opportunity coverage (%)",
                      yaxis_title="Total modeled goal mass (kg)",
                      xaxis=dict(rangemode="tozero"), yaxis=dict(rangemode="tozero"),
                      legend=dict(orientation="h", y=1.04, yanchor="bottom"),
                      margin=dict(l=55, r=28, t=95, b=50))
    return fig
