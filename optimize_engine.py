"""Deterministic, auditable intervention selection. No AI or network required."""

from dataclasses import dataclass
from itertools import combinations
from math import isfinite
from statistics import mean
from random import Random
import hashlib
import json
from warm_factors import savings_per_kg

ROUTES = {"Trash", "Recycling", "Compost"}
MAX_ACTIONS = 12
SCENARIOS = ("low", "mid", "high")
OBJECTIVES = ("combined", "diversion", "contamination", "climate")


def clean(value):
    if value is None or str(value).strip().lower() in {"nan", "none", "<na>"}:
        return ""
    return str(value).strip()


def number(value):
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return n if isfinite(n) else None


@dataclass(frozen=True)
class Opportunity:
    id: str
    site: str
    location: str
    found: str
    target: str
    mass: float
    records: int
    climate_potential_kgco2e: float = 0.0
    climate_covered_kg: float = 0.0

    @property
    def kind(self):
        return "diversion" if self.found == "Trash" else "contamination"

    @property
    def label(self):
        return f"{self.site} / {self.location}: {self.found} → {self.target}"


@dataclass(frozen=True)
class Action:
    name: str
    cost: float
    targets: tuple[str, ...]
    low: float
    high: float
    evidence: str

    @property
    def mid(self):
        return (self.low + self.high) / 2


def opportunities(rows):
    """Require independent local verification; never use AI probability as a recovery rate."""
    grouped = {}
    stats = dict(records=0, measured_records=0, measured_kg=0.0, eligible_kg=0.0,
                 unverified_kg=0.0, unverified_records=0, unweighed_records=0,
                 correct_kg=0.0, excluded_kg=0.0, climate_covered_kg=0.0,
                 climate_eligible_kg=0.0)
    seen = set()
    for r in rows:
        rid = clean(r.get("record_id"))
        if rid and rid in seen:
            raise ValueError("Duplicate record IDs detected. Remove duplicates before planning.")
        if rid:
            seen.add(rid)
        stats["records"] += 1
        mass = number(r.get("mass_kg"))
        if mass is None or mass <= 0:
            stats["unweighed_records"] += 1
            continue
        stats["measured_records"] += 1
        stats["measured_kg"] += mass
        found = clean(r.get("bin_found"))
        target = clean(r.get("verified_target_bin"))
        # Staff-confirmed ordinary waste routes only; special waste never a student task.
        if (found == "Special drop-off" or target == "Special drop-off"
                or clean(r.get("material_category")) == "Hazardous or special waste"
                or clean(r.get("special_waste")).lower() == "yes"
                or clean(r.get("final_bin")) == "Special drop-off"):
            stats["excluded_kg"] += mass
            continue
        if found not in ROUTES or target not in ROUTES or not clean(r.get("verification_note")):
            stats["unverified_kg"] += mass
            stats["unverified_records"] += 1
            continue
        if target == found:
            stats["correct_kg"] += mass
            continue
        site = clean(r.get("site")) or "Unnamed site"
        location = clean(r.get("location")) or "Unknown location"
        key = (site, location, found, target)
        climate = None
        if found == "Trash":
            stats["climate_eligible_kg"] += mass
            climate = savings_per_kg(clean(r.get("warm_material")), target)
        covered = mass if climate is not None else 0.0
        stats["climate_covered_kg"] += covered
        old = grouped.get(key, (0.0, 0, 0.0, 0.0))
        grouped[key] = (old[0]+mass, old[1]+1, old[2]+covered*(climate or 0), old[3]+covered)
        stats["eligible_kg"] += mass
    result = []
    for key, (mass, count, climate_potential, covered) in sorted(grouped.items()):
        oid = hashlib.sha256(json.dumps(key).encode()).hexdigest()[:16]
        result.append(Opportunity(oid, *key, mass, count, climate_potential, covered))
    return result, stats


def validate(groups, actions, budget, objective):
    if objective not in OBJECTIVES:
        raise ValueError("Unknown objective.")
    if number(budget) is None or budget < 0:
        raise ValueError("Budget must be a nonnegative finite number.")
    if len(actions) > MAX_ACTIONS:
        raise ValueError(f"Use at most {MAX_ACTIONS} actions per plan.")
    ids = {g.id for g in groups}
    if len(ids) != len(groups) or any(number(g.mass) is None or g.mass <= 0 for g in groups):
        raise ValueError("Opportunity IDs must be unique and masses positive.")
    if any(number(g.climate_potential_kgco2e) is None or g.climate_potential_kgco2e < 0
           or number(g.climate_covered_kg) is None or not 0 <= g.climate_covered_kg <= g.mass
           or (g.climate_covered_kg == 0 and g.climate_potential_kgco2e != 0) for g in groups):
        raise ValueError("Invalid climate factor coverage.")
    names = set()
    for a in actions:
        if not a.name.strip() or a.name in names:
            raise ValueError("Intervention names must be nonempty and unique.")
        names.add(a.name)
        if number(a.cost) is None or a.cost < 0 or round(a.cost, 2) != a.cost:
            raise ValueError("Each cost must be nonnegative, with at most two decimal places.")
        if not a.targets or len(set(a.targets)) != len(a.targets) or not set(a.targets) <= ids:
            raise ValueError(f"{a.name}: select valid, unique target streams.")
        if (number(a.low) is None or number(a.high) is None
                or not 0 <= a.low <= a.high <= 1):
            raise ValueError(f"{a.name}: invalid intervention effectiveness range.")
        if not a.evidence.strip():
            raise ValueError(f"{a.name}: document the cost and effect assumptions.")


