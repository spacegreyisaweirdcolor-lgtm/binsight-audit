# WasteWise Optimize (pilot branch)

Extends the existing BinSight Audit Streamlit prototype. The original scanner and dashboard remain available; no API key is needed for manual audits, imports, optimization, or impact analysis. Main production app is unchanged until this branch is reviewed and merged/deployed.

## Run locally

```sh
python -m pip install -r requirements.txt
streamlit run app.py
python -m unittest test_optimize_engine test_district_engine test_streamlit_app -v
```

Tested with Python 3.12, Streamlit 1.69.0, pandas, Plotly and the dependencies already in requirements.txt. Photo recognition still requires a privately configured Gemini API key; live API requests were not tested. Do not commit secrets.

## Demo workflow

1. Open **Optimize** and click **Load optimization example**.
2. Click **Load synthetic intervention assumptions**.
3. Change budget, objective and risk policy. Compare exact portfolios with a largest-record-count single-action baseline and a greedy marginal gain-per-dollar baseline.
4. Run decision sensitivity, export the reproducible JSON plan.
5. In **Measure impact**, select synthetic example and link the demo plan ID. View the matched-block normalized reductions.

All demonstration observations, costs and effect ranges are fabricated for testing and are visibly marked synthetic. Never present them as field evidence.

## Real data workflow

1. Request school/hauler confirmation of accepted routes and approval for proposed interventions. Do not handle unsafe or special waste; refer it to authorized staff.
2. Use a weighed, consistently defined sample. Record one row per item or nonoverlapping aggregate; never enter an item both individually and inside an aggregate. A mass is measured kg, not a model estimate. Record site, date, location, actual bin, material, independently verified feasible target route and verification source. The target may be a newly approved service, but must be explicitly feasible; an AI prediction is not confirmation. An aggregate CSV may use the Audit log template. Existing BinSight CSVs import but need verified weights/routes for planning.
3. Select a baseline site and audit dates; enter feasible candidate actions and their target streams, full costs over a common horizon, and lower/upper effect fractions, documenting assumptions. A fraction means the share of targeted **observed problem mass** corrected, not a classifier confidence.
4. Choose one objective: diversion (trash to verified recovery), contamination correction (incorrect recovery-bin contents to correct route), or combined corrected sorting mass. Track outcomes separately; a kg of corrected contamination is not a kg of landfill diversion.
5. Export the plan and preserve the audit CSV and evidence. Session state is temporary; no centralized or permanent database is implemented.
6. After implementing approved actions, collect independent matched before/after audit blocks. Record meals served and measured landfill and/or contamination kg. Use a matched comparison site if possible. Link the exported plan ID in Measure impact and export results.
7. For intervention-specific calibration, use the separate CSV template to measure the same target problem stream before/after a single intervention or specified package, and report the normalized relative correction. The tool suggests an input interval only if enough blocks exist and the bootstrap interval lies within the fractional model's valid range. Review it before applying to the same target, or transferring to other contexts.

## Methods and limitations

- Mass balance: partition measured records into verified correct, verified incorrect opportunity, unverified, and excluded special waste. Missing/nonpositive weight is not estimated. Duplicate IDs are rejected.
- Exact enumeration considers every feasible subset of at most 12 candidate interventions. Uses integer cost cents. Per stream, the maximum of selected effect fractions is used, rather than summing overlaps. This is conservative against double counting under a nested-effect assumption but does not model antagonism, synergy, implementation dependencies or future demand.
- Conservative policy maximizes the sum of lower-bound corrected mass; midpoint policy maximizes the arithmetic-midpoint scenario, **not an expected value**. Bounds are conditional on user inputs, not confidence intervals. A cost/benefit frontier supports allocation decisions.
- Decision sensitivity: vary one intervention to each endpoint with all other effects at midpoint, then re-optimize. Report plan changes and largest endpoint opportunity loss relative to the midpoint plan. Not probabilistic VOI or joint uncertainty analysis.
- Validation: equal weight for each independent matched block; positive reduction = lower measured rate (kg/100 meals); optional difference-in-differences subtracts corresponding comparison-site change. Bootstrap independent matched blocks (seed 42; 4,000 draws; interval shown at ≥5 blocks); small samples and confounding remain. Calibrated fractional effect = sum of normalized reductions / sum of normalized before rates, with optional comparison-site subtraction. Do not force negative or over-100% estimates into planner bounds.
- No measured GHG claims or annual extrapolation. No claim of proven environmental improvement or novelty. Real waste audit records and intervention pilots are required; verify existing alternatives before competition claims.
- The optimizer does not assume that a site's candidate actions are all physically compatible; enter only jointly feasible actions. Confirm costs and permissions, including recurring costs, with school staff. No student handling of special waste.

