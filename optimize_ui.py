"""WasteWise Optimize views for the existing BinSight application."""
from dataclasses import asdict
import hashlib
import io
import json

import pandas as pd
import streamlit as st
from warm_factors import FACTORS, UNKNOWN, SOURCE, SOURCE_URL, SHORT_TON_KG
from decision_visuals import flow_figure, frontier_figure

from optimize_engine import (
    Action, MAX_ACTIONS, clean, opportunities, enumerate_plans, best_plan, evaluate,
    frequent_baseline, greedy_baseline, sensitivity, paired_impact, calibrate_effect,
)


def demo_audit_rows():
    """Synthetic aggregate observations, never presented as field results."""
    rows = []
    specs = [
        ("Cafeteria", "Trash", "Recycling", 14.0, "Clean aluminum cans"),
        ("Cafeteria", "Trash", "Compost", 26.0, "Food scraps"),
        ("Cafeteria", "Recycling", "Trash", 8.0, "Mixed wrappers"),
        ("Hallway", "Trash", "Recycling", 10.0, "Office paper"),
        ("Hallway", "Recycling", "Trash", 3.5, "Nonaccepted packaging"),
        ("Cafeteria", "Recycling", "Recycling", 15.0, "Correctly sorted containers"),
        ("Cafeteria", "Trash", "Not verified", 5.0, "Unconfirmed material"),
    ]
    for i, (location, found, target, mass, item) in enumerate(specs):
        rows.append({
            "record_id": f"demo-{i}", "site": "Example school (synthetic)", "date": "2026-12-01",
            "location": location, "bin_found": found, "item_name": item,
            "material_category": "Other", "ai_bin": "Uncertain",
            "final_bin": target if target != "Not verified" else "Uncertain",
            "mass_kg": mass, "verified_target_bin": target,
            "verification_note": "Synthetic scenario assumption" if target != "Not verified" else "",
            "data_source": "demo",
            "warm_material": {0:"Aluminum cans",1:"Food waste",3:"Office paper"}.get(i, UNKNOWN),
            "audit_judgment": ("Likely correctly sorted" if found == target else
                               "Not diverted" if found == "Trash" and target in {"Recycling","Compost"}
                               else "Likely contamination" if found == "Recycling" and target == "Trash"
                               else "Needs review"),
            "audit_reason": "Synthetic example; not a real audit",
            "decision_label": "Uncertain, check local rules", "confidence": 0,
            "education_message": "Synthetic audit; do not report as observed data.",
        })
    return rows


def demo_actions(groups):
    select = lambda loc, found=None, target=None: tuple(g.id for g in groups if g.location == loc
               and (found is None or g.found == found) and (target is None or g.target == target))
    specs = [
        ("Cafeteria sorting signs", 40, select("Cafeteria", target="Recycling")+select("Cafeteria", "Recycling", "Trash"), .15, .45),
        ("Cafeteria paired-bin station", 95, select("Cafeteria", "Trash", "Recycling"), .30, .65),
        ("Food scraps collection (approved route)", 180, select("Cafeteria", "Trash", "Compost"), .35, .75),
        ("Hallway bin relocation and signage", 80, select("Hallway"), .20, .55),
        ("Cafeteria sorting workshop", 65, select("Cafeteria"), .10, .30),
    ]
    return [Action(name,cost,ids,lo,hi,"Illustrative assumptions only; not a vendor quote or field result")
            for name,cost,ids,lo,hi in specs if ids]


AUDIT_TEMPLATE = [
    "record_id","site","date","location","bin_found","item_name","material_category",
    "mass_kg","verified_target_bin","verification_note","data_source","warm_material"
]


def audit_template():
    return pd.DataFrame(columns=AUDIT_TEMPLATE).to_csv(index=False)


