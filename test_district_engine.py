import hashlib
import itertools
import json
import random
import unittest
from dataclasses import asdict, replace
from district_engine import SitePlan, import_site_plan, plan_district, objective_mass
from optimize_engine import Action, Opportunity, enumerate_plans, cost_cents


def site(name, mass, other=0, horizon="Pilot cycle", source="field / imported"):
    groups=[Opportunity(name+"-r",name,"Cafe","Trash","Recycling",mass,1)]
    if other:
        groups.append(Opportunity(name+"-c",name,"Cafe","Recycling","Trash",other,1))
    a=(Action("Small",40,(name+"-r",),.2,.4,"test"),
       Action("Large",90,(name+"-r",),.6,.8,"test"))
    if other:
        a+= (Action("Combined",70,tuple(g.id for g in groups),.3,.5,"test"),)
    return SitePlan(name,horizon,source,"test-"+name,("2026-12-01",),tuple(groups),a,mass+other)


def export(s):
    p={"schema_version":2,"data_type":s.source,"site":s.site,"cost_horizon":s.horizon,
       "baseline_dates":list(s.dates),"sample_stats":{"measured_kg":s.measured_kg},
       "groups":[asdict(g) for g in s.groups],"actions":[asdict(a) for a in s.actions]}
    p["plan_id"]=hashlib.sha256(json.dumps(p,sort_keys=True).encode()).hexdigest()[:16]
    return json.loads(json.dumps(p))


class DistrictTests(unittest.TestCase):
    def test_import_roundtrip_tamper_check(self):
        s=site("A",20,4)
        data=export(s)
        actual=import_site_plan(data)
        self.assertEqual(actual.groups,s.groups)
        self.assertEqual(actual.actions,s.actions)
        data["actions"][0]["cost"]=1
        with self.assertRaisesRegex(ValueError,"does not match"):import_site_plan(data)

    def test_import_bad_even_with_hash(self):
        s=site("A",20,4)
        for field,value in [("site","Other"),("mass",-1),("target","Trash")]:
            data=export(s)
            data["groups"][0][field]=value
            data.pop("plan_id")
            data["plan_id"]=hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()[:16]
            with self.assertRaises(ValueError):import_site_plan(data)

    def test_budget_and_fairness(self):
        sites=[site("A",100),site("B",10),site("C",10)]
        p=plan_district(sites,170)
        self.assertGreaterEqual(p["mass"]["policy_kg"],p["equal"]["policy_kg"])
        self.assertGreaterEqual(p["balanced"]["min_coverage"],p["mass"]["min_coverage"])
        self.assertLessEqual(p["balanced"]["policy_kg"],p["mass"]["policy_kg"])
        self.assertTrue(all(plan["cost"]<=170 for plan in (p["mass"],p["balanced"],p["equal"])))
        zero=plan_district(sites,0)
        self.assertTrue(all(zero[k]["policy_kg"]==0 for k in ("mass","equal","balanced")))

    def test_site_caps(self):
        sites=[site("A",100),site("B",10)]
        p=plan_district(sites,200,caps={"A":40})
        for k in ("mass","equal","balanced"):
            self.assertLessEqual(p[k]["by_site"][0]["cost"],40)

    def test_invalid_scope(self):
        s=site("A",20)
        for b in [site("A",10),site("a",10),site("B",10,horizon="Different horizon"),
                  site("B",10,source="synthetic demonstration")]:
            with self.assertRaises(ValueError):plan_district([s,b],100)
        with self.assertRaises(ValueError):plan_district([s],100)
        with self.assertRaises(ValueError):plan_district([s,site("B",10)],100,objective="contamination")
        with self.assertRaises(ValueError):plan_district([s,site("B",10)],100,caps={"Z":50})

    def test_matches_bruteforce(self):
        # Exact pooled and balanced solutions against independently enumerated Cartesian product.
        rng=random.Random(17)
        for n in range(35):
            schools=[site(chr(65+i),rng.uniform(1,40),rng.uniform(1,20)) for i in range(3)]
            budget=rng.randrange(0,340)
            policy=("low","mid")[n%2]
            objective=("diversion","contamination","combined")[n%3]
            caps={"A":rng.randrange(0,150)} if n%3==0 else {}
            local=[enumerate_plans(s.groups,s.actions,min(budget,caps.get(s.site,budget)),policy,objective) for s in schools]
            all_choices=[]
            for c in itertools.product(*local):
                cost=sum(cost_cents(p["cost"]) for p in c)
                if cost<=cost_cents(budget):
                    val=sum(p["value"] for p in c)
                    minimum=min(p["value"]/objective_mass(s,objective) for s,p in zip(schools,c))
                    all_choices.append((val,minimum,cost))
            expected_mass=max(p[0] for p in all_choices)
            expected_min=max(p[1] for p in all_choices)
            expected_balanced_mass=max(p[0] for p in all_choices if p[1]+1e-12>=expected_min)
            got=plan_district(schools,budget,policy,objective,caps)
            self.assertAlmostEqual(got["mass"]["policy_kg"],expected_mass)
            self.assertAlmostEqual(got["balanced"]["min_coverage"],expected_min)
            self.assertAlmostEqual(got["balanced"]["policy_kg"],expected_balanced_mass)

    def test_export_bounds_order(self):
        p=plan_district([site("A",50,3),site("B",30,4)],300,"mid","combined")
        for k in ("mass","balanced","equal"):
            x=p[k]
            self.assertLessEqual(x["lower_kg"],x["midpoint_kg"])
            self.assertLessEqual(x["midpoint_kg"],x["upper_kg"])
            self.assertAlmostEqual(x["policy_kg"],sum(v["diversion_kg"]+v["contamination_kg"] for v in x["by_site"]))

if __name__=="__main__":unittest.main()