## Competition evidence to collect

- Baseline auditable waste mass by route, dates, meal counts; staff interviews and acceptance rules.
- Comparison with the same-input simple baselines; portfolio choice changes under budget and uncertainty.
- After intervention, repeated matched audits with a control if feasible. Measure adverse as well as beneficial results.
- At least one independent school reproducing the workflow, with their own verified routes and budgets. Keep actual results separate from synthetic demos.

## Release candidate: climate-impact objective

Optional screening uses EPA WARM v16 (December 2023) Management Practices, Exhibits 2-2, 4-1, and 6-18:
https://www.epa.gov/system/files/documents/2024-01/warm_management_practices_v16_dec.pdf

Even when two actions divert the same mass, the conditional climate outcomes may differ by material and destination. Explicitly code eligible material using the scanner's WARM field or the new optional CSV column `warm_material`. Only the nine supported, independently identified materials in `warm_factors.py` are modeled; do not guess material subtype based on AI labels. Other mass stays in physical-waste objectives and is excluded from climate coverage, not assigned a fabricated factor.

The climate scenario assumes the trash baseline is actually landfilled and the alternative is the applicable WARM recycling or centralized composting practice. A positive modeled reduction for a verified stream is:
```
kg CO2e = corrected kg * (landfill factor - alternative factor) * 1000 / 907.18474
```
Factors are rounded metric tonnes CO2e per US short ton of incoming material, using national-average landfilling assumptions. The scenario requires explicit acknowledgement for field data, reports coverage, keeps corrected kg and kg CO2e separate, and makes climate-optimized portfolios optional. There is no credit for contamination correction because downstream fate is not established. Additional embodied or operational emissions from the interventions themselves are not modeled. Conditional effect bounds do not capture uncertainty in the fixed emission factors or facility assumptions; this is comparative screening and not a GHG inventory, an actual impact measurement, a full LCA, or a site-specific decision guarantee. The exported plan lists the factors and assumptions only when climate screening is enabled.

Existing school waste-tracking platforms already provide audits and dashboards, so the submission should emphasize the transparent, validated decision workflow rather than novelty of waste tracking alone. See https://www.wastetracking.com/solution-schools.html for one example. A complete prior-art review and field proof are still needed.

## Release candidate: shared district allocation

The **District** tab is an optional multi-school administrator workflow. It retains the existing field audit, single-school physical and climate objectives, and follow-up/pilot calibration. It does not upload private historical AAPS charts or benchmark assumptions to the repository.

### Demo

Open District → Synthetic district demonstration → Optimize district allocation. Three invented, distinctly named school samples are provided, each with a measured-sample scenario of 100 kg and distinct potential problem streams. They are generic synthetic data, not the historical AAPS samples. Inspect the pooled, balanced and equal-split allocations; change budget, lower/midpoint policy, physical objective, or school-specific caps. Re-run after input changes.

### Field workflow