def import_audit_csv(upload):
    frame = pd.read_csv(upload, dtype=str, keep_default_na=False)
    required = {"date","location","bin_found","item_name","material_category"}
    if not required <= set(frame):
        raise ValueError("Missing columns: " + ", ".join(sorted(required-set(frame))))
    if frame.empty or len(frame) > 20000:
        raise ValueError("CSV must contain 1–20,000 records.")
    valid_bins = {"Trash","Recycling","Compost","Special drop-off","Unsure"}
    valid_targets = valid_bins | {"Not verified","Uncertain",""}
    if not set(frame["bin_found"]).issubset(valid_bins):
        raise ValueError("bin_found contains an unknown bin. Use Trash, Recycling, Compost, Special drop-off or Unsure.")
    if "verified_target_bin" in frame and not set(frame["verified_target_bin"]).issubset(valid_targets):
        raise ValueError("verified_target_bin contains an unknown route.")
    if "warm_material" in frame and not set(frame["warm_material"]).issubset(set(FACTORS) | {UNKNOWN, ""}):
        raise ValueError("Unknown WARM material. Use an exact supported material or leave blank; do not guess.")
    if "mass_kg" in frame:
        vals = pd.to_numeric(frame["mass_kg"].replace("", float("nan")), errors="coerce")
        import math
        bad = frame["mass_kg"].ne("") & ~vals.map(lambda n: math.isfinite(n) and n > 0)
        if bad.any():
            raise ValueError("Mass must be positive kg or blank if unweighed.")
    if "record_id" in frame:
        ids = frame["record_id"].loc[frame["record_id"] != ""]
        if ids.duplicated().any():
            raise ValueError("Duplicate record identifiers in the CSV.")
    for col in ("site","mass_kg","verified_target_bin","verification_note","data_source","warm_material",
                "ai_bin","final_bin","decision_label","confidence","audit_judgment","audit_reason","education_message"):
        if col not in frame:
            frame[col] = ""
    # Legacy three-row demo exports lacked source tags. Treat them as unverified
    # unless an independently confirmed route, weight, and evidence are provided.
    frame["data_source"] = frame["data_source"].map(lambda s: "demo" if s.lower().strip() in {"demo","synthetic"} else "field")
    frame["mass_kg"] = pd.to_numeric(frame["mass_kg"], errors="coerce")
    frame["confidence"] = pd.to_numeric(frame["confidence"], errors="coerce").fillna(0)
    frame["final_bin"] = frame["final_bin"].replace("", "Uncertain")
    frame["ai_bin"] = frame["ai_bin"].replace("", "Uncertain")
    frame["audit_judgment"] = frame["audit_judgment"].replace("", "Needs review")
    frame["audit_reason"] = frame["audit_reason"].replace("", "Imported record; review local route")
    frame["decision_label"] = frame["decision_label"].replace("", "Uncertain, check local rules")
    return frame.to_dict("records")


