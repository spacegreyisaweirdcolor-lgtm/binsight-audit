"""Regret-aware adaptive intervention planning (RAIO).

Finite independent effectiveness priors, Bayesian binned pilot signals, exact
portfolio minimax regret, and one/two-pilot receding-horizon policy search.
No inference from unverified audit records, no stochastic kg-as-count model.
"""
from dataclasses import dataclass
from itertools import product
from math import erfc, inf, isfinite, sqrt
import numpy as np
from optimize_engine import validate, cost_cents

MAX_ADAPTIVE_ACTIONS = 6
SIGNALS = ("below zero", "lower", "middle", "upper", "above one")
VALID_SIGNALS = (1, 2, 3)
PHYSICAL_GOALS = ("combined", "diversion", "contamination")
EPS = 1e-10


@dataclass(frozen=True)
class Pilot:
    action: int
    cost: float
    se: float
    evidence: str


def _money(x):
    return (isinstance(x, (float, int)) and not isinstance(x, bool)
            and isfinite(x) and x >= 0 and round(x, 2) == x and x <= 1_000_000)


def _precision(x):
    return isinstance(x, (float, int)) and not isinstance(x, bool) and isfinite(x) and .01 <= x <= .50


def _normal_band(lo, hi, mu, sigma):
    """Stable normal interval probability, including infinite endpoints."""
    if lo == hi:
        return 0.
    zlo, zhi = (lo-mu)/sigma/sqrt(2), (hi-mu)/sigma/sqrt(2)
    if zlo >= 0:
        return max(0., .5*(erfc(zlo)-erfc(zhi)))
    return max(0., .5*(erfc(-zhi)-erfc(-zlo)))


def signal_for(action, estimate):
    if not isinstance(estimate, (int, float)) or isinstance(estimate, bool) or not isfinite(estimate):
        raise ValueError("Enter a finite fractional pilot estimate.")
    if estimate < 0:
        return 0
    if estimate > 1:
        return 4
    lo = (action.low + action.mid) / 2
    hi = (action.mid + action.high) / 2
    return 1 if estimate < lo else 2 if estimate < hi else 3


def likelihoods(action, effects, se):
    """P(binned noisy estimate | true discrete effectiveness); review tails explicit."""
    if not _precision(se):
        raise ValueError("Pilot standard error must be 0.01–0.50 in fractional units.")
    edges = (-inf, 0., (action.low+action.mid)/2, (action.mid+action.high)/2, 1., inf)
    p = np.array([[_normal_band(lo, hi, float(x), se) for lo, hi in zip(edges, edges[1:])]
                  for x in effects], dtype=float)
    return p / p.sum(axis=1, keepdims=True)


def credible_set(weights, mass):
    """Highest-probability joint worlds covering at least mass; include boundary ties."""
    if not .5 <= mass <= 1:
        raise ValueError("Credible mass must be 50–100%.")
    weights = np.asarray(weights, float)
    if weights.ndim != 1 or not np.all(np.isfinite(weights)) or np.any(weights < 0) or weights.sum() <= 0:
        raise ValueError("Invalid posterior weights.")
    w = weights / weights.sum()
    positive = np.flatnonzero(w > 0)
    if mass == 1:
        return positive
    ordered = positive[np.argsort(-w[positive], kind="stable")]
    k = min(len(ordered)-1, int(np.searchsorted(np.cumsum(w[ordered]), mass, side="left")))
    threshold = w[ordered[k]]
    return np.flatnonzero((w > 0) & (w >= threshold * (1-1e-12)))


def update(weights, likelihood):
    joint = weights * likelihood
    evidence = float(joint.sum())
    if evidence <= 1e-14:
        raise ValueError("Pilot signal is effectively impossible under the model; pause and review assumptions.")
    return joint / evidence, evidence


@dataclass
class Policy:
    kind: str
    value: np.ndarray                # final modeled benefit, expectation over signals conditional on world
    spend: np.ndarray                # total future costs, same conditional expectation
    risk: float                      # max conditional-expected regret across current credible worlds
    mean: float
    expected_regret: float
    expected_spend: float
    mask: int = 0
    pilot: int | None = None
    branches: tuple = ()             # (signal, predictive probability, downstream Policy or None)
    options: tuple = ()              # other evaluated first decisions; only populated at top


