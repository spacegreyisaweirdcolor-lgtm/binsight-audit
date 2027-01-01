"""Streamlit adaptive planning lab. All demo and field state is separately labeled."""
import json
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from adaptive_engine import MAX_ADAPTIVE_ACTIONS, SIGNALS, credible_set
from adaptive_session import demo_site_plan, model_from_config, export_checkpoint, resume_checkpoint, pilot_summary
from district_engine import import_site_plan
from decision_visuals import style, MINT, ICE, AMBER, MUTED
from optimize_ui import CALIBRATION_COLUMNS

SESSION_KEY = "raio_session"
GOALS = {"combined":"Correct sorting mass", "diversion":"Divert trash to recovery",
         "contamination":"Correct contamination"}
DISCLAIMER = ("Conditional on independent, three-point low/mid/high effectiveness priors, "
              "a Gaussian noisy pilot estimator grouped into five signal bands, fixed verified sample mass "
              "and non-additive maximum effect per shared stream. This is not measured impact or proof of causation.")


def _read_upload(upload):
    if upload.size>2_000_000:
        raise ValueError("JSON exceeds 2 MB.")
    return json.loads(upload.getvalue())


def _setup():
    source=st.radio("Adaptive data source",["Synthetic demonstration","Own exported school plan","Resume saved RAIO checkpoint"],
                    horizontal=True,key="raio_source")
    if source=="Resume saved RAIO checkpoint":
        f=st.file_uploader("RAIO checkpoint JSON",type=["json"],key="raio_resume")
        if f and st.button("Resume adaptive session",type="primary",key="raio_resume_go"):
            try:
                st.session_state[SESSION_KEY]=resume_checkpoint(_read_upload(f))
                st.rerun()
            except (ValueError,TypeError,UnicodeError,RecursionError) as e:
                st.error(str(e))
        return
    demo=source=="Synthetic demonstration"
    if demo:
        plan=demo_site_plan()
        st.warning("Synthetic example only: invented audit masses, intervention costs, effectiveness ranges and pilot precision. No field outcomes are claimed.")
    else:
        st.info("In Optimize, select your verified school audit, document feasible interventions and export its plan JSON. Adaptive Lab reads the original candidate actions, not just the old chosen portfolio.")
        f=st.file_uploader("Previously exported single-school plan JSON",type=["json"],key="raio_plan")
        if not f:
            return
        try:
            plan=_read_upload(f)
            site=import_site_plan(plan)
            if site.source!="field / imported":
                raise ValueError("Use a field/imported school plan here; synthetic inputs belong in the built-in demonstration.")
        except (ValueError,TypeError,UnicodeError,RecursionError) as e:
            st.error(str(e))
            return
    site=import_site_plan(plan)
    if len(site.actions)>MAX_ADAPTIVE_ACTIONS:
        st.error(f"Adaptive Lab supports at most {MAX_ADAPTIVE_ACTIONS} interventions. Export a smaller, explicitly compatible candidate set from Optimize.")
        return
    st.markdown(f"**{site.site}** · {site.horizon} · {len(site.actions)} candidate interventions")
    left,right=st.columns(2)
    raw_budget=plan.get("budget",300.)
    try:
        suggested_budget=max(0.,min(1_000_000.,float(raw_budget)))
    except (TypeError,ValueError,OverflowError):
        suggested_budget=300.
    budget=left.number_input("Total budget for pilots + implementation ($)",min_value=0.,max_value=1_000_000.,
                             value=75. if demo else suggested_budget,
                             step=5.,format="%.2f",key="raio_budget")
    goal=right.selectbox("Adaptive objective",list(GOALS),format_func=GOALS.get,key="raio_goal")
    left,right=st.columns(2)
    prior=left.selectbox("Initial effect prior",["middle_weighted","uniform"],
                         format_func={"middle_weighted":"25% lower / 50% middle / 25% upper","uniform":"Equal weight on each of three states"}.get,key="raio_prior")
    credible=right.selectbox("Joint posterior scenario coverage",[.9,.95,1.],format_func=lambda v:f"{v:.0%}",key="raio_cred")
    depth=st.radio("Pilot planning lookahead",[1,2],index=1,format_func=lambda n:f"Up to {n} future pilot"+("s" if n==2 else ""),
                   horizontal=True,key="raio_depth")
    if credible==1.:
        st.caption("Full support is retained. Learning may not improve worst-case regret if all original states remain possible.")
    st.caption("The prior weights are explicit modeling assumptions, not fitted probabilities. The credible set consists of highest-probability joint states, including boundary ties.")
    ids=[i for i,a in enumerate(site.actions) if a.low<a.high]
    selected=st.multiselect("Which interventions can be tested in a focused information pilot?",ids,default=ids if demo else [],
                            format_func=lambda i:site.actions[i].name,key="raio_pilot_choices")
    pilots=[]
    for i in selected:
        a=site.actions[i]
        st.markdown(f"**{a.name}** · deployment $"+f"{a.cost:.2f} · assumed effect {a.low:.0%}–{a.high:.0%}")
        c1,c2=st.columns(2)
        pc=c1.number_input(f"Pilot-only cost ($) · {a.name}",min_value=0.,max_value=1_000_000.,value=5. if demo else None,
                           step=5.,format="%.2f",key=f"raio_cost_{site.plan_id}_{i}")
        se=c2.number_input(f"Expected estimator SE (percentage points) · {a.name}",min_value=1.,max_value=50.,value=4. if demo else None,
                           step=1.,key=f"raio_se_{site.plan_id}_{i}")
        note=st.text_input(f"Pilot design / cost and precision basis · {a.name}",
                           value="Invented small pilot cost and precision for demonstration." if demo else "",
                           key=f"raio_basis_{site.plan_id}_{i}")
        pilots.append({"action":i,"cost":pc,"se":None if se is None else se/100,"evidence":note})
    notes=st.text_area("Assumptions and implementation constraints",value=(
        "Illustrative independent priors; pilot tests the same action and targeted streams; pilot benefits are not credited." if demo else ""),
        key="raio_assumptions")
    confirm=st.checkbox("I confirm these actions can be implemented jointly, pilots isolate the same target streams, "
                        "the costs cover one common horizon and pilot spending is additional (no double-counted refund or benefit).",
                        value=demo,key="raio_confirm_setup")
    if st.button("Start adaptive planning",type="primary",key="raio_start"):
        if not confirm:
            st.error("Confirm the study and spending assumptions first.")
            return
        config={"schema":"raio-config-1","site_plan":plan,"initial_budget":budget,"objective":goal,
                "prior":prior,"credible":credible,"depth":depth,"pilots":pilots,"assumptions":notes}
        try:
            model_from_config(config)
            st.session_state[SESSION_KEY]={"config":config,"events":[]}
            st.rerun()
        except (ValueError,TypeError,RecursionError) as e:
            st.error(str(e))