1. For each school, use the existing measured, independently verified audit and Optimize tab to enter feasible candidate interventions, full costs over the same pilot horizon, and documented lower/upper effects. Export that school's plan JSON.
2. Upload 2–8 unique school plans in District. The planner re-optimizes all candidate actions, not just the previously selected actions. Their source plan identifiers and audit dates are retained; the content hash checks integrity, not provenance, source accuracy or staff approval.
3. Check for comparable collection protocol, exposure/size and time horizon across samples. Attest separate waste streams and jointly feasible actions. Mixed synthetic/field sets, mismatched horizons, unnamed/duplicate schools, invalid route/mass/action fields, and sites with zero opportunity for the selected objective are rejected. A zero-action site is not silently omitted.
4. Select the shared budget, optional site-specific caps, physical objective (diversion, contamination correction, or combined), and conservative lower-bound or midpoint scenario. Click Optimize district allocation. The three policies are:
   - **Equal split:** give every school the same budget share, rounded down to whole cents; any unused amounts remain unspent. Apply optional local caps. This is a rigid baseline rather than an optimized apportionment.
   - **Pooled maximum physical mass:** maximize the sum of modeled corrected kg across all sites under the same shared budget and caps.
   - **Balanced opportunity coverage:** first maximize the minimum selected-objective correction fraction across sites, then maximize the total modeled correction at that threshold. Each denominator is that school's measured, independently verified opportunity mass for the selected objective.
5. Inspect school allocations, scenario bounds and per-site coverage; export the complete district plan with source plan IDs, input assumptions, district plan ID and separate pilot IDs for school-specific prospective impact measurements.

### Algorithm

Each school has at most 12 candidate actions. Enumerate all of its feasible portfolios and prune cost/value-dominated portfolios. Pool schools using a sparse multiple-choice knapsack dynamic program: convolve local frontiers, combine equivalent-cost states and retain nondominated cumulative cost/value states. This avoids enumerating the full Cartesian product of every site's portfolios. For max-min coverage, binary search attainable local correction fractions: a threshold is feasible exactly when every site has a qualifying portfolio and the sum of its least-cost qualifying portfolios fits the shared budget. Re-run pooled dynamic programming restricted to qualifying choices. The method returns exact solutions within cent-rounded monetary and explicit floating-point comparison tolerances; a computation guard rejects cases exceeding 50,000 states or 2,000,000 transitions per DP rather than silently approximating. Source JSON files are limited to 1 MB and 1,000 groups per site; input actions and sites have explicit size limits.

The district solver was independently checked against brute-force Cartesian enumeration in 35 randomized small cases. It also reproduced physical objective totals and equal/balanced minimum coverage for the 50 previously run historical-composition-informed AAPS scenarios (the user-provided data and benchmark remain private). The app includes 31 total automated tests covering the physical and climate engines, import, budgets, objective/route scope, fairness, and Streamlit workflows.

### Limitations and interpretation

The district model uses **physical observations, not district census or GHG inventory data**. It assumes comparable audit samples, independent site streams, consistent full cost horizons and jointly feasible actions. It does not model enrollment or time-based scaling, local procurement constraints, overlapping district services, bulk cost discounts, shared staff scheduling, demographic equity, joint inter-school effects, or annual outcomes. Balanced coverage is not evidence of environmental justice or a claim of equal need. No district-level climate objective is implemented; individual-school WARM screening remains available. Lower/upper values are effect scenarios, not confidence intervals. None of these prospective plans establish actual environmental benefits without measured follow-up. Do not deploy a special-waste collection intervention involving student handling.

## Scenario studio (visual showcase branch)

The opening tab is a non-destructive interactive scenario running the same exact optimization engine used by the field planner. Move the budget slider, choose a physical or conditional climate objective, compare conservative and midpoint selection, and view lower, midpoint, or upper intervention effects. The Sankey diagram conserves the verified wrong-bin mass: corrected links use the same maximum-effect-per-stream assumption as the solver; the remainder stays incorrectly sorted. It excludes correctly sorted, unweighed, unverified and special-waste mass. The stepped frontier displays the best attainable value under each feasible spending threshold and the selected portfolio. Method comparisons use the same budget, objective and effect policy.

The demo uses only invented inputs and does not populate, replace, or modify the actual audit log. The Optimize tab visualizes the operator's own selected audit cohort and intervention assumptions, and District adds the physical mass versus minimum modeled opportunity coverage trade-off. These are conditional projections, not measured impact or a new inference algorithm. Test with `python -m unittest test_optimize_engine test_district_engine test_streamlit_app test_decision_visuals -v`.