def render_optimizer(df):
    st.header("WasteWise Optimize")
    st.caption("Plan interventions using independently verified audit mass, local feasibility and explicit effect assumptions.")
    if df.empty:
        st.info("Record or import audit rows first. You can also load a clearly labeled synthetic example.")
        if st.button("Load optimization example",key="opt_load_demo"):
            st.session_state.rows = demo_audit_rows()
            st.rerun()
        return

    df = df.copy()
    sources = df["data_source"].fillna("field") if "data_source" in df else pd.Series("field",index=df.index)
    options = []
    if (sources!="demo").any(): options.append("Field / imported audits")
    if (sources=="demo").any(): options.append("Synthetic demonstration")
    source = st.radio("Data source", options, horizontal=True, key="opt_data_source")
    demo = source == "Synthetic demonstration"
    cohort = df[sources.eq("demo") if demo else ~sources.eq("demo")].copy()
    if demo:
        st.warning("Synthetic demonstration: all masses, costs and effects are invented for testing. Not Earth Prize evidence.")
    site_values = cohort["site"].fillna("").map(lambda v: clean(v) or "Unnamed site") if "site" in cohort else pd.Series("Unnamed site",index=cohort.index)
    site = st.selectbox("School / site", sorted(site_values.unique()), key="opt_site")
    cohort = cohort[site_values.eq(site)]
    dates = sorted(set(cohort["date"].astype(str)))
    selected_dates = st.multiselect("Baseline audit dates", dates, default=dates, key=f"opt_dates_{hashlib.sha256(site.encode()).hexdigest()[:8]}")
    cohort = cohort[cohort["date"].astype(str).isin(selected_dates)]
    try:
        groups, stats = opportunities(cohort.to_dict("records"))
    except ValueError as exc:
        st.error(str(exc))
        return
    st.subheader("1. Verified opportunities")
    c = st.columns(4)
    c[0].metric("Measured sample",f"{stats['measured_kg']:.2f} kg")
    c[1].metric("Potentially correctable",f"{stats['eligible_kg']:.2f} kg")
    c[2].metric("Route unverified",f"{stats['unverified_kg']:.2f} kg")
    c[3].metric("Unweighed records",stats["unweighed_records"])
    st.caption("Mass totals describe only the selected sample. No automatic weekly or school-wide extrapolation. Special-waste records are excluded from intervention planning.")
    if stats["unverified_records"] or stats["unweighed_records"]:
        st.info("Collect missing weights and obtain staff/hauler confirmation of accepted routes. Unverified rows never enter the optimization.")
    if not groups:
        st.warning("No measured, verified sorting opportunity. Add weight, actual bin, independently verified target and rule evidence in the scanner or import template.")
        return
    st.dataframe(pd.DataFrame([{"Location":g.location,"Found":g.found,"Verified target":g.target,
                  "Outcome":g.kind,"Observed kg":g.mass,"Records":g.records} for g in groups]),hide_index=True,use_container_width=True)
    scope = hashlib.sha256(json.dumps([source,site,selected_dates,[(g.id,g.mass,g.records,g.climate_potential_kgco2e,g.climate_covered_kg) for g in groups]],sort_keys=True).encode()).hexdigest()[:16]
    climate_covered = stats["climate_covered_kg"]
    climate_eligible = stats["climate_eligible_kg"]
    with st.expander("Optional climate-impact screening (EPA WARM v16)",expanded=False):
        st.write("Compare modeled landfill and recycling/centralized composting routes using published U.S. national-average factors. Only independently coded, supported material and verified diversion routes are included. No estimate for contamination correction.")
        st.metric("Diversion mass with supported material factor",
                  f"{climate_covered:.2f} / {climate_eligible:.2f} kg",
                  help="Uncoded or unsupported materials are excluded, not treated as zero emissions.")
        if climate_eligible and climate_covered < climate_eligible:
            st.warning("Partial coverage: a climate-optimized plan may overlook uncoded material. Finish material verification before using this as an overall climate decision.")
        st.markdown(f"[Factor documentation: {SOURCE}]({SOURCE_URL})")
        climate_enabled = st.checkbox("Compare the conditional scenario: trash is landfilled; verified recycling/compost diversion is realized at the modeled facilities",
                                      value=demo, key=f"opt_warm_assumptions_{scope}",disabled=climate_covered<=0)
        st.caption("Screening estimate, not measured emissions, a GHG inventory, or local facility-specific life-cycle analysis. Factors and facility assumptions are fixed; scenario ranges reflect intervention effectiveness only. Extra intervention-equipment and operating emissions are not calculated.")
    climate_enabled = bool(climate_enabled and climate_covered > 0)
    if st.session_state.get("opt_scope") != scope:
        st.session_state.opt_scope = scope
        st.session_state.opt_actions = []
    actions = st.session_state.opt_actions
    labels = {g.id:g.label for g in groups}

    st.subheader("2. Feasible interventions")
    st.caption("Enter the full cost over a common planning horizon and a plausible lower/upper fraction of targeted waste corrected. For field data, document vendor/staff estimates and the basis for effectiveness. Do not assume that an intervention succeeds.")
    horizon = st.text_input("Common implementation / cost horizon", value="One pilot cycle", key="opt_horizon")
    if demo and st.button("Load synthetic intervention assumptions",key="opt_demo_actions"):
        st.session_state.opt_actions = demo_actions(groups)
        actions = st.session_state.opt_actions
    if actions:
        st.dataframe(pd.DataFrame([{"Intervention":a.name,"Cost ($)":a.cost,"Targets":", ".join(labels[t] for t in a.targets),
            "Low (%)":a.low*100,"High (%)":a.high*100,"Evidence / assumptions":a.evidence} for a in actions]),hide_index=True,use_container_width=True)
        drop = st.selectbox("Remove an intervention",["Select…"]+[a.name for a in actions],key="opt_remove_name")
        if st.button("Remove selected",key="opt_remove",disabled=drop=="Select…"):
            st.session_state.opt_actions = [a for a in actions if a.name != drop]
            st.rerun()
    with st.expander("Add a feasible intervention",expanded=not actions):
        with st.form("opt_add_action",clear_on_submit=True):
            name = st.text_input("Intervention name",placeholder="e.g. pair recycling and landfill bins")
            targets = st.multiselect("Target streams",list(labels),format_func=lambda k:labels[k])
            cost = st.number_input("Full intervention cost ($)",min_value=0.0,step=10.0,format="%.2f",value=None)
            low, high = st.slider("Fraction corrected, plausible range (%)",0,100,(0,0))
            evidence = st.text_area("Cost source and effect evidence/assumptions",placeholder="Staff quote, pilot result, or explicitly provisional assumption")
            confirmed = st.checkbox("Feasible with school/hauler approval; assumptions are documented")
            if st.form_submit_button("Add intervention"):
                if not name.strip() or not targets or cost is None or not evidence.strip() or not confirmed:
                    st.error("Complete all fields, including feasibility confirmation.")
                elif name.strip() in [a.name for a in actions] or len(actions)>=MAX_ACTIONS:
                    st.error(f"Use unique names and at most {MAX_ACTIONS} interventions.")
                else:
                    actions.append(Action(name.strip(),round(cost,2),tuple(targets),low/100,high/100,evidence.strip()))
                    st.rerun()
    if not actions:
        st.info("Add at least one feasible intervention (or load synthetic assumptions for the demonstration).")
        return

    st.subheader("3. Budget-constrained plan")
    left,right = st.columns(2)
    budget = left.number_input("Available budget ($)",min_value=0.0,value=300.0,step=25.0,format="%.2f",key="opt_budget")
    objectives = ["combined","diversion","contamination"] + (["climate"] if climate_enabled else [])
    objective = right.selectbox("Goal",objectives,format_func={
        "combined":"Corrected sorting mass (both outcomes)","diversion":"Trash-to-recovery diversion only",
        "contamination":"Contamination correction only","climate":"Modeled climate benefit (covered mass only)"}.get,key=f"opt_objective_{scope}_{climate_enabled}")
    unit = "kg CO₂e" if objective == "climate" else "kg"
    mode = st.radio("Planning policy",["low","mid"],format_func={"low":"Conservative: maximize lower bound","mid":"Midpoint scenario: maximize assumed central effect"}.get,horizontal=True,key="opt_mode")
    if not horizon.strip():
        st.error("Specify a common cost horizon.")
        return
    try:
        plans = enumerate_plans(groups,actions,budget,mode,objective)
        best = best_plan(plans)
        low = evaluate(groups,actions,best["selected"],"low",objective)
        mid = evaluate(groups,actions,best["selected"],"mid",objective)
        high = evaluate(groups,actions,best["selected"],"high",objective)
    except ValueError as exc:
        st.error(str(exc))
        return
    chosen = [actions[i] for i in best["selected"]]
    k = st.columns(3)
    k[0].metric("Planned spending",f"${best['cost']:,.2f}")
    k[1].metric("Objective at midpoint",f"{mid['value']:.2f} {unit}",help="Midpoint conditional on stated effect ranges")
    k[2].metric("Scenario bounds",f"{low['value']:.2f}–{high['value']:.2f} {unit}",help="Assumption range, not a statistical confidence interval")
    if not chosen:
        st.warning("No positive-benefit intervention is selected under this budget/policy. Consider measuring missing effects or changing the budget; do not reinterpret zero effects as proven.")
    else:
        st.dataframe(pd.DataFrame([{"Selected action":a.name,"Cost ($)":a.cost,"Effect lower":f"{a.low:.0%}","Effect upper":f"{a.high:.0%}"} for a in chosen]),hide_index=True,use_container_width=True)
    st.dataframe(pd.DataFrame([{"Outcome":label,"Lower kg":low[key],"Midpoint kg":mid[key],"Upper kg":high[key]}
        for key,label in [("diversion","Waste found in trash → verified recovery"),("contamination","Wrong contents corrected in recycling/compost")]]),hide_index=True,use_container_width=True)
    if climate_enabled:
        st.markdown("**Conditional greenhouse-gas comparison**")
        st.dataframe(pd.DataFrame([{"Scenario":label,"Modeled avoided kg CO₂e":p["climate"],
                        "Projected diverted kg with factor":p["climate_covered_diversion"],
                        "Total projected diverted kg":p["diversion"]}
            for label,p in [("Lower",low),("Midpoint",mid),("Upper",high)]]),hide_index=True,use_container_width=True)
        st.caption("Applies only to supported, independently coded material diverted from a conditional landfill baseline. No climate credit for contamination correction or uncoded mass.")
    st.caption("Overlap is modeled conservatively: for any shared waste stream, only the strongest selected fraction is counted. Neither synergy nor adverse spillovers are modeled. These are potential effects on the observed sample, not verified landfill reductions.")
    st.markdown("**Compare selection methods and spending choices**")
    base = frequent_baseline(groups,actions,budget,mode,objective)
    greedy = greedy_baseline(groups,actions,budget,mode,objective)
    st.dataframe(pd.DataFrame([{"Method":n,"Cost ($)":p["cost"],f"Goal ({unit})":p["value"],
            "Selected":", ".join(actions[i].name for i in p["selected"]) or "None"}
        for n,p in [("Largest record-count target (one action)",base),("Greedy marginal gain per dollar",greedy),("Exact budget optimization",best)]]),hide_index=True,use_container_width=True)
    st.caption("The count baseline uses saved record counts, not individual-item counts for aggregate CSV rows. All methods use the same assumptions and are limited to the same feasible budget.")
    with st.expander("Interactive decision visualizations", expanded=True):
        sc = st.radio("Waste-flow effect scenario", ["low","mid","high"],
                      format_func={"low":"Lower","mid":"Midpoint","high":"Upper"}.get,
                      index=1, horizontal=True, key="opt_flow_scenario")
        left, right = st.columns(2)
        left.plotly_chart(flow_figure(groups, actions, best["selected"], sc), use_container_width=True,
                          key="opt_flow", theme=None, config={"displayModeBar": False})
        right.plotly_chart(frontier_figure(plans, best, budget, unit, mode, actions), use_container_width=True,
                           key="opt_frontier", theme=None, config={"displayModeBar": False})
        st.caption("Flow shows only verified wrong-bin mass split into modeled correction and remaining incorrect mass. The frontier uses the selected optimization policy.")
    st.caption(f"Exact search evaluated {len(plans):,} feasible portfolios; chart shows nondominated cost/benefit choices up to your budget.")

    st.subheader("4. Which evidence should we gather next?")
    st.caption("Stress-test each effect range while holding other effects at midpoint. A changed plan or high regret flags a useful pilot to run first. This is not probabilistic value of information.")
    if st.button("Run decision sensitivity",key="opt_sensitivity"):
        st.session_state.opt_sensitivity_result = (scope, repr(actions), budget, objective, sensitivity(groups,actions,budget,objective))
    sr = st.session_state.get("opt_sensitivity_result")
    if sr and sr[:4] == (scope, repr(actions), budget, objective):
        sr_frame = pd.DataFrame(sr[4]).drop(columns=["max_endpoint_regret_kg" if objective=="climate" else "max_endpoint_regret_kgco2e"])
        st.dataframe(sr_frame,hide_index=True,use_container_width=True)

    payload = {"schema_version":2,"data_type":"synthetic demonstration" if demo else "field / imported",
               "site":site,"baseline_dates":selected_dates,"cost_horizon":horizon,"budget":budget,
               "objective":objective,"objective_unit":unit,"policy":mode,"sample_stats":stats,"groups":[asdict(g) for g in groups],
               "actions":[asdict(a) for a in actions],"selected":[a.name for a in chosen],
               "bounds":{"lower":low,"midpoint":mid,"upper":high},
               "baseline_comparisons":{"record_count":base,"greedy":greedy},
               "model":"Max effect per shared stream; no extrapolation; conditional on inputs.",
               "climate_screen":{"enabled":climate_enabled,"source":SOURCE,"source_url":SOURCE_URL,
                  "factors_mtco2e_per_us_short_ton":FACTORS if climate_enabled else {},
                  "short_ton_kg":SHORT_TON_KG,"assumption":"Conditional national-average landfill versus recycling/centralized composting; effects not verified; partial coverage reported; no GHG inventory; intervention equipment and operating emissions not calculated."}}
    if not climate_enabled:
        # Do not export calculated climate results without the explicit scenario acknowledgement.
        for p in [low,mid,high,base,greedy]:
            p.pop("climate",None)
            p.pop("climate_covered_diversion",None)
        for group in payload["groups"]:
            group.pop("climate_potential_kgco2e",None)
    plan_id = hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()[:16]
    payload["plan_id"] = plan_id
    st.session_state.latest_opt_plan = {"id":plan_id,"demo":demo}
    st.download_button("Export reproducible plan (JSON)",json.dumps(payload,indent=2),
                       file_name=f"wastewise_plan_{plan_id}.json",mime="application/json")
    st.caption(f"Plan ID: {plan_id}. Record this ID when you run a follow-up pilot.")


