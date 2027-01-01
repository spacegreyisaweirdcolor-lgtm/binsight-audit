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