def _decision_label(d):
    if d["decision"]=="pilot":
        return "Pilot: "+str(d["pilot"])
    if d["decision"]=="deploy":
        return "Implement: "+(", ".join(d["actions"]) or "no actions")
    return "Pause for review"


def _risk_chart(options, chosen):
    names=["Implement now" if d["decision"]=="deploy" else "Pilot: "+d["pilot"] for d in options]
    chosen_index=next(i for i,d in enumerate(options) if d["decision"]==chosen["decision"] and d["pilot"]==chosen["pilot"])
    names=[("Chosen · " if i==chosen_index else "")+name for i,name in enumerate(names)]
    v=[d["worst_expected_regret_kg"] for d in options]
    fig=go.Figure(go.Bar(x=v,y=names,orientation="h",marker_color=[MINT if i==chosen_index else MUTED for i in range(len(v))],
                         text=[f"{x:.2f} kg" for x in v],textposition="auto",
                         customdata=[[d["posterior_mean_goal_kg"],d["posterior_mean_spend_usd"]] for d in options],
                         hovertemplate="%{y}<br>Worst expected regret: %{x:.2f} kg<br>Posterior mean goal: %{customdata[0]:.2f} kg<br>Posterior mean spend: $%{customdata[1]:,.2f}<extra></extra>"))
    fig=style(fig,"Which decision limits regret? · Lower is better",max(330,95+42*len(names)))
    fig.update_layout(xaxis_title="Worst conditional-expected regret (kg)",yaxis=dict(autorange="reversed",automargin=True))
    return fig