def cost_cents(cost):
    return round(cost * 100)


def evaluate(groups, actions, selected, scenario, objective="combined", overrides=None):
    """Overlaps use the maximum fraction, not sum. No modeled synergy or independence."""
    overrides = overrides or {}
    if scenario not in SCENARIOS or objective not in OBJECTIVES:
        raise ValueError("Unknown scenario or objective.")
    fractions = {}
    for i in selected:
        a = actions[i]
        f = overrides.get(i, getattr(a, scenario))
        for oid in a.targets:
            fractions[oid] = max(fractions.get(oid, 0), f)
    totals = {"diversion": 0.0, "contamination": 0.0, "climate": 0.0, "climate_covered_diversion": 0.0}
    for g in groups:
        fraction = fractions.get(g.id, 0)
        totals[g.kind] += g.mass * fraction
        totals["climate"] += g.climate_potential_kgco2e * fraction
        totals["climate_covered_diversion"] += g.climate_covered_kg * fraction
    totals["combined"] = totals["diversion"] + totals["contamination"]
    return {"selected": tuple(selected), "cost": sum(cost_cents(actions[i].cost) for i in selected)/100,
            **totals, "value": totals[objective]}


def enumerate_plans(groups, actions, budget, scenario="low", objective="combined", overrides=None):
    validate(groups, actions, budget, objective)
    max_cost = cost_cents(budget)
    plans = []
    for n in range(len(actions)+1):
        for selected in combinations(range(len(actions)), n):
            if sum(cost_cents(actions[i].cost) for i in selected) <= max_cost:
                plans.append(evaluate(groups, actions, selected, scenario, objective, overrides))
    return plans


def best_plan(plans):
    return min(plans, key=lambda p: (-round(p["value"], 10), p["cost"], len(p["selected"]), p["selected"]))


def solve(groups, actions, budget, scenario="low", objective="combined", overrides=None):
    return best_plan(enumerate_plans(groups, actions, budget, scenario, objective, overrides))


def frontier(plans):
    """Nondominated cost/benefit frontier."""
    result = []
    highest = -1
    for p in sorted(plans, key=lambda p: (p["cost"], -p["value"], len(p["selected"]))):
        if p["value"] > highest + 1e-10:
            result.append(p)
            highest = p["value"]
    return result


def frequent_baseline(groups, actions, budget, scenario, objective):
    """One affordable action targeting the largest count of eligible audit records."""
    valid = [i for i, a in enumerate(actions) if cost_cents(a.cost) <= cost_cents(budget)]
    if not valid:
        return evaluate(groups, actions, (), scenario, objective)
    def key(i):
        n = sum(g.records for g in groups if g.id in actions[i].targets
                and (objective == "combined" or g.kind == objective
                     or (objective == "climate" and g.climate_covered_kg > 0)))
        return (-n, actions[i].cost, i)
    i = min(valid, key=key)
    return evaluate(groups, actions, (i,), scenario, objective)


def greedy_baseline(groups, actions, budget, scenario, objective):
    selected = ()
    while True:
        prev = evaluate(groups, actions, selected, scenario, objective)
        candidates = []
        for i, a in enumerate(actions):
            if i in selected or cost_cents(prev["cost"]) + cost_cents(a.cost) > cost_cents(budget):
                continue
            new = evaluate(groups, actions, (*selected, i), scenario, objective)
            gain = new["value"] - prev["value"]
            if gain > 1e-10:
                candidates.append((gain/a.cost if a.cost else float("inf"), gain, -a.cost, -i, i))
        if not candidates:
            return prev
        selected = (*selected, max(candidates)[-1])


