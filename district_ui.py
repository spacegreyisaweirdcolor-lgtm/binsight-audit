"""Multi-school planner: combine portable, independently exported site plans."""
import hashlib
import json
import pandas as pd
import streamlit as st

from optimize_engine import Opportunity, Action
from decision_visuals import district_policy_figure
from district_engine import MAX_SITES, SitePlan, import_site_plan, plan_district, serialize_site, objective_mass


def district_demo_sites():
    """Invented school samples, deliberately not historical AAPS data."""
    schools=[]
    for name,recycle,food,contam,other in [
        ("Demo school A",12.,55.,3.,30.),
        ("Demo school B",20.,40.,5.,35.),
        ("Demo school C",28.,22.,7.,43.),
    ]:
        stem=name[-1]
        groups=tuple(Opportunity(f"{stem}-{key}",name,"Cafeteria demo",found,target,mass,1)
                     for key,found,target,mass in [
                         ("recycle","Trash","Recycling",recycle),
                         ("food","Trash","Compost",food),
                         ("contamination","Recycling","Trash",contam)])
        evidence="Synthetic assumptions only; not a staff quote, approved service or measured outcome."
        actions=(Action("Paired bins and tailored prompts",90,(f"{stem}-recycle",f"{stem}-contamination"),.12,.40,evidence),
                 Action("Rinse/empty station and staff coordination",180,(f"{stem}-recycle",),.20,.60,evidence),
                 Action("Compost collection (hypothetical approved package)",250,(f"{stem}-food",),.25,.60,evidence),
                 Action("Staffed compost pilot (hypothetical approved package)",400,(f"{stem}-food",),.45,.85,evidence),
                 Action("Sorting signs",35,(f"{stem}-recycle",f"{stem}-contamination"),0,.20,evidence))
        schools.append(SitePlan(name,"One demonstration pilot cycle","synthetic demonstration",
                                f"synthetic-site-{stem}",("2026-12-01",),groups,actions,recycle+food+contam+other))
    return tuple(schools)