def _posterior_chart(model,weights):
    now=model.marginals(weights)
    labels=[a.name for a in model.actions]
    fig=go.Figure()
    for j,name,color in [(0,"Lower",AMBER),(1,"Middle",ICE),(2,"Upper",MINT)]:
        values=[p[j] if len(p)==3 else (p[0] if j==1 else 0) for p in now]
        fig.add_trace(go.Bar(name=name,x=[v*100 for v in values],y=labels,orientation="h",marker_color=color,
                             hovertemplate="%{y}<br>"+name+": %{x:.1f}%<extra></extra>"))
    fig=style(fig,"Posterior belief in each action's effect state",max(340,115+44*len(labels)))
    fig.update_layout(barmode="stack",xaxis=dict(title="Posterior probability (%)",range=[0,100]),
                      yaxis=dict(autorange="reversed",automargin=True),
                      legend=dict(orientation="h",y=1.03,yanchor="bottom"),margin=dict(l=30,r=28,t=90,b=50))
    return fig


def _record(config, site, model, events, available, remaining, decision):
    demo=site.source=="synthetic demonstration"
    eligible=[i for i in available if model.pilots[i].cost<=remaining+1e-10]
    if not eligible:
        st.caption("No remaining configured pilot is affordable. You can export the current plan.")
        return
    st.markdown("### Record the next completed pilot")
    st.caption("You may record the recommended pilot or another affordable configured pilot. This deducts actual spending and updates beliefs; a recorded pilot never counts as a full intervention deployment.")
    desired=decision.get("pilot_index") if decision else None
    if desired not in eligible:
        desired=eligible[0]
    i=st.selectbox("Pilot performed",eligible,index=eligible.index(desired),format_func=lambda j:model.actions[j].name,
                   key=f"raio_record_action_{len(events)}_{site.plan_id}")
    p=model.pilots[i]; a=model.actions[i]
    st.write(f"Targeted effect states: {a.low:.0%}, {a.mid:.0%}, {a.high:.0%}. Planned pilot cost: ${p.cost:,.2f}.")
    summary=None
    if not demo:
        st.download_button("Matched target-stream CSV template",
                           pd.DataFrame(columns=CALIBRATION_COLUMNS).to_csv(index=False),
                           file_name="raio_pilot_template.csv",mime="text/csv",key="raio_template")
        controlled=st.checkbox("Pilot CSV includes matched comparison site",key=f"raio_control_{len(events)}")
        upload=st.file_uploader("Optional: calculate effect and SE from measured matched-block CSV",type=["csv"],key=f"raio_csv_{len(events)}_{i}")
        if upload:
            try:
                if upload.size>1_000_000:
                    raise ValueError("Pilot CSV exceeds 1 MB.")
                frame=pd.read_csv(upload)
                summary=pilot_summary(frame.to_dict("records"),controlled)
                st.info(f"Measured estimate {summary['effect']:.1%}; paired-bootstrap SE {summary['bootstrap_se']*100:.2f} percentage points, {summary['blocks']} blocks. "
                        f"Model SE {summary['model_se']*100:.2f} points (minimum 1 point). Review matching and confounding.")
                if summary["interval"] and (summary["interval"][0]<0 or summary["interval"][1]>1):
                    st.warning("The bootstrap interval extends outside the nonnegative effect model; recording this pilot will pause planning for review.")
            except Exception as e:
                st.error(f"Cannot calibrate this CSV: {e}")
                return
    suffix=f"{site.plan_id}_{len(events)}_{i}_{'csv' if summary else 'manual'}"
    with st.form(f"raio_record_form_{suffix}"):
        c1,c2,c3=st.columns(3)
        effect=c1.number_input("Observed relative correction (%)" if not demo else "Simulated relative correction (%)",
                              value=summary["effect"]*100 if summary else (a.high*100 if demo else None),
                              step=5.,format="%.2f",key=f"raio_observation_{suffix}",disabled=bool(summary))
        se=c2.number_input("Actual estimator SE (percentage points)",min_value=1.,max_value=50.,
                           value=summary["model_se"]*100 if summary else (p.se*100 if demo else None),
                           step=1.,key=f"raio_obs_se_{suffix}",disabled=bool(summary))
        paid=c3.number_input("Actual pilot-only spending ($)",min_value=0.,max_value=float(remaining),
                            value=min(p.cost,remaining),step=5.,format="%.2f",key=f"raio_paid_{suffix}")
        note=st.text_input("Evidence reference / pilot design and target match",
                           value="Simulated pilot result; not an observation." if demo else "",key=f"raio_record_note_{suffix}")
        attested=st.checkbox("This is a synthetic signal." if demo else
                              "I confirm a completed, independently measured, scoped pilot with independent matched blocks and documented estimator uncertainty.",
                              value=demo,key=f"raio_record_attest_{suffix}")
        submitted=st.form_submit_button("Apply pilot and recompute",type="primary")
    if submitted:
        if not attested or not note.strip() or effect is None or se is None:
            st.error("Complete the evidence, precision and attestation fields.")
            return
        event={"pilot_index":i,"estimate":effect/100,"se":se/100,"paid_usd":round(paid,2),"evidence":note}
        if summary:
            event["matched_block_summary"]=summary
        try:
            updated=events+[event]
            model.replay(config["initial_budget"],updated)
            st.session_state[SESSION_KEY]={"config":config,"events":updated}
            st.rerun()
        except (ValueError,TypeError) as e:
            st.error(str(e))