## RAIO adaptive intervention lab

The separate **Adaptive lab** extends the existing exact single-school optimizer with a finite Bayesian model, regret-aware implementation choice and sequential, budgeted pilot design. It is an algorithmic prototype, not a claim of unprecedented research or measured effectiveness. The original scan, scenario, district, climate screening and follow-up workflows remain intact. No additional AI services or personal data are required.

### Try the synthetic demonstration

1. Open Adaptive lab, choose Synthetic demonstration, and click **Start adaptive planning**. Default initial budget is $75; each hypothetical focused pilot costs $5, with 4 percentage-point expected estimator SE; the site and all inputs are invented.
2. Inspect the proposed first decision, its contingent branches after the pilot, the same-budget static minimax baseline and modeled posterior belief distributions. The default demo recommends piloting cafeteria sorting signs. Its initial modeled worst conditional-expected regret is about 1.75 kg, versus 5.10 kg for implementing immediately.
3. In Record the next completed pilot, use a synthetic observation (e.g., 45% relative correction for the recommended signs pilot). The software deducts the $5 assumed actual pilot expenditure and updates the credible scenario set and subsequent choices. A lower signal leads to workshop implementation, whereas an upper signal calls for a second focused workshop pilot before a final package is selected. The example is deliberately illustrative, not observed performance.
4. Export a resumable RAIO checkpoint and use Resume saved RAIO checkpoint in a fresh session. The ledger is replayed to reconstruct the residual budget and posterior; saved decisions are snapshots, never trusted as state.

### Model and decision criterion

For up to six interventions and 1,000 verified waste streams, each intervention with nondegenerate effect interval has three values (low, arithmetic midpoint, high), with explicitly chosen independent marginal priors (0.25, 0.50, 0.25 or equal weights). A fixed-effect action uses one support point. Joint product scenarios number at most 729; all at most 64 intervention subsets are evaluated exactly, using the **maximum** selected fraction on each shared wrong-bin stream, not a sum. Only verified physical kg objectives are supported in RAIO; climate screening remains in Optimize. Priors and their independence are assumptions, not measured frequencies; real effects may lie outside the grid.

For budget B and joint latent state w, let $V(S,w)$ be physical modeled correction from package S and $O_B(w)=\max_{S:c(S)\le B} V(S,w)$ the perfect-information oracle that can spend the same full budget. At belief p, the risk set C(p) consists of the highest posterior-probability states whose total mass is at least the selected level (ties included); 100% means all numerically positive states. The exact immediate plan minimizes $\max_{w\in C(p)} [O_B(w)-V(S,w)]$; ties prefer greater posterior mean benefit, lower cost and deterministic order. A posterior credible set is not a frequentist confidence interval or a guarantee across excluded states.

A focused pilot for action i costs c_i **in addition to full implementation costs**, and measures the same intervention's fraction corrected on the same target stream(s). A hypothetical estimator has Gaussian sampling noise with a documented SE (1–50 percentage points). The model uses five signal bins: estimate <0, lower, middle, upper, estimate >1; the two internal thresholds are halfway between latent states. Category probabilities are normal-CDF differences. Bayesian updating conditions the discrete joint prior on the observed category and actual documented SE. Binning trades resolution for a transparent finite branching tree. No kg or count is misrepresented as a Bernoulli trial.

For each affordable pilot, the tool spends its hypothetical cost first, evaluates each potential signal with its updated posterior and reduced budget, and compares the conditional policy $\pi$ against implementing now using
$$
R_B(\pi,p)=\max_{w\in C(p)} \{O_B(w)-\mathbb E_{Y\mid w}[V(\pi(Y),w)]\}.
$$
This is worst **conditional-expected** regret across credible worlds (expectation over noisy future signals conditional on each world), not worst individual measurement outcome. The full-budget perfect-information oracle charges the cost of information as forgone implementation. Model-predicted out-of-range signals lead to review, with no automatic future implementation credited. The model can choose immediate implementation at every decision, so the adaptive risk cannot be worse than its internally computed static fallback. Maximizing posterior mean alone is not the decision objective. Root and child regret metrics use their respective remaining budgets/risk sets and must not be read as directly comparable time-series measurements.