FOLLOWUP_COLUMNS = ["block","before_meals","before_landfill_kg","before_contamination_kg",
    "after_meals","after_landfill_kg","after_contamination_kg",
    "control_before_meals","control_before_landfill_kg","control_before_contamination_kg",
    "control_after_meals","control_after_landfill_kg","control_after_contamination_kg"]


def render_validation():
    st.header("Measure intervention impact")
    st.caption("Compare matched cafeteria audit periods, using measured waste per 100 meals. Match weekday, menu, collection duration and sorting protocol when possible.")
    source = st.radio("Follow-up data source",["Measured field data","Synthetic example"],horizontal=True,key="validation_source")
    demo = source=="Synthetic example"
    latest = st.session_state.get("latest_opt_plan",{})
    default_id = latest.get("id","") if latest.get("demo")==demo else ""
    plan_id = st.text_input("Previously exported plan ID",value=default_id,key=f"validation_plan_{demo}")
    metric = st.radio("Measure",["landfill","contamination"],format_func={"landfill":"Landfill mass","contamination":"Mis-sorted material in recovery bins"}.get,horizontal=True,key="validation_metric")
    controlled = st.checkbox("Include matched comparison-site audits",key="validation_control")
    st.download_button("Download matched-audit CSV template",pd.DataFrame(columns=FOLLOWUP_COLUMNS).to_csv(index=False),
        file_name="wastewise_followup_template.csv",mime="text/csv")
    if demo:
        st.warning("Synthetic data. Do not report the following results as actual environmental impact.")
        rows=[]
        for i in range(6):
            rows.append({"block":f"Example {i+1}","before_meals":100+i*5,"after_meals":105+i*5,
                         "before_landfill_kg":15+i,"after_landfill_kg":11+i*.6,
                         "before_contamination_kg":5+i*.2,"after_contamination_kg":3+i*.15,
                         "control_before_meals":100,"control_after_meals":100,
                         "control_before_landfill_kg":15+i,"control_after_landfill_kg":14.5+i,
                         "control_before_contamination_kg":5,"control_after_contamination_kg":4.8})
        frame=pd.DataFrame(rows)
    else:
        upload = st.file_uploader("Upload completed matched-audit CSV",type="csv",key="validation_upload")
        if not upload:
            st.info("Download the template and enter one row per independent matched audit block. Control columns may remain blank when not used.")
            return
        try:
            frame = pd.read_csv(upload)
        except Exception as exc:
            st.error(f"Could not read CSV: {exc}")
            return
    if len(frame)>500:
        st.error("Use at most 500 independent matched blocks.")
        return
    st.dataframe(frame,hide_index=True,use_container_width=True)
    if not plan_id.strip():
        st.info("Enter the original plan ID to link follow-up results to a chosen intervention.")
        return
    try:
        result = paired_impact(frame.to_dict("records"),metric,controlled)
    except ValueError as exc:
        st.error(str(exc))
        return
    a,b,c=st.columns(3)
    a.metric("Mean reduction",f"{result['effect']:.2f} kg / 100 meals")
    b.metric("Independent matched blocks",result["blocks"])
    c.metric("95% block-bootstrap interval",f"{result['interval'][0]:.2f} to {result['interval'][1]:.2f}" if result["interval"] else "Need ≥5 blocks")
    st.bar_chart(pd.DataFrame({"block":frame["block"],"Reduction kg / 100 meals":result["block_effects"]}).set_index("block"))
    st.caption("Positive values indicate reduction; negative values indicate an increase. Equal-weighted matched blocks; the comparison-site option subtracts change at the comparison site. Small samples and unmatched confounders limit inference; this does not establish causation.")
    st.download_button("Export follow-up results",json.dumps({"plan_id":plan_id.strip(),"data_type":source,"metric":metric,
        "units":"kg per 100 meals","result":result,"records":frame.fillna("").to_dict("records")},indent=2,default=str),
        file_name="wastewise_followup_results.json",mime="application/json")