def render_district():
    st.header("District allocation")
    st.caption("Allocate a shared budget across independent school intervention plans. Compare physical waste recovery with balanced modeled opportunity coverage.")
    mode = st.radio("District data source",["Upload school-plan JSONs","Synthetic district demonstration"],
                    horizontal=True,key="district_source")
    demo = mode=="Synthetic district demonstration"
    if demo:
        st.warning("Synthetic demonstration. The three generic school samples, costs and effects are invented. They are not historical AAPS audits and do not demonstrate real environmental impact.")
        sites=district_demo_sites()
    else:
        st.info("In Optimize, prepare a named school's measured, verified audit and candidate actions, document its cost/effect assumptions, and export its plan JSON. Repeat for each school. District allocation re-optimizes all candidate actions, not just the previously selected ones.")
        uploads=st.file_uploader(f"Upload 2–{MAX_SITES} school-plan JSONs",type=["json"],accept_multiple_files=True,key="district_upload")
        if not uploads:
            return
        if not 2<=len(uploads)<=MAX_SITES:
            st.error(f"Upload between 2 and {MAX_SITES} site plans.")
            return
        try:
            sites=[]
            for f in uploads:
                if f.size>1_000_000:
                    raise ValueError("School-plan file exceeds the 1 MB limit.")
                sites.append(import_site_plan(json.loads(f.getvalue())))
            sites=tuple(sites)
        except (ValueError,UnicodeError,TypeError,RecursionError) as exc:
            st.error(f"Import failed: {exc}")
            return
        if any(s.source=="synthetic demonstration" for s in sites):
            st.warning("At least one imported site plan is synthetic. A mixed set cannot be optimized.")
    scope=hashlib.sha256(json.dumps([(s.site,s.plan_id,s.source) for s in sites]).encode()).hexdigest()[:12]
    st.subheader("1. School inputs")
    st.dataframe(pd.DataFrame([{"School":s.site,"Source plan":s.plan_id,"Data source":s.source,
        "Baseline dates":", ".join(s.dates),"Cost horizon":s.horizon,"Measured sample kg":s.measured_kg,
        "Diversion opportunity kg":objective_mass(s,"diversion"),"Contamination opportunity kg":objective_mass(s,"contamination"),
        "Feasible action options":len(s.actions)} for s in sites]),hide_index=True,use_container_width=True)
    st.caption("Compare samples only if audit exposure, collection protocol, and implementation/cost horizon are comparable. No enrollment scaling or district-wide extrapolation. The school files' content hashes check integrity, not whether routes or assumptions are true.")
    comparable=st.checkbox("I confirm comparable audit scope and cost horizon, separate site waste streams, and jointly feasible actions",
                            value=demo,key=f"district_comparable_{scope}")
    if not comparable:
        st.info("Confirm data and operational comparability before solving. Do not use dissimilar sample sizes as a district spending ranking.")
        return

    st.subheader("2. Shared budget and objective")
    c1,c2=st.columns(2)
    budget=c1.number_input("District budget ($)", min_value=0., value=1000., step=50.,format="%.2f",key="district_budget")
    objective=c2.selectbox("District goal",["diversion","combined","contamination"],format_func={
        "diversion":"Trash-to-recovery mass","combined":"Corrected sorting mass (both outcomes)",
        "contamination":"Contamination correction mass"}.get,key="district_goal")
    policy=st.radio("District effect policy",["low","mid"],format_func={
        "low":"Conservative lower-bound","mid":"Midpoint assumptions"}.get,horizontal=True,key="district_policy")
    use_caps=st.checkbox("Apply school-specific spending caps",key="district_caps")
    caps={}
    if use_caps:
        with st.expander("School budget limits",expanded=True):
            for i,s in enumerate(sites):
                v=st.number_input(f"Maximum allocation for {s.site} ($)",min_value=0.,value=float(budget),step=25.,
                                  format="%.2f",key=f"district_cap_{scope}_{i}")
                caps[s.site]=round(v,2)
    st.caption("Balanced coverage maximizes the minimum fraction of each school's verified opportunity corrected, then maximizes total modeled corrected mass. It is not a demographic equity measure or a statement of equal need. Climate screening remains in the individual-school tab.")
    signature=hashlib.sha256(json.dumps([scope,budget,objective,policy,caps],sort_keys=True).encode()).hexdigest()[:16]
    if st.button("Optimize district allocation",type="primary",key="district_run"):
        try:
            result=plan_district(sites,round(budget,2),policy,objective,caps)
            st.session_state.district_result=(signature,result)
        except (ValueError,RuntimeError) as exc:
            st.session_state.district_result=None
            st.error(str(exc))
    result_state=st.session_state.get("district_result")
    if not result_state or result_state[0]!=signature:
        st.info("Run the district optimizer to compare allocation policies.")
        return
    result=result_state[1]
    st.subheader("3. Allocation policy comparison")
    labels={"equal":"Rigid equal budget split","mass":"Pooled maximum physical mass","balanced":"Balanced modeled opportunity coverage"}
    sc=st.columns(3)
    for i,k in enumerate(("equal","mass","balanced")):
        p=result[k]
        sc[i].metric(labels[k],f"{p['policy_kg']:.2f} kg",help="Modeled correction for selected sample and effect policy")
        sc[i].caption(f"Cost: ${p['cost']:,.2f} · minimum site coverage: {p['min_coverage']:.1%}")
    st.dataframe(pd.DataFrame([{"Policy":labels[k],"Spend ($)":p["cost"],"Selected-policy kg":p["policy_kg"],
        "Lower kg":p["lower_kg"],"Midpoint kg":p["midpoint_kg"],"Upper kg":p["upper_kg"],
        "Minimum site opportunity corrected (%)":p["min_coverage"]*100} for k,p in result.items() if k in labels]),
        hide_index=True,use_container_width=True)
    st.caption("Equal splitting leaves any unspent school allocation unshared. Pooled policies may reallocate it. Effect bounds are scenarios conditional on assumptions, not confidence intervals.")
    st.plotly_chart(district_policy_figure(result), use_container_width=True, key="district_tradeoff",
                    theme=None, config={"displayModeBar": False})
    choice=st.radio("Inspect allocation",["mass","balanced","equal"],format_func=labels.get,horizontal=True,key="district_policy_view")
    chosen=result[choice]
    detail=pd.DataFrame([{"School":p["site"],"Selected actions":", ".join(p["selected"]) or "None",
        "Allocation ($)":p["cost"],"Available opportunity kg":p["opportunity_kg"],"Modeled goal kg":p["policy_kg"],
        "Coverage (%)":p["coverage"]*100,"Diversion kg":p["diversion_kg"],"Contamination correction kg":p["contamination_kg"]}
        for p in chosen["by_site"]])
    st.dataframe(detail,hide_index=True,use_container_width=True)
    st.bar_chart(detail.set_index("School")[["Modeled goal kg"]])
    coverage=pd.DataFrame([{"School":p["site"],"Coverage (%)":p["coverage"]*100} for p in chosen["by_site"]])
    st.bar_chart(coverage.set_index("School"))
    st.caption("A higher total can leave some schools with low modeled coverage. Actual need, enrollment and affordability require evidence beyond the objective.")
    s=result["search"]
    st.caption(f"Exact sparse frontier search: {sum(s['local_feasible_portfolios']):,} feasible local portfolios; {s['mass_final_states']:,} nondominated district cost/value states; {s['transitions']:,} DP transitions (both policies).")

    payload={"schema_version":"district-1","source":sites[0].source,"objective":objective,"effect_policy":policy,
             "budget_usd":round(budget,2),"school_caps_usd":caps,"selected_policy":choice,
             "comparability_attested":True,"sites":[serialize_site(s) for s in sites],"result":result,
             "limitations":"Conditional physical correction on measured samples; no annual extrapolation, climate objective, demographic equity inference, cross-site synergies or operational dependencies. Approvals/effects user-attested; verify prospectively."}
    rid=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()[:16]
    payload["district_plan_id"]=rid
    pilots=[]
    for p in chosen["by_site"]:
        pilot=hashlib.sha256(f"{rid}|{p['site']}".encode()).hexdigest()[:16]
        pilots.append({"site":p["site"],"pilot_plan_id":pilot,"action_package":p["selected"]})
    payload["site_pilot_ids"]=pilots
    st.download_button("Export reproducible district plan (JSON)",json.dumps(payload,indent=2),
                       file_name=f"wastewise_district_{rid}.json",mime="application/json")
    st.dataframe(pd.DataFrame(pilots),hide_index=True,use_container_width=True)
    st.caption(f"District plan ID: {rid}. Use each school's pilot plan ID for that school's matched before/after evaluation. Do not pool different sites without a valid common measurement design.")
