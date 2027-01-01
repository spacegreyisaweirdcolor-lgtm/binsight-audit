"""Validated adaptive session configuration, pilot evidence and resumable checkpoints."""
from dataclasses import asdict
import hashlib
import json
import numpy as np

from adaptive_engine import AdaptiveModel, Pilot
from district_engine import import_site_plan
from optimize_engine import opportunities, calibrate_effect
from optimize_ui import demo_audit_rows, demo_actions


def digest(obj):
    return hashlib.sha256(json.dumps(obj,sort_keys=True,allow_nan=False).encode()).hexdigest()[:16]


def demo_site_plan():
    groups, stats = opportunities(demo_audit_rows())
    data = {"schema_version":2,"site":groups[0].site,"data_type":"synthetic demonstration",
            "baseline_dates":["2026-12-01"],"cost_horizon":"One hypothetical pilot and implementation cycle",
            "sample_stats":stats,"groups":[asdict(g) for g in groups],
            "actions":[asdict(a) for a in demo_actions(groups)]}
    # Match actual exported JSON representation before adding its integrity ID.
    data=json.loads(json.dumps(data))
    data["plan_id"]=digest(data)
    return data


def model_from_config(config):
    if not isinstance(config,dict) or config.get("schema")!="raio-config-1":
        raise ValueError("Unrecognized adaptive configuration.")
    try:
        site=import_site_plan(config["site_plan"])
        raw=config["pilots"]
        if not isinstance(raw,list) or not isinstance(config["assumptions"],str) or not config["assumptions"].strip():
            raise ValueError("Document the modeling assumptions.")
        specs=[Pilot(p["action"],p["cost"],p["se"],p["evidence"]) for p in raw]
        depth=config["depth"]
        if type(depth) is not int or depth not in (1,2):
            raise ValueError("Lookahead must be one or two pilots.")
        model=AdaptiveModel(site.groups,site.actions,specs,config["objective"],config["prior"],config["credible"])
        model.replay(config["initial_budget"],[])
        return site,model
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError("Malformed adaptive configuration.") from exc


def export_checkpoint(config,events,decision):
    """Store original inputs and raw ledger; derived decision is a snapshot only."""
    model_from_config(config)
    payload={"schema":"raio-checkpoint-1","config":config,"ledger":events,"decision_snapshot":decision}
    payload["checkpoint_id"]=digest(payload)
    return payload


def resume_checkpoint(payload):
    if not isinstance(payload,dict) or payload.get("schema")!="raio-checkpoint-1":
        raise ValueError("Use a RAIO checkpoint JSON.")
    try:
        p=dict(payload); rid=p.pop("checkpoint_id")
        if rid!=digest(p):
            raise ValueError("Checkpoint contents changed; use the original exported JSON.")
        config,events=p["config"],p["ledger"]
        site,model=model_from_config(config)
        model.replay(config["initial_budget"],events)
        return {"config":config,"events":events}
    except (KeyError,TypeError,OverflowError) as exc:
        raise ValueError("Malformed RAIO checkpoint.") from exc


def pilot_summary(rows,controlled=False,draws=4000,seed=42):
    """Matched-block ratio estimator; paired block bootstrap SD as approximate SE.
    Raw rates use kg per 100 meals. Do not treat quantities of kg as Bernoulli trials.
    """
    if not 5<=len(rows)<=500:
        raise ValueError("Use 5–500 independent matched audit blocks.")
    result=calibrate_effect(rows,controlled,draws=draws,seed=seed)
    if result["interval"] is None:
        raise ValueError("Unable to obtain a reliable paired-block interval; collect more positive-baseline blocks.")
    before=[]; delta=[]
    for row in rows:
        def rate(prefix):
            return 100*float(row[f"{prefix}_target_problem_kg"])/float(row[f"{prefix}_meals"])
        b=rate("before"); d=b-rate("after")
        if controlled:
            d-=rate("control_before")-rate("control_after")
        before.append(b); delta.append(d)
    rng=np.random.default_rng(seed)
    ids=rng.integers(0,len(rows),size=(draws,len(rows)))
    den=np.array(before)[ids].sum(axis=1); num=np.array(delta)[ids].sum(axis=1)
    valid=den>0
    if valid.mean()<.95:
        raise ValueError("Too many bootstrap resamples have no positive baseline mass; collect more data.")
    se=float(np.std(num[valid]/den[valid],ddof=1))
    if not np.isfinite(se) or se>.5:
        raise ValueError("Pilot precision is too poor for this finite model; review measurements.")
    return {"effect":float(result["effect"]),"bootstrap_se":se,"model_se":max(.01,se),
            "blocks":len(rows),"controlled":controlled,"bootstrap_draws":draws,
            "valid_draws":int(valid.sum()),"interval":result["interval"]}
