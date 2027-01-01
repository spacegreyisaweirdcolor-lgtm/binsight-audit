"""Exact multi-site physical-waste allocation using site-plan exports.

Each site has a budget/effect frontier from optimize_engine. A sparse
multiple-choice-knapsack DP merges frontiers. The balanced policy finds the
largest feasible minimum coverage threshold, then maximizes total recovery.
No climate factor, enrollment, or equity inference is made at district level.
"""
from dataclasses import dataclass, asdict
import hashlib
import json
from optimize_engine import (
    Action, Opportunity, ROUTES, MAX_ACTIONS, clean, number, cost_cents,
    validate, enumerate_plans, evaluate, best_plan, frontier,
)

MAX_SITES = 8
MAX_STATES = 50000
MAX_TRANSITIONS = 2000000
OBJECTIVES = ("diversion", "contamination", "combined")
EPS = 1e-9


@dataclass(frozen=True)
class SitePlan:
    site: str
    horizon: str
    source: str
    plan_id: str
    dates: tuple[str, ...]
    groups: tuple[Opportunity, ...]
    actions: tuple[Action, ...]
    # Source sample context, not used in the objective.
    measured_kg: float | None = None


def import_site_plan(data):
    """Decode a v1/v2 single-school plan export. Hash checks integrity, not authenticity."""
    if not isinstance(data, dict):
        raise ValueError("Site-plan JSON must be an object.")
    if data.get("schema_version") not in {1, 2}:
        raise ValueError("Use a WasteWise single-school plan JSON (schema 1 or 2).")
    p = dict(data)
    rid = p.pop("plan_id", None)
    expected = hashlib.sha256(json.dumps(p, sort_keys=True).encode()).hexdigest()[:16]
    if rid != expected:
        raise ValueError("Site-plan ID does not match its content. Re-export the original single-school plan.")
    site = clean(p.get("site"))
    source = p.get("data_type")
    horizon = clean(p.get("cost_horizon"))
    dates = p.get("baseline_dates")
    if not site or site == "Unnamed site" or not horizon or source not in {"synthetic demonstration","field / imported"}:
        raise ValueError("A named site, explicit common cost horizon and recognized source are required.")
    if not isinstance(dates, list) or not dates or any(not isinstance(d,str) or not d.strip() for d in dates):
        raise ValueError("The baseline audit dates are missing.")
    raw_groups,raw_actions = p.get("groups"),p.get("actions")
    if not isinstance(raw_groups,list) or not raw_groups or len(raw_groups)>1000:
        raise ValueError("A site must include 1–1,000 measured and verified opportunity groups.")
    if not isinstance(raw_actions,list) or not raw_actions or len(raw_actions)>MAX_ACTIONS:
        raise ValueError(f"A site must export 1–{MAX_ACTIONS} feasible actions.")
    try:
        groups=[]
        for g in raw_groups:
            # Explicitly read only allowed physical-waste fields; climate not used.
            if not isinstance(g,dict) or g.get("site") != site:
                raise ValueError("An opportunity belongs to a different school.")
            found,target=g["found"],g["target"]
            mass = number(g["mass"])
            records=g["records"]
            if found not in ROUTES or target not in ROUTES or found==target or mass is None or mass<=0:
                raise ValueError("Site plan contains an invalid or non-opportunity route/mass.")
            if not isinstance(records,int) or isinstance(records,bool) or records<=0:
                raise ValueError("Opportunity record count must be a positive integer.")
            if not all(isinstance(g.get(k),str) and g[k].strip() for k in ("id","location")):
                raise ValueError("Invalid opportunity ID/location.")
            groups.append(Opportunity(g["id"],site,g["location"],found,target,mass,records))
        actions=[]
        for a in raw_actions:
            if not isinstance(a,dict) or not all(isinstance(a.get(k),str) for k in ("name","evidence")):
                raise ValueError("Invalid intervention name or evidence.")
            if not isinstance(a.get("targets"),list) or any(not isinstance(t,str) for t in a["targets"]):
                raise ValueError("Action targets must be an array of opportunity IDs.")
            vals=[number(a[k]) for k in ("cost","low","high")]
            if any(v is None for v in vals):
                raise ValueError("Nonfinite action input.")
            actions.append(Action(a["name"],vals[0],tuple(a["targets"]),vals[1],vals[2],a["evidence"]))
        validate(groups,actions,0,"combined")
    except (KeyError,TypeError,AttributeError) as ex:
        raise ValueError("Missing or malformed site-plan fields.") from ex
    stats=p.get("sample_stats",{})
    measured=number(stats.get("measured_kg")) if isinstance(stats,dict) else None
    if measured is None or measured+EPS < sum(g.mass for g in groups):
        raise ValueError("Measured sample mass is missing or smaller than verified opportunities.")
    return SitePlan(site,horizon,source,rid,tuple(dates),tuple(groups),tuple(actions),measured)


