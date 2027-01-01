"""Synthetic parameter sweep; not an independent efficacy or field evaluation."""
from itertools import product
import json
import numpy as np
from adaptive_engine import AdaptiveModel, Pilot
from optimize_engine import opportunities
from optimize_ui import demo_audit_rows, demo_actions

def benchmark():
    groups,_=opportunities(demo_audit_rows())
    actions=demo_actions(groups)
    rows=[]
    for cost,se,coverage in product((5.,10.,25.),(.04,.12),(.90,1.)):
        model=AdaptiveModel(groups,actions,[Pilot(i,cost,se,"Synthetic scenario") for i in range(len(actions))],
                            credible=coverage)
        for budget,depth in product((50.,75.,100.,180.,250.,300.),(1,2)):
            p=model.plan(budget,depth=depth)
            immediate=p.options[0]
            assert p.risk<=immediate["worst_expected_regret_kg"]+1e-8
            assert np.all(p.spend<=budget+1e-8)
            rows.append({"budget":budget,"pilot_cost":cost,"se":se,"coverage":coverage,"lookahead":depth,
                         "pilot_selected":p.kind=="pilot","risk_immediate":immediate["worst_expected_regret_kg"],
                         "risk_adaptive":p.risk,"risk_reduction":max(0.,immediate["worst_expected_regret_kg"]-p.risk)})
    return {"scenarios":len(rows),"pilot_selected":sum(r["pilot_selected"] for r in rows),
            "strict_regret_improvement":sum(r["risk_reduction"]>1e-8 for r in rows),
            "all_budget_and_fallback_invariants_pass":True,
            "max_modeled_regret_reduction_kg":max(r["risk_reduction"] for r in rows),
            "rows":rows}

if __name__=="__main__":
    print(json.dumps(benchmark(),indent=2))