def render_adaptive():
    st.markdown("""
<div class="studio-intro">
  <div><h2>Adaptive intervention lab</h2><p>Spend on the intervention, or spend to learn which intervention is worth implementing?</p></div>
  <div class="studio-note">RAIO<br><small>Decision under uncertainty</small></div>
</div>
""",unsafe_allow_html=True)
    st.caption("Regret-Aware Adaptive Intervention Optimization · Bayesian learning, robust regret, active pilot selection and sequential budget planning.")
    state=st.session_state.get(SESSION_KEY)
    if not state:
        _setup()
        return
    config,events=state["config"],state["events"]
    try:
        site,model=model_from_config(config)
        weights,remaining,available,pause=model.replay(config["initial_budget"],events)
        demo=site.source=="synthetic demonstration"
        if demo:
            st.warning("SYNTHETIC DEMO: all observations, effectiveness, costs and pilot outcomes here are invented. This is not measured environmental impact.")
        st.markdown(f"**{site.site}** · {site.horizon} · {GOALS[model.objective]}")
        cred=credible_set(weights,model.credible)
        c1,c2,c3,c4=st.columns(4)
        c1.metric("Remaining budget",f"${remaining:,.2f}")
        c2.metric("Pilot spending",f"${config['initial_budget']-remaining:,.2f}")
        c3.metric("Completed pilots",len(events))
        c4.metric("Credible joint scenarios",f"{len(cred)} / {len(weights)}")
        st.caption(f"Actual posterior coverage of risk set: {weights[cred].sum():.2%}. {DISCLAIMER}")
        risk=None; snapshot=None
        if pause:
            st.error(f"Planning paused: {pause} The pilot cost remains in the ledger. Export it and review the underlying model before beginning a new plan.")
        else:
            risk=model.plan(remaining,weights,available,config["depth"])
            chosen=model.describe(risk)
            options=risk.options
            immediate=next(d for d in options if d["decision"]=="deploy")
            snapshot={"recommendation":chosen,"alternatives":list(options)}
            with st.container(border=True):
                if risk.kind=="pilot":
                    st.markdown("### Next decision: run an information pilot")
                    st.markdown(f"**{chosen['pilot']}** · budgeted pilot cost ${chosen['pilot_cost_usd']:,.2f}")
                    st.write("The best available conditional policy delays implementation until the pilot's noisy evidence is observed.")
                else:
                    st.markdown("### Next decision: implement without another pilot")
                    st.markdown("**"+(", ".join(chosen["actions"]) or "No positive-benefit package chosen")+"**")
                    st.write(f"Selected modeled implementation cost: ${chosen['implementation_cost_usd']:,.2f}.")
                r1,r2,r3=st.columns(3)
                r1.metric("Worst expected regret",f"{chosen['worst_expected_regret_kg']:.2f} kg",
                          delta=f"{chosen['worst_expected_regret_kg']-immediate['worst_expected_regret_kg']:+.2f} kg vs implement now",
                          delta_color="inverse")
                r2.metric("Posterior mean modeled goal",f"{chosen['posterior_mean_goal_kg']:.2f} kg")
                r3.metric("Posterior mean future spending",f"${chosen['posterior_mean_spend_usd']:,.2f}")
                st.caption("Regret compares each policy to a perfect-information implementation with the same full remaining budget in that world, then averages over noisy future signals conditional on that world and takes the maximum across the current credible set. The pilot's cost is subtracted before choosing subsequent interventions.")
            st.plotly_chart(_risk_chart(options,chosen),theme=None,key="raio_risks",use_container_width=True,config={"displayModeBar":False})
            st.dataframe(pd.DataFrame([{"First decision":_decision_label(d),"Worst expected regret kg":d["worst_expected_regret_kg"],
                "Mean regret kg":d["posterior_mean_regret_kg"],"Mean modeled goal kg":d["posterior_mean_goal_kg"],
                "Mean spending $":d["posterior_mean_spend_usd"]} for d in options]),hide_index=True,use_container_width=True)
            if risk.kind=="pilot":
                st.markdown("#### Contingent decisions after the proposed pilot")
                st.dataframe(pd.DataFrame([{"Pilot signal":b["signal"],"Predictive probability (%)":100*b["probability"],
                                            "Next conditional decision":_decision_label(b["next"])}
                                           for b in chosen["branches"]]),hide_index=True,use_container_width=True)
                st.caption("Out-of-range prospective signals trigger review instead of automatic deployment. Categories use thresholds halfway between modeled effect states. A real matched-block interval outside the model also pauses planning; this extra review rule is not included in the prospective signal probabilities.")
                with st.expander("Full conditional lookahead tree"):
                    st.json(chosen)
            st.caption(f"Finite exact search: {len(weights)} joint effect states and {len(model.masks)} possible implementation subsets before budget filtering. "
                       f"At each node the planner evaluates every feasible immediate package and affordable available pilot, with {config['depth']}-pilot receding-horizon lookahead. "
                       "This is a conditional rollout policy, not a proof of globally optimal multistage experimentation.")
        st.plotly_chart(_posterior_chart(model,weights),theme=None,key="raio_beliefs",use_container_width=True,config={"displayModeBar":False})
        prior=model.marginals(model.initial); post=model.marginals(weights)
        st.dataframe(pd.DataFrame([{"Intervention":a.name,
                         "Prior mean effect (%)":100*sum(p*v for p,v in zip(prior[i],model.supports[i])),
                         "Posterior mean effect (%)":100*sum(p*v for p,v in zip(post[i],model.supports[i])),
                         "Modeled support (%)":", ".join(f"{100*v:.1f}" for v in model.supports[i])}
                         for i,a in enumerate(model.actions)]),hide_index=True,use_container_width=True)
        st.caption("Bayesian updating uses a discrete, independently specified initial effect prior and pilot signal likelihood. Pilot observations are binned; raw estimates and SE remain in the ledger. Fixed-effect actions appear in the middle bar. The model cannot infer effects outside its specified support.")
        if events:
            st.markdown("#### Pilot spending and evidence ledger")
            st.dataframe(pd.DataFrame([{"Intervention":model.actions[e["pilot_index"]].name,
                         "Observed / simulated estimate (%)":100*e["estimate"],"SE (percentage points)":100*e["se"],
                         "Paid ($)":e["paid_usd"],"Evidence":e["evidence"]} for e in events]),hide_index=True,use_container_width=True)
        checkpoint=export_checkpoint(config,events,snapshot)
        st.download_button("Export resumable RAIO checkpoint",json.dumps(checkpoint,indent=2,allow_nan=False),
                           file_name=f"raio_{checkpoint['checkpoint_id']}.json",mime="application/json",key="raio_checkpoint")
        st.caption("Save the checkpoint before leaving the session. On resume, all posterior weights, remaining budget and decisions are rebuilt from original inputs and pilot records. Keep referenced audit files separately; hashes check integrity, not truth.")
        if not pause and risk:
            _record(config,site,model,events,available,remaining,model.describe(risk,False))
    except (ValueError,TypeError,RecursionError) as e:
        st.error(f"Adaptive session error: {e}")
    with st.expander("Start a different adaptive session"):
        confirm=st.checkbox("I saved my checkpoint or no longer need this adaptive session.",key="raio_reset_confirm")
        if st.button("Reset adaptive lab only",disabled=not confirm,key="raio_reset"):
            del st.session_state[SESSION_KEY]
            for key in list(st.session_state):
                if str(key).startswith("raio_") and key!=SESSION_KEY:
                    del st.session_state[key]
            st.rerun()