class AdaptiveModel:
    def __init__(self, groups, actions, pilots, objective="combined", prior="middle_weighted", credible=.90):
        if not 1 <= len(actions) <= MAX_ADAPTIVE_ACTIONS or not 1 <= len(groups) <= 1000:
            raise ValueError("Adaptive Lab supports 1–6 interventions and 1–1,000 verified groups.")
        if objective not in PHYSICAL_GOALS or prior not in {"middle_weighted", "uniform"}:
            raise ValueError("Invalid physical objective or prior.")
        if not isinstance(credible, (int, float)) or not .5 <= credible <= 1:
            raise ValueError("Credible mass must be 50–100%.")
        validate(groups, actions, 0, objective)
        if len({g.site for g in groups}) != 1 or any(g.found == g.target for g in groups):
            raise ValueError("Adaptive planning needs one school's verified wrong-bin streams.")
        if any(not _money(a.cost) for a in actions):
            raise ValueError("Adaptive intervention costs must be finite cents, up to $1 million each.")
        self.groups, self.actions = tuple(groups), tuple(actions)
        self.objective, self.prior_mode, self.credible = objective, prior, credible
        self.pilots = {}
        for p in pilots:
            if (not isinstance(p.action, int) or isinstance(p.action, bool) or not 0 <= p.action < len(actions)
                    or p.action in self.pilots or not _money(p.cost) or not _precision(p.se)
                    or not isinstance(p.evidence, str) or not p.evidence.strip()):
                raise ValueError("Each pilot requires a unique intervention, cost, 1–50 percentage-point SE and documented basis.")
            if actions[p.action].low == actions[p.action].high:
                raise ValueError("Do not plan an information pilot for a fixed-effect action.")
            self.pilots[p.action] = p

        # Each uncertain action has three possible fixed latent effects. Degenerate
        # effects have one state; no duplicate states or artificial variance.
        supports = [[a.low] if a.low == a.high else [a.low, a.mid, a.high] for a in actions]
        marginals = [[1.] if len(s)==1 else ([.25,.5,.25] if prior=="middle_weighted" else [1/3]*3)
                     for s in supports]
        self.worlds = np.array(list(product(*supports)), dtype=float)
        self.initial = np.array([np.prod(w) for w in product(*marginals)], dtype=float)
        self.initial /= self.initial.sum()
        self.supports = supports
        n = len(actions)
        self.masks = list(range(1 << n))
        self.selected = [tuple(i for i in range(n) if m & (1<<i)) for m in self.masks]
        self.costs = np.array([sum(cost_cents(actions[i].cost) for i in indices)
                               for indices in self.selected], dtype=np.int64)

        # Aggregate opportunities by target mask. For each selected subset the
        # engine still counts only the largest selected effect on an overlapping
        # stream; every kg is counted at most once.
        masses = {}
        for g in groups:
            if objective != "combined" and objective != g.kind:
                continue
            mask = sum(1<<i for i,a in enumerate(actions) if g.id in a.targets)
            if mask:
                masses[mask] = masses.get(mask,0.) + g.mass
        if not masses:
            raise ValueError("No targeted measured opportunity for this objective.")
        max_effects = np.zeros((len(self.masks), len(self.worlds)))
        for mask, indices in enumerate(self.selected):
            if indices:
                max_effects[mask] = self.worlds[:,indices].max(axis=1)
        self.values = np.array([sum((mass*max_effects[target_mask & mask] for target_mask,mass in masses.items()),
                                    start=np.zeros(len(self.worlds))) for mask in self.masks])
        self._signals = {i: likelihoods(actions[i], self.worlds[:,i], p.se) for i,p in self.pilots.items()}

    def _weights(self, weights):
        w = np.asarray(weights, float)
        if w.shape != self.initial.shape or not np.all(np.isfinite(w)) or np.any(w < 0) or w.sum() <= 0:
            raise ValueError("Invalid posterior.")
        return w / w.sum()

    def marginals(self, weights):
        w = self._weights(weights)
        return [[float(w[self.worlds[:,i]==v].sum()) for v in s] for i,s in enumerate(self.supports)]

    def apply_signal(self, weights, action, estimate, se):
        w = self._weights(weights)
        if action not in self.pilots:
            raise ValueError("No configured pilot for this intervention.")
        if not _precision(se):
            raise ValueError("Pilot standard error must be 0.01–0.50.")
        j = signal_for(self.actions[action], estimate)
        if j not in VALID_SIGNALS:
            raise ValueError("Observed estimate is outside the fractional model; no automatic update. Review possible worsening or measurement problems.")
        return update(w, likelihoods(self.actions[action],self.worlds[:,action],se)[:,j])

    def _evaluate(self, kind, value, spend, weights, cred, oracle, **kwargs):
        regrets = oracle-value
        return Policy(kind, value, spend, float(max(0., np.max(regrets[cred]))),
                      float(np.sum(weights*value)), float(max(0.,np.sum(weights*regrets))),
                      float(np.sum(weights*spend)), **kwargs)

    def _rank(self, policy):
        # Deterministic tie-break: robust regret, posterior mean, expected cost,
        # then immediate action instead of unnecessary experimental delay.
        return (round(policy.risk,10), -round(policy.mean,10), round(policy.expected_spend,10),
                policy.kind != "deploy", len(self.selected[policy.mask]), policy.mask,
                -1 if policy.pilot is None else policy.pilot)

    def plan(self, budget, weights=None, available=None, depth=1):
        if not _money(budget) or depth not in (0,1,2):
            raise ValueError("Enter a valid budget and a lookahead of 0–2 pilots.")
        w = self.initial.copy() if weights is None else self._weights(weights)
        supplied = tuple(self.pilots) if available is None else tuple(available)
        if len(set(supplied)) != len(supplied) or any(i not in self.pilots for i in supplied):
            raise ValueError("Invalid set of available pilots.")
        return self._solve(cost_cents(budget),w,tuple(sorted(supplied)),depth,top=True)

    def _solve(self, cents, weights, available, depth, top=False):
        cred = credible_set(weights,self.credible)
        feasible = np.flatnonzero(self.costs <= cents)
        oracle = self.values[feasible].max(axis=0)
        # Exact minimax regret over all feasible implementation packages.
        regrets = (oracle[None,:]-self.values[feasible])[:,cred].max(axis=1)
        means = (self.values[feasible]*weights[None,:]).sum(axis=1)
        mask = min((int(m) for m in feasible), key=lambda m: (
            round(float(regrets[np.searchsorted(feasible,m)]),10),
            -round(float(means[np.searchsorted(feasible,m)]),10),
            int(self.costs[m]),len(self.selected[m]),m))
        immediate = self._evaluate("deploy",self.values[mask],np.full(len(weights),self.costs[mask]/100),
                                   weights,cred,oracle,mask=mask)
        choices = [immediate]
        if depth:
            for i in available:
                p = self.pilots[i]
                pc = cost_cents(p.cost)
                if pc > cents:
                    continue
                probs = self._signals[i]
                value = np.zeros(len(weights))
                spend = np.full(len(weights),p.cost,dtype=float)
                branches = []
                for j in range(len(SIGNALS)):
                    predictive = float(np.sum(weights*probs[:,j]))
                    if predictive <= 1e-14 or j not in VALID_SIGNALS:
                        # No automatic deployment if evidence invalid/outside support
                        # of fractional effect model, including numerically rare signals.
                        branches.append((j,predictive,None))
                        continue
                    child_weights = weights*probs[:,j]/predictive
                    child = self._solve(cents-pc, child_weights, tuple(k for k in available if k!=i),depth-1)
                    value += probs[:,j]*child.value
                    spend += probs[:,j]*child.spend
                    branches.append((j,predictive,child))
                choices.append(self._evaluate("pilot",value,spend,weights,cred,oracle,
                                               pilot=i,branches=tuple(branches)))
        chosen = min(choices,key=self._rank)
        if top:
            # Keep summaries separate, avoiding a recursive self-reference.
            chosen.options = tuple(self.describe(p,include_branches=False) for p in choices)
        return chosen

    def describe(self, p, include_branches=True):
        d = {"decision":p.kind,"actions":[self.actions[i].name for i in self.selected[p.mask]],
             "pilot":self.actions[p.pilot].name if p.pilot is not None else None,
             "pilot_index":p.pilot,"worst_expected_regret_kg":p.risk,"posterior_mean_goal_kg":p.mean,
             "posterior_mean_regret_kg":p.expected_regret,"posterior_mean_spend_usd":p.expected_spend}
        if p.kind=="deploy":
            d["implementation_cost_usd"]=self.costs[p.mask].item()/100
        if include_branches and p.kind=="pilot":
            d["pilot_cost_usd"]=self.pilots[p.pilot].cost
            d["branches"]=[{"signal":SIGNALS[j],"probability":prob,
                            "next":self.describe(child) if child else {"decision":"pause for review"}}
                           for j,prob,child in p.branches]
        return d

    def replay(self, budget, events):
        """Reconstruct remaining budget and posterior without trusting saved derived fields."""
        if not _money(budget) or not isinstance(events,list) or len(events)>len(self.pilots):
            raise ValueError("Invalid adaptive pilot ledger.")
        remaining=cost_cents(budget)
        w=self.initial.copy()
        available=set(self.pilots)
        pause=None
        for event in events:
            if pause or not isinstance(event,dict):
                raise ValueError("Cannot continue from a paused or malformed ledger.")
            i=event.get("pilot_index")
            cost=event.get("paid_usd")
            est=event.get("estimate")
            se=event.get("se")
            if (not isinstance(i,int) or isinstance(i,bool) or i not in available or not _money(cost)
                    or cost_cents(cost)>remaining or not _precision(se)
                    or not isinstance(event.get("evidence"),str) or not event["evidence"].strip()):
                raise ValueError("Invalid, duplicate, or unaffordable pilot ledger entry.")
            j=signal_for(self.actions[i],est)
            remaining-=cost_cents(cost)
            available.remove(i)
            if j not in VALID_SIGNALS:
                pause="Pilot estimate outside [0, 100%]; review adverse/implausible effects before continuing."
                continue
            summary = event.get("matched_block_summary")
            if summary is not None:
                if not isinstance(summary,dict):
                    raise ValueError("Malformed matched-block evidence summary.")
                interval=summary.get("interval")
                if (not isinstance(interval,(list,tuple)) or len(interval)!=2
                        or any(not isinstance(x,(int,float)) or not isfinite(x) for x in interval)):
                    raise ValueError("Matched-block summary requires a valid bootstrap interval.")
                if interval[0]<0 or interval[1]>1:
                    pause="Matched-block interval extends outside the nonnegative fractional effect model; review possible adverse effects or measurement problems."
                    continue
            try:
                w,_=self.apply_signal(w,i,est,se)
            except ValueError as exc:
                pause=str(exc)
        return w,remaining/100,tuple(sorted(available)),pause