The planner compares all feasible immediate implementation packages and first pilots at each node, with one- or two-pilot lookahead and at most one pilot per intervention in a session. Each future decision uses its own posterior risk set and budget. This receding-horizon rollout is **not globally optimal over all possible long-horizon policies**; the conditional child policy is selected locally and a new lookahead runs after an actual observation. No repeated-signal independence beyond the stipulated conditional model, no pilot benefits, synergies, adverse effects, delay costs or other time/operational constraints are credited. The strongest effect overlap assumption is unchanged. An effect outside [0,1], numerically implausible signal, or measured bootstrap interval outside [0,1] pauses planning; the measured-interval review rule is an additional field safeguard not integrated into the prospective noise model.

### Actual school workflow

1. Export a named school's verified candidate plan from Optimize. Limit to six feasible, jointly compatible actions. Import into Adaptive lab via Own exported school plan; the original application does not upload audits automatically. The hash validates integrity only. The source, sample dates and planning horizon remain attached.
2. Document proposed focused pilots, costs, estimator precision, and basis for prior weights/independence. All costs cover a common horizon; pilot costs are additional, not credited toward deployment. Use no synthetic data in a field session.
3. After an authorized, independently measured pilot, record actual paid cost, relative correction and estimator SE with an evidence reference. Alternatively, use the matched-target-stream CSV template (5–500 independent matched blocks, same stream and comparable measurement periods, optional matched control). The existing ratio estimator normalizes kg per 100 meals and the paired block bootstrap SD estimates its SE; the model uses a minimum one percentage-point SE. Do not treat bootstraps as curing confounding, or attribute package effects to individual components. Save underlying CSV separately.
4. When the ledger is updated the tool subtracts actual paid cost, updates beliefs and replans. It will not automatically commit funds or implement interventions. Export the checkpoint regularly; a paused ledger can be preserved for review. Resetting wipes only Adaptive Lab session state after confirmation. Do not include identifying student data.
5. Validate eventual impact independently in Measure impact using matched before/after data, preferably a comparison site. Report uncertainty, adverse results, model limitations and the separate real measured outcome.

### Verification, benchmark and research limits

Run `python -m unittest test_optimize_engine test_district_engine test_streamlit_app test_decision_visuals test_adaptive -v`, including the exact original-engine agreement across every modeled joint world and subset (three objectives), mass/overlap, Bayesian signal, credible-set and budget/ledger checks. Run `python benchmark_adaptive.py` to sweep budgets, pilot costs, assumed precision, credible-set coverage and lookahead depth using the invented demo. These checks are computational validation, not independent environmental efficacy validation. Prior-art and research literature review plus prospective matched pilots are essential before calling the combined framework novel or effective in the real world.

Synthetic sweep result (144 settings): 26 chose a pilot and strictly lowered the model's computed worst expected regret versus its immediate fallback; the other 118 selected immediate implementation. All 144 satisfied conditional expected budget and fallback invariants, and the largest modeled regret reduction was about 5.08 kg. This is a sensitivity/consistency exercise under deliberately stipulated assumptions, not empirical validation or a general performance claim.

## Field-ready import

Audit log now exposes the existing validated audit CSV import path. Download the header template, upload measured field rows, preview measured mass and verified opportunity, choose append or explicit replacement, and confirm before changing session state. Unique record IDs, named sites, ISO dates and core row labels are required; duplicates and explicitly synthetic rows are refused. Append cannot mix a synthetic log with field records. Route and weight eligibility are still checked by the original optimizer; a user declaration or hash does not validate field truth. Session data are not automatically uploaded to GitHub or retained as a database. Unit/UI tests: `python -m unittest test_field_import -v`.