def sensitivity(groups, actions, budget, objective):
    """One-at-a-time endpoint stress test, with all other effects at midpoint.
    Scores don't claim probabilities, expected VOI, or global stability.
    """
    reference = solve(groups, actions, budget, "mid", objective)
    rows = []
    for i, a in enumerate(actions):
        low = solve(groups, actions, budget, "mid", objective, {i:a.low})
        high = solve(groups, actions, budget, "mid", objective, {i:a.high})
        baseline_low = evaluate(groups, actions, reference["selected"], "mid", objective, {i:a.low})
        baseline_high = evaluate(groups, actions, reference["selected"], "mid", objective, {i:a.high})
        regret = max(0.0, low["value"]-baseline_low["value"], high["value"]-baseline_high["value"])
        rows.append({"intervention": a.name, "plan_changes": low["selected"] != reference["selected"] or
                     high["selected"] != reference["selected"], "max_endpoint_regret_kg": regret if objective != "climate" else None,
                     "max_endpoint_regret_kgco2e": regret if objective == "climate" else None,
                     "low_plan": [actions[j].name for j in low["selected"]],
                     "high_plan": [actions[j].name for j in high["selected"]]})
    return sorted(rows, key=lambda r: (-(r["max_endpoint_regret_kgco2e"] if objective == "climate" else r["max_endpoint_regret_kg"]), not r["plan_changes"], r["intervention"]))


def paired_impact(rows, metric="landfill", controlled=False, draws=4000, seed=42):
    """Matched periods, equal block weights; positive = less waste in kg/100 meals.
    Paired block bootstrap, descriptive not causal, shown only for >=5 blocks.
    """
    if metric not in {"landfill", "contamination"}:
        raise ValueError("Unknown metric.")
    if not rows:
        raise ValueError("Enter at least one matched audit block.")
    effects = []
    seen = set()
    for row in rows:
        block = clean(row.get("block"))
        if not block or block in seen:
            raise ValueError("Each matched block needs a unique ID.")
        seen.add(block)
        def rate(prefix):
            m = number(row.get(f"{prefix}_meals"))
            kg = number(row.get(f"{prefix}_{metric}_kg"))
            if m is None or m <= 0 or kg is None or kg < 0:
                raise ValueError(f"{block}: enter measured nonnegative mass and positive meal count for {prefix}.")
            return 100 * kg / m
        delta = rate("before") - rate("after")
        if controlled:
            delta -= rate("control_before") - rate("control_after")
        effects.append(delta)
    estimate = mean(effects)
    interval = None
    if len(effects) >= 5:
        rng = Random(seed)
        sims = sorted(mean(rng.choices(effects, k=len(effects))) for _ in range(draws))
        interval = [sims[int(0.025*(draws-1))], sims[int(0.975*(draws-1))]]
    return {"effect":estimate, "interval":interval, "blocks":len(effects),
            "block_effects":effects, "controlled":controlled}


def calibrate_effect(rows, controlled=False, draws=4000, seed=42):
    """Fraction of baseline target-stream problem mass removed, per matched pilot.
    Requires the same target definition, one action (or package) and independent blocks.
    Bootstrap resamples blocks jointly. Returns no suggested planner interval for <5
    blocks or when observed/interval effect includes adverse changes (flag for review).
    """
    if not rows:
        raise ValueError("Enter at least one matched block.")
    baseline_rates, reductions, seen = [], [], set()
    for row in rows:
        block = clean(row.get("block"))
        if not block or block in seen:
            raise ValueError("Each matched block needs a unique ID.")
        seen.add(block)
        def rate(prefix):
            meals = number(row.get(f"{prefix}_meals"))
            kg = number(row.get(f"{prefix}_target_problem_kg"))
            if meals is None or meals <= 0 or kg is None or kg < 0:
                raise ValueError(f"{block}: missing/invalid meals or target-problem mass for {prefix}.")
            return 100 * kg / meals
        before = rate("before")
        reduction = before - rate("after")
        if controlled:
            reduction -= rate("control_before") - rate("control_after")
        baseline_rates.append(before)
        reductions.append(reduction)
    denom = sum(baseline_rates)
    if denom <= 0:
        raise ValueError("Baseline target-problem mass must be positive.")
    effect = sum(reductions)/denom
    interval = None
    suggested = None
    if len(rows) >= 5:
        rng = Random(seed)
        sims = []
        for _ in range(draws):
            ids = rng.choices(range(len(rows)), k=len(rows))
            d = sum(baseline_rates[i] for i in ids)
            if d > 0:
                sims.append(sum(reductions[i] for i in ids)/d)
        sims.sort()
        if len(sims) >= draws*.95:
            interval = [sims[int(.025*(len(sims)-1))],sims[int(.975*(len(sims)-1))]]
            # Negative bounds represent possible harm; do not silently clip away.
            # Effects above 100% can arise from control adjustment, so review those.
            if 0 <= interval[0] <= effect <= interval[1] <= 1:
                suggested = interval
    return {"effect":effect,"interval":interval,"planner_candidate_range":suggested,
            "blocks":len(rows),"controlled":controlled}