def objective_mass(site, objective):
    return sum(g.mass for g in site.groups if objective == "combined" or g.kind == objective)


def validate_sites(sites, budget, policy, objective, caps):
    if not 2 <= len(sites) <= MAX_SITES:
        raise ValueError(f"Select 2–{MAX_SITES} schools.")
    if not isinstance(budget,(float,int)) or isinstance(budget,bool) or number(budget) is None or budget<0 or round(budget,2)!=budget:
        raise ValueError("Budget must be finite, nonnegative, and use at most two decimal places.")
    if policy not in {"low","mid"} or objective not in OBJECTIVES:
        raise ValueError("Unknown planning objective/policy.")
    names=[s.site for s in sites]
    if len({s.strip().casefold() for s in names})!=len(names):
        raise ValueError("Each school can appear only once. Combine its cohorts before exporting.")
    if len({s.horizon.strip().casefold() for s in sites})!=1:
        raise ValueError("All site plans must use the same cost/implementation horizon.")
    if len({s.source for s in sites})!=1:
        raise ValueError("Do not mix synthetic and field site plans.")
    if set(caps)-set(names):
        raise ValueError("Unknown school budget cap.")
    for s in sites:
        if not s.site.strip() or not s.horizon.strip() or not s.actions:
            raise ValueError("Every site needs an identified school, cost horizon and actions.")
        if s.source not in {"synthetic demonstration","field / imported"}:
            raise ValueError("Unknown site data source.")
        if any(g.site!=s.site or g.found not in ROUTES or g.target not in ROUTES or g.found==g.target for g in s.groups):
            raise ValueError("Site plan contains invalid groups.")
        if objective_mass(s,objective)<=0:
            raise ValueError(f"{s.site} has no verified opportunity for the selected physical objective. Choose another objective/cohort; no site is silently omitted.")
        if s.site in caps:
            val=caps[s.site]
            if not isinstance(val,(float,int)) or isinstance(val,bool) or number(val) is None or val<0 or round(val,2)!=val:
                raise ValueError(f"Invalid budget cap for {s.site}. Use nonnegative amounts in cents.")
        validate(s.groups,s.actions,budget,objective)


def _pareto_dp(options, max_cents):
    """(options per school) -> optimal sum; exact sparse cost/value frontier.
    A dominated partial label cannot improve any later independent site choice."""
    states={0:(0.0,())}
    transitions=0
    for local in options:
        merged={}
        transitions+=len(states)*len(local)
        if transitions>MAX_TRANSITIONS:
            raise ValueError("Exact district search exceeded the transition limit. Reduce candidate actions or set tighter school caps; no approximate result returned.")
        for cost,(value,choices) in states.items():
            for p in local:
                c=cost+cost_cents(p["cost"])
                if c>max_cents:
                    continue
                v=value+p["value"]
                existing=merged.get(c)
                selected=(*choices,p)
                if existing is None or round(v,10)>round(existing[0],10):
                    merged[c]=(v,selected)
                elif round(v,10)==round(existing[0],10) and tuple(x["selected"] for x in selected)<tuple(x["selected"] for x in existing[1]):
                    merged[c]=(v,selected)
        if not merged:
            raise ValueError("No feasible district allocation at the requested threshold.")
        if len(merged)>MAX_STATES:
            raise ValueError("Exact district search exceeded the state limit. Reduce candidate actions or cap school budgets.")
        states={}
        best=-1.0
        for cost,(value,choices) in sorted(merged.items()):
            if round(value,10)>round(best,10):
                states[cost]=(value,choices)
                best=value
    cost,(value,choices)=min(states.items(),key=lambda item:(-round(item[1][0],10),item[0]))
    return tuple(choices),len(states),transitions


