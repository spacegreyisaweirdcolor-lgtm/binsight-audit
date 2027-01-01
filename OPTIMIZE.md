# WasteWise Optimize (pilot branch)

Extends the existing BinSight Audit Streamlit prototype. The original scanner and dashboard remain available; no API key is needed for manual audits, imports, optimization, or impact analysis. Main production app is unchanged until this branch is reviewed and merged/deployed.

## Run locally

```sh
python -m pip install -r requirements.txt
streamlit run app.py
python -m unittest test_optimize_engine test_streamlit_app -v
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
- No automated GHG claims or annual extrapolation. No claim of proven environmental improvement or novelty. Real waste audit records and intervention pilots are required; verify existing alternatives before competition claims.
- The optimizer does not assume that a site's candidate actions are all physically compatible; enter only jointly feasible actions. Confirm costs and permissions, including recurring costs, with school staff. No student handling of special waste.

## Competition evidence to collect

- Baseline auditable waste mass by route, dates, meal counts; staff interviews and acceptance rules.
- Comparison with the same-input simple baselines; portfolio choice changes under budget and uncertainty.
- After intervention, repeated matched audits with a control if feasible. Measure adverse as well as beneficial results.
- At least one independent school reproducing the workflow, with their own verified routes and budgets. Keep actual results separate from synthetic demos.