CALIBRATION_COLUMNS = ["block","before_meals","before_target_problem_kg","after_meals","after_target_problem_kg",
    "control_before_meals","control_before_target_problem_kg","control_after_meals","control_after_target_problem_kg"]


def render_calibration():
    st.divider()
    st.subheader("Calibrate the next plan from a focused pilot")
    st.caption("Measure the same verified problem stream before and after testing one intervention (or a named package). Do not attribute results from a combined package to its individual actions.")
    name=st.text_input("Tested action or package",key="cal_action")
    stream=st.text_input("Exact target stream and location",placeholder="e.g. clean accepted bottles found in cafeteria trash",key="cal_stream")
    use_control=st.checkbox("Use matched comparison site",key="cal_control")
    st.download_button("Download calibration CSV template",pd.DataFrame(columns=CALIBRATION_COLUMNS).to_csv(index=False),
                       file_name="wastewise_calibration_template.csv",mime="text/csv")
    upload=st.file_uploader("Upload measured target-stream pilot CSV",type=["csv"],key="cal_upload")
    if not upload:
        return
    if not name.strip() or not stream.strip():
        st.info("Enter the tested intervention and specific target stream.")
        return
    try:
        data=pd.read_csv(upload)
        if len(data)>500:
            raise ValueError("Use at most 500 independent matched blocks.")
        result=calibrate_effect(data.to_dict("records"),use_control)
    except Exception as exc:
        st.error(f"Calibration failed: {exc}")
        return
    st.metric("Observed relative correction",f"{result['effect']:.1%}")
    ci=result["interval"]
    if ci:
        st.write(f"95% paired-block bootstrap interval: {ci[0]:.1%} to {ci[1]:.1%}")
    else:
        st.info("At least five independent blocks with sufficient baseline mass are required for the interval.")
    suggested=result["planner_candidate_range"]
    if suggested:
        st.success(f"Candidate input range for this same action and stream: {suggested[0]:.1%}–{suggested[1]:.1%}. Enter it only after reviewing differences in context and the study design.")
    else:
        st.warning("No automatic planner range suggested. Insufficient data, possible worsening, or a control-adjusted result outside the fractional model requires review.")
    st.caption("The ratio is a measured association and the bootstrap interval reflects matched-block variability, not all bias or uncertainty. Use site-specific judgment before transferring estimates to another school.")
    st.download_button("Export calibration evidence",json.dumps({"action":name,"target_stream":stream,
        "result":result,"records":data.fillna("").to_dict("records")},indent=2,default=str),
        file_name="wastewise_calibration_evidence.json",mime="application/json")