def _balanced_options(options, opportunities, max_cents):
    """Find maximum feasible minimum fraction from attainable local thresholds."""
    ratios=sorted({p["value"]/d for d, local in zip(opportunities,options) for p in local})
    def eligible(threshold):
        qualifying=[[p for p in local if p["value"]/d+1e-12>=threshold] for d,local in zip(opportunities,options)]
        if any(not x for x in qualifying):
            return None
        if sum(min(cost_cents(p["cost"]) for p in x) for x in qualifying)>max_cents:
            return None
        return qualifying
    lo,hi=0,len(ratios)-1
    best=0.0
    best_options=eligible(best)
    while lo<=hi:
        m=(lo+hi)//2
        q=eligible(ratios[m])
        if q is not None:
            best=ratios[m]; best_options=q; lo=m+1
        else:
            hi=m-1
    return best,best_options


def _summarize(sites, selections, objective, policy):
    result=[]
    for s,p in zip(sites,selections):
        d=objective_mass(s,objective)
        bounds={mode:evaluate(s.groups,s.actions,p["selected"],mode,objective) for mode in ("low","mid","high")}
        # Never publish a district climate calculation; only physical mass outputs.
        result.append({"site":s.site,"source_plan_id":s.plan_id,"selected":[s.actions[i].name for i in p["selected"]],
                       "cost":p["cost"],"opportunity_kg":d,
                       "policy_kg":p["value"],"coverage":p["value"]/d,
                       "lower_kg":bounds["low"]["value"],"midpoint_kg":bounds["mid"]["value"],
                       "upper_kg":bounds["high"]["value"],
                       "diversion_kg":bounds[policy]["diversion"],
                       "contamination_kg":bounds[policy]["contamination"]})
    return {"cost":sum(cost_cents(p["cost"]) for p in selections)/100,
            "policy_kg":sum(p["value"] for p in selections),
            "min_coverage":min(p["coverage"] for p in result),
            "lower_kg":sum(p["lower_kg"] for p in result),
            "midpoint_kg":sum(p["midpoint_kg"] for p in result),
            "upper_kg":sum(p["upper_kg"] for p in result),
            "by_site":result}


def plan_district(sites, budget, policy="low", objective="diversion", caps=None):
    """Return equal split, exact pooled maximum mass, and exact balanced coverage."""
    sites=tuple(sites)
    caps=caps or {}
    validate_sites(sites,budget,policy,objective,caps)
    max_cents=cost_cents(budget)
    opportunities=[objective_mass(s,objective) for s in sites]
    # Restrict each school's options by the common budget and its optional cap.
    local_caps=[min(max_cents,cost_cents(caps[s.site])) if s.site in caps else max_cents for s in sites]
    raw=[enumerate_plans(s.groups,s.actions,c/100,policy,objective) for s,c in zip(sites,local_caps)]
    fronts=[frontier(p) for p in raw]
    pooled,ns,nt=_pareto_dp(fronts,max_cents)
    threshold,qualifying=_balanced_options(fronts,opportunities,max_cents)
    balanced,bs,bt=_pareto_dp(qualifying,max_cents)
    equal_cents=max_cents//len(sites)
    equal=tuple(best_plan([p for p in local if cost_cents(p["cost"])<=min(equal_cents,c)])
                for local,c in zip(raw,local_caps))
    result={"equal":_summarize(sites,equal,objective,policy),
            "mass":_summarize(sites,pooled,objective,policy),
            "balanced":_summarize(sites,balanced,objective,policy),
            "search":{"local_feasible_portfolios":[len(p) for p in raw],
                      "local_frontier_sizes":[len(p) for p in fronts],"mass_final_states":ns,
                      "balanced_final_states":bs,"transitions":nt+bt,
                      "balanced_threshold":threshold}}
    if not (result["mass"]["policy_kg"]+EPS>=max(result["equal"]["policy_kg"],result["balanced"]["policy_kg"])
            and result["balanced"]["min_coverage"]+EPS>=max(result["mass"]["min_coverage"],result["equal"]["min_coverage"])
            and all(p["cost"]<=budget+EPS for p in (result["equal"],result["mass"],result["balanced"]))):
        raise RuntimeError("Internal allocation invariants failed; no result returned.")
    return result


def serialize_site(s):
    return {"site":s.site,"source_plan_id":s.plan_id,"baseline_dates":list(s.dates),"cost_horizon":s.horizon,
            "data_type":s.source,"measured_kg":s.measured_kg,
            "groups":[{k:v for k,v in asdict(g).items() if not k.startswith("climate_")} for g in s.groups],
            "actions":[asdict(a) for a in s.actions]}
